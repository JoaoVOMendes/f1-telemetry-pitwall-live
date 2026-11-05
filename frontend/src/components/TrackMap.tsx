import { useEffect, useMemo, useRef } from "react";
import type { CarPos, Driver, Track } from "../types";

interface Props {
  track: Track | null;
  cars: CarPos[];
  roster: Driver[];
}

function cumulative(xy: [number, number][]): number[] {
  const cum = [0];
  for (let i = 1; i < xy.length; i++) {
    const dx = xy[i][0] - xy[i - 1][0];
    const dy = xy[i][1] - xy[i - 1][1];
    cum.push(cum[i - 1] + Math.hypot(dx, dy));
  }
  return cum;
}

function at(p: number, xy: [number, number][], cum: number[]): [number, number] {
  const total = cum[cum.length - 1];
  const s = ((p % 1) + 1) % 1 * total;
  let lo = 0;
  let hi = cum.length - 1;
  while (lo < hi - 1) {
    const mid = (lo + hi) >> 1;
    if (cum[mid] <= s) lo = mid;
    else hi = mid;
  }
  const span = cum[hi] - cum[lo] || 1;
  const k = (s - cum[lo]) / span;
  return [xy[lo][0] + k * (xy[hi][0] - xy[lo][0]), xy[lo][1] + k * (xy[hi][1] - xy[lo][1])];
}

export function TrackMap({ track, cars, roster }: Props) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const cum = useMemo(() => (track ? cumulative(track.xy) : []), [track]);
  const byNumber = useMemo(() => new Map(roster.map((d) => [d.number, d])), [roster]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || !track) return;

    const parent = canvas.parentElement;
    if (!parent) return;
    const dpr = window.devicePixelRatio || 1;
    const w = parent.clientWidth;
    const h = parent.clientHeight;
    canvas.width = Math.max(1, Math.floor(w * dpr));
    canvas.height = Math.max(1, Math.floor(h * dpr));
    canvas.style.width = `${w}px`;
    canvas.style.height = `${h}px`;

    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);

    const xs = track.xy.map((p) => p[0]);
    const ys = track.xy.map((p) => p[1]);
    const minX = Math.min(...xs);
    const maxX = Math.max(...xs);
    const minY = Math.min(...ys);
    const maxY = Math.max(...ys);
    const pad = 36;
    const scale = Math.min((w - pad * 2) / (maxX - minX || 1), (h - pad * 2) / (maxY - minY || 1));
    const ox = (w - (maxX - minX) * scale) / 2 - minX * scale;
    const oy = (h - (maxY - minY) * scale) / 2 - minY * scale;
    const tx = (x: number) => x * scale + ox;
    const ty = (y: number) => h - (y * scale + oy);

    // asfalto
    ctx.lineJoin = "round";
    ctx.lineCap = "round";
    ctx.beginPath();
    track.xy.forEach(([x, y], i) => (i === 0 ? ctx.moveTo(tx(x), ty(y)) : ctx.lineTo(tx(x), ty(y))));
    ctx.closePath();
    ctx.strokeStyle = "#2a3446";
    ctx.lineWidth = 14;
    ctx.stroke();
    ctx.strokeStyle = "#161c28";
    ctx.lineWidth = 9;
    ctx.stroke();

    // splits
    for (const split of track.splits_m ?? []) {
      const p = split / track.length_m;
      const [x, y] = at(p, track.xy, cum);
      ctx.beginPath();
      ctx.arc(tx(x), ty(y), 3, 0, Math.PI * 2);
      ctx.fillStyle = "#3b4a63";
      ctx.fill();
    }

    // linha de chegada
    const [sx, sy] = at(0, track.xy, cum);
    ctx.beginPath();
    ctx.moveTo(tx(sx) - 6, ty(sy) - 6);
    ctx.lineTo(tx(sx) + 6, ty(sy) + 6);
    ctx.strokeStyle = "#e6edf3";
    ctx.lineWidth = 2;
    ctx.stroke();

    // carros
    for (const car of cars) {
      const [x, y] = at(car.p, track.xy, cum);
      const driver = byNumber.get(car.n);
      const px = tx(x);
      const py = ty(y);

      // Indicador de DRS ativo (valores F1 OpenF1: 10, 12, 14 indicam asa traseira aberta)
      const hasDrs = car.drs === 10 || car.drs === 12 || car.drs === 14;
      if (hasDrs) {
        ctx.beginPath();
        ctx.arc(px, py, 11, 0, Math.PI * 2);
        ctx.strokeStyle = "#10b981"; // verde esmeralda DRS
        ctx.lineWidth = 2.5;
        ctx.stroke();

        ctx.fillStyle = "#10b981";
        ctx.font = "bold 8px monospace";
        ctx.textAlign = "center";
        ctx.fillText("DRS", px, py - 13);
      }

      ctx.beginPath();
      ctx.arc(px, py, 7, 0, Math.PI * 2);
      ctx.fillStyle = driver?.color ?? "#8b98a9";
      ctx.fill();
      ctx.lineWidth = 2;
      ctx.strokeStyle = "#0b0e14";
      ctx.stroke();

      if (car.pit === 1) {
        ctx.beginPath();
        ctx.arc(px, py, 10, 0, Math.PI * 2);
        ctx.strokeStyle = "#ffd166";
        ctx.lineWidth = 1.5;
        ctx.stroke();
      }
    }
  }, [track, cars, cum, byNumber]);

  return (
    <section className="panel relative flex min-h-0 flex-col" style={{ gridArea: "map" }}>
      <div className="flex items-baseline justify-between px-3 py-2">
        <h2 className="text-xs font-semibold" style={{ color: "var(--color-muted)" }}>
          MAPA 2D{track ? ` · ${track.circuit.toUpperCase()}` : ""}
        </h2>
        <span className="text-[10px]" style={{ color: "var(--color-dim)" }}>
          {track ? `${Math.round(track.length_m)} m · interpolado por arco` : "sem traçado"}
        </span>
      </div>
      <div className="relative min-h-0 flex-1">
        <canvas ref={canvasRef} className="absolute inset-0" />
        {!track && (
          <div className="absolute inset-0 flex items-center justify-center text-[11px]"
               style={{ color: "var(--color-dim)" }}>
            rode <code className="num">python -m tools.build_track</code> para gerar o traçado
          </div>
        )}
      </div>
    </section>
  );
}
