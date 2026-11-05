import { useMemo } from "react";
import type { Driver, Telemetry } from "../types";
import { Chart, type ChartSeries } from "./Chart";

interface Props {
  telemetry: Telemetry | null;
  roster: Driver[];
  status: string;
  driverA: number | null;
  driverB: number | null;
  onSelectDriverA: (num: number) => void;
  onSelectDriverB: (num: number) => void;
  onSwapDrivers: () => void;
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

export function TelemetryCompare({
  telemetry,
  roster,
  status,
  driverA,
  driverB,
  onSelectDriverA,
  onSelectDriverB,
  onSwapDrivers,
}: Props) {
  const byNumber = useMemo(() => new Map(roster.map((d) => [d.number, d])), [roster]);

  const view = useMemo(() => {
    if (!telemetry || telemetry.series.length === 0) return null;
    const [a, b] = telemetry.series;
    const grid = a.t;
    const ca = byNumber.get(a.n)?.color ?? "#3671C6";
    const cb = b ? byNumber.get(b.n)?.color ?? "#FF8000" : "#8b98a9";

    const da = byNumber.get(a.n);
    const db = b ? byNumber.get(b.n) : null;

    const speed: ChartSeries[] = [
      { label: da?.code ?? `#${a.n}`, color: ca, data: a.speed },
    ];
    const pedals: ChartSeries[] = [
      { label: `${da?.code ?? `#${a.n}`} acel`, color: ca, data: a.throttle },
      { label: `${da?.code ?? `#${a.n}`} freio`, color: ca, data: a.brake, dash: true },
    ];
    const gear: ChartSeries[] = [
      { label: da?.code ?? `#${a.n}`, color: ca, data: a.gear },
    ];

    let delta: ChartSeries[] | null = null;

    if (b) {
      const codeB = db?.code ?? `#${b.n}`;
      const speedB = resample(grid, b.t, b.speed);
      speed.push({ label: codeB, color: cb, data: speedB });
      pedals.push({ label: `${codeB} acel`, color: cb,
                    data: resample(grid, b.t, b.throttle) });
      pedals.push({ label: `${codeB} freio`, color: cb, dash: true,
                    data: resample(grid, b.t, b.brake) });
      gear.push({ label: codeB, color: cb,
                  data: resample(grid, b.t, b.gear) });

      // Delta de velocidade instantânea: (Speed A - Speed B)
      const diffSpeed = a.speed.map((v, i) => Math.round((v - (speedB[i] ?? v)) * 10) / 10);
      delta = [
        {
          label: `Δ ${da?.code ?? "A"} vs ${codeB}`,
          color: "#38bdf8",
          data: diffSpeed,
        },
      ];
    }

    const zeroed = grid.map((t) => Math.round(t - grid[0]));
    return { t: zeroed, speed, pedals, gear, delta };
  }, [telemetry, byNumber]);

  const driverAObj = driverA != null ? byNumber.get(driverA) : null;
  const driverBObj = driverB != null ? byNumber.get(driverB) : null;

  return (
    <section className="panel flex min-h-0 flex-col" style={{ gridArea: "tel" }}>
      <div className="flex flex-wrap items-center justify-between gap-2 px-3 py-1.5 border-b border-[var(--color-border)]">
        <div className="flex items-center gap-2">
          <h2 className="text-xs font-semibold tracking-wider" style={{ color: "var(--color-muted)" }}>
            TELEMETRIA COMPARATIVA
          </h2>

          {/* Seletor Head-to-Head */}
          <div className="flex items-center gap-1.5 ml-2 bg-[#12151c] px-2 py-0.5 rounded border border-[#2b3342]">
            {/* Piloto A */}
            <div className="flex items-center gap-1">
              <span
                className="w-2.5 h-2.5 rounded-full inline-block shrink-0 shadow-sm"
                style={{ backgroundColor: driverAObj?.color ?? "#3671C6" }}
              />
              <select
                aria-label="Selecionar Piloto A"
                value={driverA ?? ""}
                onChange={(e) => onSelectDriverA(Number(e.target.value))}
                className="bg-transparent text-xs font-bold cursor-pointer text-white focus:outline-none pr-1"
                style={{ colorScheme: "dark" }}
              >
                {roster.map((d) => (
                  <option key={`a-${d.number}`} value={d.number} className="bg-[#1a1e27] text-white">
                    #{d.number} {d.code} - {d.name}
                  </option>
                ))}
              </select>
            </div>

            {/* Botão de Swap / VS */}
            <button
              onClick={onSwapDrivers}
              title="Inverter pilotos (Swap)"
              className="text-[10px] font-black px-1.5 py-0.5 rounded bg-[#1e2330] hover:bg-[#2e374d] text-cyan-400 transition-colors cursor-pointer border border-[#3b455b]"
            >
              VS ⇄
            </button>

            {/* Piloto B */}
            <div className="flex items-center gap-1">
              <span
                className="w-2.5 h-2.5 rounded-full inline-block shrink-0 shadow-sm"
                style={{ backgroundColor: driverBObj?.color ?? "#FF8000" }}
              />
              <select
                aria-label="Selecionar Piloto B"
                value={driverB ?? ""}
                onChange={(e) => onSelectDriverB(Number(e.target.value))}
                className="bg-transparent text-xs font-bold cursor-pointer text-white focus:outline-none pr-1"
                style={{ colorScheme: "dark" }}
              >
                {roster.map((d) => (
                  <option key={`b-${d.number}`} value={d.number} className="bg-[#1a1e27] text-white">
                    #{d.number} {d.code} - {d.name}
                  </option>
                ))}
              </select>
            </div>
          </div>
        </div>

        <span className="text-[10px]" style={{ color: "var(--color-dim)" }}>
          {view
            ? `${view.t.length} amostras · janela de ${view.t[view.t.length - 1] ?? 0}s`
            : "aguardando telemetria…"}
        </span>
      </div>

      {view ? (
        <div className="flex min-h-0 flex-1 gap-2.5 px-2 pb-2 pt-1">
          <Chart title="VELOCIDADE" unit="km/h" t={view.t} series={view.speed} yMin={0} yMax={360} />
          {view.delta && (
            <Chart title="DELTA VELOCIDADE (A - B)" unit="km/h" t={view.t} series={view.delta} />
          )}
          <Chart title="ACELERADOR / FREIO" unit="%" t={view.t} series={view.pedals} yMin={0} yMax={100} />
          <Chart title="MARCHA" unit="g" t={view.t} series={view.gear} yMin={0} yMax={8} />
        </div>
      ) : (
        <div className="flex flex-1 items-center justify-center text-[11px]" style={{ color: "var(--color-dim)" }}>
          {status === "conectado" ? "buscando telemetria dos pilotos selecionados…" : "sem conexão"}
        </div>
      )}
    </section>
  );
}
