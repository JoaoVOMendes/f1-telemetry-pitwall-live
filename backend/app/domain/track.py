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

    def compare_telemetry(self, series_list: Sequence[Any], samples: int = 101) -> dict[str, Any]:
        """Alinha e compara telemetria de pilotos por distância normalizada (0.0..1.0)."""
        return compare_telemetry_by_distance(series_list, track=self, samples=samples)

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


# ------------------------------------------------------------ telemetria


def normalize_lap_distance(d: Sequence[float], length_m: float | None = None) -> np.ndarray:
    """Normaliza distância acumulada (m) para progresso de volta 0.0..1.0."""
    arr = np.asarray(d, dtype=float)
    if arr.size == 0:
        return np.empty(0, dtype=float)
    rel = np.maximum(0.0, arr - arr[0])
    span = float(rel[-1])
    if length_m is not None and length_m > 0:
        denom = span if span > length_m else float(length_m)
    else:
        denom = span if span > 0 else 1.0
    if denom <= 0:
        return np.zeros_like(rel)
    return np.clip(rel / denom, 0.0, 1.0)


def interpolate_telemetry(
    progress: Sequence[float],
    channels: dict[str, Sequence[float]],
    grid: Sequence[float] | None = None,
    samples: int = 101,
) -> dict[str, list[float]]:
    """Interpola canais de telemetria sobre uma grade uniforme de progresso 0.0..1.0."""
    p_src = np.asarray(progress, dtype=float)
    if p_src.size == 0:
        return {"p": [], **{k: [] for k in channels}}

    order = np.argsort(p_src, kind="mergesort")
    p_sorted = np.clip(p_src[order], 0.0, 1.0)
    if grid is not None:
        p_grid = np.clip(np.asarray(grid, dtype=float), 0.0, 1.0)
    else:
        p_grid = np.linspace(0.0, 1.0, max(2, int(samples)))

    out: dict[str, list[float]] = {"p": [round(float(x), 4) for x in p_grid]}
    for name, raw_vals in channels.items():
        vals = np.asarray(raw_vals, dtype=float)
        if vals.size != p_src.size:
            raise ValueError(f"canal '{name}' diverge do tamanho de progress ({vals.size} != {p_src.size})")
        interp_vals = np.interp(p_grid, p_sorted, vals[order])
        out[name] = [round(float(v), 3) for v in interp_vals]
    return out


def _get_field(item: Any, key: str, default: Any = None) -> Any:
    return item.get(key, default) if isinstance(item, dict) else getattr(item, key, default)


def _extract_series_sources(
    series_list: Sequence[Any],
    length_m: float | None = None,
) -> list[tuple[int, np.ndarray, dict[str, Sequence[float]]]]:
    sources: list[tuple[int, np.ndarray, dict[str, Sequence[float]]]] = []
    for item in series_list:
        drv = _get_field(item, "n")
        if drv is None:
            continue
        p_raw = _get_field(item, "p")
        if p_raw is not None and len(p_raw) >= 2:
            p_src = np.clip(np.asarray(p_raw, dtype=float), 0.0, 1.0)
        else:
            d_raw = _get_field(item, "d") or []
            if len(d_raw) < 2:
                continue
            p_src = normalize_lap_distance(d_raw, length_m=length_m)

        channels: dict[str, Sequence[float]] = {}
        for ch in ("speed", "throttle", "brake", "gear", "t"):
            vals = _get_field(item, ch) or []
            if len(vals) == p_src.size:
                channels[ch] = vals
        sources.append((int(drv), p_src, channels))
    return sources


def compute_sector_splits(
    series_list: Sequence[Any],
    track: Track | None = None,
    length_m: float | None = None,
    _sources: Sequence[tuple[int, np.ndarray, dict[str, Sequence[float]]]] | None = None,
) -> list[dict[str, Any]]:
    """Calcula velocidade média e delta_t por setor normalizado (0..1/3..2/3..1)."""
    len_m = length_m if length_m is not None else (track.length_m if track is not None else None)
    sources = list(_sources) if _sources is not None else _extract_series_sources(series_list, length_m=len_m)
    if not sources:
        return []

    bounds = ((0.0, 1.0 / 3.0), (1.0 / 3.0, 2.0 / 3.0), (2.0 / 3.0, 1.0))
    sectors: list[dict[str, Any]] = []
    for idx, (p0, p1) in enumerate(bounds, start=1):
        spd_grid = np.linspace(p0, p1, 25)
        drv_map: dict[str, dict[str, float]] = {}
        ref_sec_t: float | None = None
        candidates: list[tuple[int, float, float]] = []

        for drv, p_src, channels in sources:
            metrics: dict[str, float] = {}
            if "speed" in channels:
                spd_interp = interpolate_telemetry(p_src, {"speed": channels["speed"]}, grid=spd_grid)
                avg_spd = round(float(np.mean(spd_interp["speed"])), 2)
                metrics["avg_speed"] = avg_spd
            if "t" in channels:
                p_arr = np.asarray(p_src, dtype=float)
                order = np.argsort(p_arr)
                t_arr = np.asarray(channels["t"], dtype=float)[order]
                t_bounds = np.interp([p0, p1], p_arr[order], t_arr)
                sec_t = float(t_bounds[1] - t_bounds[0])
                if ref_sec_t is None:
                    ref_sec_t = sec_t
                metrics["time_s"] = round(sec_t, 3)
                metrics["delta_t"] = round(sec_t - ref_sec_t, 3)
                candidates.append((drv, sec_t, -metrics.get("avg_speed", 0.0)))
            elif "avg_speed" in metrics:
                candidates.append((drv, -metrics["avg_speed"], 0.0))
            drv_map[str(drv)] = metrics

        fastest = min(candidates, key=lambda item: (item[1], item[2]))[0] if candidates else None
        sectors.append({
            "sector": idx,
            "name": f"S{idx}",
            "p_start": round(p0, 4),
            "p_end": round(p1, 4),
            "drivers": drv_map,
            "fastest_driver": fastest,
        })
    return sectors


