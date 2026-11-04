import { useMemo } from "react";
import type { Driver, Telemetry } from "../types";
import { Chart, type ChartSeries } from "./Chart";

interface Props {
  telemetry: Telemetry | null;
  roster: Driver[];
  status: string;
}

/** Reamostra `src` na grade de tempo `grid` (interpolação linear). */
function resample(grid: number[], srcT: number[], srcV: number[]): number[] {
  if (srcT.length === 0) return grid.map(() => 0);
  const out: number[] = [];
  let j = 0;
  for (const t of grid) {
    while (j < srcT.length - 2 && srcT[j + 1] < t) j++;
    const t0 = srcT[j];
    const t1 = srcT[j + 1] ?? t0;
    const v0 = srcV[j];
    const v1 = srcV[j + 1] ?? v0;
    const k = t1 > t0 ? Math.min(1, Math.max(0, (t - t0) / (t1 - t0))) : 0;
    out.push(v0 + k * (v1 - v0));
  }
  return out;
}

export function TelemetryCompare({ telemetry, roster, status }: Props) {
  const byNumber = useMemo(() => new Map(roster.map((d) => [d.number, d])), [roster]);

  const view = useMemo(() => {
    if (!telemetry || telemetry.series.length === 0) return null;
    const [a, b] = telemetry.series;
    const grid = a.t;
    const ca = byNumber.get(a.n)?.color ?? "#3671C6";
    const cb = b ? byNumber.get(b.n)?.color ?? "#FF8000" : "#8b98a9";

    const speed: ChartSeries[] = [
      { label: byNumber.get(a.n)?.code ?? `#${a.n}`, color: ca, data: a.speed },
    ];
    const pedals: ChartSeries[] = [
      { label: `${byNumber.get(a.n)?.code} acel`, color: ca, data: a.throttle },
      { label: `${byNumber.get(a.n)?.code} freio`, color: ca, data: a.brake, dash: true },
    ];
    const gear: ChartSeries[] = [
      { label: byNumber.get(a.n)?.code ?? `#${a.n}`, color: ca, data: a.gear },
    ];

    if (b) {
      speed.push({ label: byNumber.get(b.n)?.code ?? `#${b.n}`, color: cb,
                   data: resample(grid, b.t, b.speed) });
      pedals.push({ label: `${byNumber.get(b.n)?.code} acel`, color: cb,
                    data: resample(grid, b.t, b.throttle) });
      pedals.push({ label: `${byNumber.get(b.n)?.code} freio`, color: cb, dash: true,
                    data: resample(grid, b.t, b.brake) });
      gear.push({ label: byNumber.get(b.n)?.code ?? `#${b.n}`, color: cb,
                  data: resample(grid, b.t, b.gear) });
    }

    const zeroed = grid.map((t) => Math.round(t - grid[0]));
    return { t: zeroed, speed, pedals, gear };
  }, [telemetry, byNumber]);

  return (
    <section className="panel flex min-h-0 flex-col" style={{ gridArea: "tel" }}>
      <div className="flex items-baseline justify-between px-3 py-1.5">
        <h2 className="text-xs font-semibold" style={{ color: "var(--color-muted)" }}>
          TELEMETRIA COMPARATIVA
        </h2>
        <span className="text-[10px]" style={{ color: "var(--color-dim)" }}>
          {view
            ? `${view.t.length} amostras · janela de ${view.t[view.t.length - 1] ?? 0}s`
            : "aguardando telemetria…"}
        </span>
      </div>

      {view ? (
        <div className="flex min-h-0 flex-1 gap-3 px-2 pb-2">
          <Chart title="VELOCIDADE" unit="km/h" t={view.t} series={view.speed} yMin={0} yMax={360} />
          <Chart title="ACELERADOR / FREIO" unit="%" t={view.t} series={view.pedals} yMin={0} yMax={100} />
          <Chart title="MARCHA" unit="g" t={view.t} series={view.gear} yMin={0} yMax={8} />
        </div>
      ) : (
        <div className="flex flex-1 items-center justify-center text-[11px]" style={{ color: "var(--color-dim)" }}>
          {status === "conectado" ? "buscando telemetria dos líderes…" : "sem conexão"}
        </div>
      )}
    </section>
  );
}
