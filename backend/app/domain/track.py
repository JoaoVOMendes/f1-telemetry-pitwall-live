"""Traçado do circuito — centroline, projeção e splits.

O carro nunca é desenhado pelas coordenadas cruas: projeta-se (x, y) sobre o
centroline e interpola-se o **progresso de arco**. Isso elimina o ruído lateral
do GPS, que o E-01 mediu em p95 de 5 m.

Referência: ARQUITETURA_TECNICA.md §6 e §11.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Sequence

import numpy as np

EARTH_R = 6_371_000.0


@dataclass
class Track:
    """Circuito fechado, com distância acumulada em metros."""

    circuit: str
    xy: np.ndarray                      # (N, 2) centroline, fechado implicitamente
    cum: np.ndarray                     # (N,) distância acumulada em metros
    length_m: float
    splits_m: list[float] = field(default_factory=list)
    drs_zones: list[Any] = field(default_factory=list)
    turns: list[dict[str, Any]] = field(default_factory=list)
    source: str = "openf1"

    def __post_init__(self) -> None:
        if self.xy.ndim != 2 or self.xy.shape[1] != 2:
            raise ValueError("xy deve ser (N, 2)")
        if len(self.xy) != len(self.cum):
            raise ValueError("xy e cum divergem")
        if self.length_m <= 0:
            raise ValueError("length_m deve ser positivo")

    # -- construção -------------------------------------------------
    @classmethod
    def from_points(cls, circuit: str, points: Sequence[tuple[float, float]],
                    splits_m: Sequence[float] = (), drs_zones=(), source: str = "") -> "Track":
        pts = np.asarray(points, dtype=float)
        if len(pts) < 3:
            raise ValueError("centroline precisa de ao menos 3 pontos")
        seg = np.linalg.norm(np.diff(np.vstack([pts, pts[:1]]), axis=0), axis=1)
        cum = np.concatenate([[0.0], np.cumsum(seg)])[:-1]
        length = float(seg.sum())
        return cls(circuit=circuit, xy=pts, cum=cum, length_m=length,
                   splits_m=[float(s) for s in splits_m],
                   drs_zones=[tuple(z) for z in drs_zones], source=source)

    # -- consulta ---------------------------------------------------
    def project(self, x: float, y: float) -> float:
        """Distância de arco (m) do ponto mais próximo do centroline."""
        pts = self.xy
        d2 = (pts[:, 0] - x) ** 2 + (pts[:, 1] - y) ** 2
        i = int(np.argmin(d2))
        best_s = float(self.cum[i])
        best = float(d2[i])
        n = len(pts)
        for j in (i - 1, i):
            a = pts[j % n]
            b = pts[(j + 1) % n]
            vx, vy = b[0] - a[0], b[1] - a[1]
            l2 = vx * vx + vy * vy
            if l2 == 0:
                continue
            t = ((x - a[0]) * vx + (y - a[1]) * vy) / l2
            t = min(1.0, max(0.0, t))
            px, py = a[0] + t * vx, a[1] + t * vy
            dd = (px - x) ** 2 + (py - y) ** 2
            if dd < best:
                best = dd
                best_s = float(self.cum[j % n]) + t * math.sqrt(l2)
                if best_s > self.length_m:
                    best_s -= self.length_m
        return best_s % self.length_m

    def progress(self, x: float, y: float) -> float:
        """Progresso normalizado 0..1 — é o `p` do contrato."""
        return (self.project(x, y) / self.length_m) % 1.0

    def at(self, p: float) -> tuple[float, float]:
        """Posição (x, y) no progresso normalizado."""
        s = (float(p) % 1.0) * self.length_m
        i = int(np.searchsorted(self.cum, s, side="right")) - 1
        i = max(0, min(i, len(self.xy) - 1))
        j = (i + 1) % len(self.xy)
        seg = float(self.cum[j] - self.cum[i]) if j else float(self.length_m - self.cum[i])
        t = 0.0 if seg <= 0 else (s - self.cum[i]) / seg
        a, b = self.xy[i], self.xy[j]
        return (float(a[0] + t * (b[0] - a[0])), float(a[1] + t * (b[1] - a[1])))

    def sector_of(self, p: float) -> int:
        """0, 1 ou 2 — qual setor o progresso ocupa."""
        s = (float(p) % 1.0) * self.length_m
        for k, split in enumerate(self.splits_m[:2]):
            if s < split:
                return k
        return 2

    # -- serialização ----------------------------------------------
    def to_dict(self) -> dict[str, Any]:
        return {
            "circuit": self.circuit,
            "length_m": self.length_m,
            "splits_m": self.splits_m,
            "drs_zones": self.drs_zones,
            "turns": self.turns,
            "source": self.source,
            "xy": [[round(float(a), 2), round(float(b), 2)] for a, b in self.xy],
        }

    def to_json(self, path: str | Path) -> None:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(self.to_dict(), ensure_ascii=False, indent=1), encoding="utf-8")

    save = to_json

    @classmethod
    def from_dict(cls, doc: dict[str, Any]) -> "Track":
        pts = np.asarray(doc["xy"], dtype=float)
        seg = np.linalg.norm(np.diff(np.vstack([pts, pts[:1]]), axis=0), axis=1)
        cum = np.concatenate([[0.0], np.cumsum(seg)])[:-1]
        return cls(
            circuit=doc["circuit"],
            xy=pts,
            cum=cum,
            length_m=float(doc["length_m"]),
            splits_m=[float(s) for s in doc.get("splits_m", [])],
            drs_zones=doc.get("drs_zones", []),
            turns=doc.get("turns", []),
            source=doc.get("source", ""),
        )

    @classmethod
    def load(cls, path: str | Path) -> "Track":
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))


# ------------------------------------------------------------------ geo


def lonlat_to_m(lonlat: np.ndarray) -> np.ndarray:
    """Projeção equirretangular local (metros), centrada no circuito."""
    lon = np.radians(lonlat[:, 0])
    lat = np.radians(lonlat[:, 1])
    lat0 = float(lat.mean())
    x = (lon - lon.mean()) * math.cos(lat0) * EARTH_R
    y = (lat - lat.mean()) * EARTH_R
    return np.column_stack([x, y])


def fit_similarity(src: np.ndarray, dst: np.ndarray) -> tuple[np.ndarray, np.ndarray, float]:
    """Ajuste de similaridade (rotação + escala + translação) por mínimos quadrados.

    Assume correspondência ponto-a-ponto entre `src` e `dst` — para o GeoJSON
    usamos apenas para conferir escala/comprimento, não para casar geometrias.
    """
    mu_s, mu_d = src.mean(0), dst.mean(0)
    A = src - mu_s
    B = dst - mu_d
    U, S, Vt = np.linalg.svd(A.T @ B)
    R = U @ Vt
    if np.linalg.det(R) < 0:
        Vt[-1] *= -1
        R = U @ Vt
    var = (A ** 2).sum()
    scale = float(S.sum() / var) if var > 0 else 1.0
    t = mu_d - scale * (mu_s @ R)
    return R, t, scale