def summarize_telemetry_zones(
    series_list: Sequence[Any],
    _sources: Sequence[tuple[int, np.ndarray, dict[str, Sequence[float]]]] | None = None,
) -> dict[str, dict[str, float]]:
    """Resumo por piloto: fração em pé cravado (>=95), frenagem (>0), vmax e P95."""
    if _sources is not None:
        items = [(drv, chs) for drv, _p_src, chs in _sources]
    else:
        items = []
        for item in series_list:
            drv = _get_field(item, "n")
            if drv is None:
                continue
            chs: dict[str, Sequence[float]] = {}
            for ch in ("speed", "throttle", "brake"):
                vals = _get_field(item, ch)
                if vals:
                    chs[ch] = vals
            if chs:
                items.append((int(drv), chs))

    summary: dict[str, dict[str, float]] = {}
    for drv, channels in items:
        metrics: dict[str, float] = {}
        if "throttle" in channels and len(channels["throttle"]) > 0:
            thr = np.asarray(channels["throttle"], dtype=float)
            metrics["full_throttle_ratio"] = round(float(np.mean(thr >= 95.0)), 4)
        if "brake" in channels and len(channels["brake"]) > 0:
            brk = np.asarray(channels["brake"], dtype=float)
            metrics["braking_ratio"] = round(float(np.mean(brk > 0.0)), 4)
        if "speed" in channels and len(channels["speed"]) > 0:
            spd = np.asarray(channels["speed"], dtype=float)
            metrics["max_speed"] = round(float(np.max(spd)), 2)
            metrics["p95_speed"] = round(float(np.percentile(spd, 95)), 2)
        summary[str(drv)] = metrics
    return summary


def compare_telemetry_by_distance(
    series_list: Sequence[Any],
    track: Track | None = None,
    samples: int = 101,
) -> dict[str, Any]:
    """Alinha séries de múltiplos pilotos em 0.0..1.0 e calcula deltas por curva."""
    n_pts = max(2, min(1000, int(samples)))
    p_grid = np.linspace(0.0, 1.0, n_pts)
    p_list = [round(float(x), 4) for x in p_grid]
    length_m = track.length_m if track is not None else None

    aligned: list[dict[str, Any]] = []
    sources = _extract_series_sources(series_list, length_m=length_m)
    ref_t_rel: list[float] | None = None

    for drv, p_src, channels in sources:
        interp = interpolate_telemetry(p_src, channels, grid=p_grid)
        entry: dict[str, Any] = {"n": drv, "p": interp["p"]}
        for ch in ("speed", "throttle", "brake", "gear"):
            if ch in interp:
                entry[ch] = interp[ch]
        if "t" in interp and interp["t"]:
            t0 = interp["t"][0]
            t_rel = [v - t0 for v in interp["t"]]
            if ref_t_rel is None:
                ref_t_rel = t_rel
            entry["delta_t"] = [round(a - b, 3) for a, b in zip(t_rel, ref_t_rel)]
        aligned.append(entry)

    corners: list[dict[str, Any]] = []
    if track is not None and track.turns and sources:
        for turn in track.turns:
            p_turn = float(turn["p"]) if "p" in turn else track.progress(float(turn["x"]), float(turn["y"]))
            p_turn = max(0.0, min(1.0, p_turn))
            drv_map: dict[str, dict[str, float]] = {}
            ref_corner_t: float | None = None
            speeds: list[tuple[int, float]] = []

            for drv, p_src, channels in sources:
                at_turn = interpolate_telemetry(p_src, channels, grid=[p_turn])
                metrics = {ch: at_turn[ch][0] for ch in ("speed", "throttle", "brake", "gear") if ch in at_turn}
                if "t" in at_turn and "t" in channels:
                    t_rel = at_turn["t"][0] - float(channels["t"][0])
                    if ref_corner_t is None:
                        ref_corner_t = t_rel
                    metrics["delta_t"] = round(t_rel - ref_corner_t, 3)
                if "speed" in metrics:
                    speeds.append((drv, metrics["speed"]))
                drv_map[str(drv)] = metrics

            fastest = max(speeds, key=lambda x: x[1])[0] if speeds else None
            spd_delta = round(max(s for _, s in speeds) - min(s for _, s in speeds), 2) if len(speeds) >= 2 else 0.0
            corners.append({
                "n": turn.get("n"),
                "name": turn.get("name", f"Turn {turn.get('n', '')}".strip()),
                "p": round(p_turn, 4),
                "drivers": drv_map,
                "fastest_driver": fastest,
                "speed_delta": spd_delta,
            })

    return {
        "circuit": track.circuit if track is not None else None,
        "length_m": length_m,
        "samples": len(p_list),
        "p": p_list,
        "series": aligned,
        "corners": corners,
        "sectors": compute_sector_splits(series_list, track=track, _sources=sources),
        "zone_summary": summarize_telemetry_zones(series_list, _sources=sources),
    }
