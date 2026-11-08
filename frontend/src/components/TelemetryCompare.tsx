import { useMemo, useState } from "react";
import type { Driver, Telemetry, Track } from "../types";
import { Chart, type ChartSeries, type ChartTurnMarker } from "./Chart";

interface Props {
  telemetry: Telemetry | null;
  roster: Driver[];
  status: string;
  driverA: number | null;
  driverB: number | null;
  onSelectDriverA: (num: number) => void;
  onSelectDriverB: (num: number) => void;
  onSwapDrivers: () => void;
  track?: Track | null;
  selectedLap?: number | null;
  onSelectLap?: (lap: number | null) => void;
  currentSessionLap?: number | null;
}

type ViewTab = "speed_delta" | "pedals_gear" | "all";

/** Reamostra `src` na grade de coordenadas `grid` (interpolação linear). */
function resample(grid: number[], srcX: number[], srcY: number[]): number[] {
  if (srcX.length === 0 || srcY.length === 0) return grid.map(() => 0);
  const out: number[] = [];
  let j = 0;
  for (const x of grid) {
    while (j < srcX.length - 2 && srcX[j + 1] < x) j++;
    const x0 = srcX[j];
    const x1 = srcX[j + 1] ?? x0;
    const y0 = srcY[j];
    const y1 = srcY[j + 1] ?? y0;
    const k = x1 > x0 ? Math.min(1, Math.max(0, (x - x0) / (x1 - x0))) : 0;
    out.push(y0 + k * (y1 - y0));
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
  track,
  selectedLap = null,
  onSelectLap,
  currentSessionLap = 14,
}: Props) {
  const [alignMode, setAlignMode] = useState<"spatial" | "temporal">("spatial");
  const [activeTab, setActiveTab] = useState<ViewTab>("speed_delta");
  const byNumber = useMemo(() => new Map(roster.map((d) => [d.number, d])), [roster]);

  // Marcadores de curva do circuito projetados em metros
  const turnMarkers = useMemo<ChartTurnMarker[]>(() => {
    if (!track?.turns || !track.length_m) return [];
    return track.turns.map((t) => ({
      n: t.n,
      name: t.name,
      d: Math.round(t.p * track.length_m),
    }));
  }, [track]);

  const view = useMemo(() => {
    if (!telemetry || telemetry.series.length === 0) return null;
    const [a, b] = telemetry.series;

    // Determina se podemos usar alinhamento espacial por distância
    const hasSpatial = Boolean(a.d && a.d.length === a.speed.length && (!b || (b.d && b.d.length > 0)));
    const isSpatial = alignMode === "spatial" && hasSpatial;

    const grid = isSpatial ? (a.d as number[]) : a.t;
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

    let deltaSpeed: ChartSeries[] | null = null;
    let deltaTime: ChartSeries[] | null = null;

    if (b) {
      const codeB = db?.code ?? `#${b.n}`;
      const srcCoordB = isSpatial ? (b.d as number[]) : b.t;

      const speedB = resample(grid, srcCoordB, b.speed);
      speed.push({ label: codeB, color: cb, data: speedB });
      pedals.push({
        label: `${codeB} acel`,
        color: cb,
        data: resample(grid, srcCoordB, b.throttle),
      });
      pedals.push({
        label: `${codeB} freio`,
        color: cb,
        dash: true,
        data: resample(grid, srcCoordB, b.brake),
      });
      gear.push({
        label: codeB,
        color: cb,
        data: resample(grid, srcCoordB, b.gear),
      });

      // 1. Delta de Velocidade (Speed A - Speed B)
      const diffSpeed = a.speed.map((v, i) => Math.round((v - (speedB[i] ?? v)) * 10) / 10);
      deltaSpeed = [
        {
          label: `Δ km/h (${da?.code ?? "A"} - ${codeB})`,
          color: "#38bdf8",
          data: diffSpeed,
        },
      ];

      // 2. Delta de Tempo Corner-by-Corner (apenas em modo espacial)
      if (isSpatial) {
        const timeB = resample(grid, srcCoordB, b.t);
        // diffTime > 0 significa que B demorou mais para chegar à mesma distância (A está à frente)
        const diffTime = a.t.map((tA, i) => Math.round(((timeB[i] ?? tA) - tA) * 1000) / 1000);
        deltaTime = [
          {
            label: `Δ Tempo (${da?.code ?? "A"} vs ${codeB})`,
            color: "#a855f7",
            data: diffTime,
          },
        ];
      }
    }

    const xCoord = isSpatial ? grid : grid.map((t) => Math.round(t - grid[0]));

    // Filtra curvas visíveis na janela atual de distância
    const visibleTurns = isSpatial
      ? turnMarkers.filter((tm) => tm.d >= (grid[0] ?? 0) && tm.d <= (grid[grid.length - 1] ?? 0))
      : [];

    return {
      coords: xCoord,
      isSpatial,
      speed,
      pedals,
      gear,
      deltaSpeed,
      deltaTime,
      visibleTurns,
      lapNum: telemetry.lap,
      rangeText: isSpatial
        ? `${Math.round(grid[grid.length - 1] ?? 0)} m (${grid.length} pts)`
        : `${Math.round((grid[grid.length - 1] ?? 0) - grid[0])} s (${grid.length} pts)`,
    };
  }, [telemetry, byNumber, alignMode, turnMarkers]);

  const driverAObj = driverA != null ? byNumber.get(driverA) : null;
  const driverBObj = driverB != null ? byNumber.get(driverB) : null;

  // Lista de voltas disponíveis para navegação
  const maxLap = Math.max(14, currentSessionLap ?? 14);
  const availableLaps = useMemo(() => {
    const list: number[] = [];
    for (let i = maxLap; i >= 1; i--) {
      list.push(i);
    }
    return list;
  }, [maxLap]);

  return (
    <section className="panel flex min-h-0 flex-col" style={{ gridArea: "tel" }}>
      {/* Barra de Controles da Telemetria */}
      <div className="flex flex-wrap items-center justify-between gap-2 px-3 py-1.5 border-b border-[var(--color-border)]">
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="text-xs font-semibold tracking-wider text-[var(--color-muted)]">
            TELEMETRIA COMPARATIVA
          </h2>

          {/* Toggle de Modo: Espacial (Metros) vs Temporal (Segundos) */}
          <div className="flex items-center bg-[#0d1117] rounded p-0.5 border border-[#2b3342] text-[10px] font-bold">
            <button
              onClick={() => setAlignMode("spatial")}
              title="Alinhamento métrico corner-by-corner por distância"
              className={`px-2 py-0.5 rounded transition-all cursor-pointer ${
                alignMode === "spatial"
                  ? "bg-cyan-500/20 text-cyan-300 border border-cyan-500/40 font-black shadow-sm"
                  : "text-slate-400 hover:text-white"
              }`}
            >
              📏 DISTÂNCIA (m)
            </button>
            <button
              onClick={() => setAlignMode("temporal")}
              title="Alinhamento cronológico por tempo de sessão"
              className={`px-2 py-0.5 rounded transition-all cursor-pointer ${
                alignMode === "temporal"
                  ? "bg-purple-500/20 text-purple-300 border border-purple-500/40 font-black shadow-sm"
                  : "text-slate-400 hover:text-white"
              }`}
            >
              ⏱️ TEMPO (s)
            </button>
          </div>

          {/* Seletor Head-to-Head */}
          <div className="flex items-center gap-1.5 bg-[#12151c] px-2 py-0.5 rounded border border-[#2b3342]">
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

          {/* Seletor de Voltas (Lap Alignment) */}
          {onSelectLap && (
            <div className="flex items-center gap-1 bg-[#12151c] px-2 py-0.5 rounded border border-[#2b3342] text-[11px]">
              <span className="text-slate-400 font-semibold text-[10px]">VOLTA:</span>
              <select
                aria-label="Selecionar Volta para Comparação"
                value={selectedLap ?? ""}
                onChange={(e) => onSelectLap(e.target.value === "" ? null : Number(e.target.value))}
                className="bg-transparent text-xs font-bold text-cyan-300 cursor-pointer focus:outline-none pr-1"
                style={{ colorScheme: "dark" }}
              >
                <option value="" className="bg-[#1a1e27] text-white">
                  Volta Atual {view?.lapNum ? `(L${view.lapNum})` : ""}
                </option>
                {availableLaps.map((lp) => (
                  <option key={`lap-opt-${lp}`} value={lp} className="bg-[#1a1e27] text-white">
                    Volta {lp}
                  </option>
                ))}
              </select>
            </div>
          )}

          {/* Abas de Modo de Visualização (Organização Ergonômica) */}
          <div className="flex items-center bg-[#0d1117] rounded p-0.5 border border-[#2b3342] text-[10px] font-bold">
            <button
              onClick={() => setActiveTab("speed_delta")}
              title="Velocidade e Deltas em gráficos amplos"
              className={`px-2 py-0.5 rounded transition-all cursor-pointer ${
                activeTab === "speed_delta"
                  ? "bg-slate-700/80 text-white font-black shadow-sm"
                  : "text-slate-400 hover:text-white"
              }`}
            >
              🏁 Velocidade & Deltas
            </button>
            <button
              onClick={() => setActiveTab("pedals_gear")}
              title="Acelerador, Freio e Marchas em amplitude total"
              className={`px-2 py-0.5 rounded transition-all cursor-pointer ${
                activeTab === "pedals_gear"
                  ? "bg-slate-700/80 text-white font-black shadow-sm"
                  : "text-slate-400 hover:text-white"
              }`}
            >
              ⚡ Pedais & Câmbio
            </button>
            <button
              onClick={() => setActiveTab("all")}
              title="Visão com todos os gráficos"
              className={`px-2 py-0.5 rounded transition-all cursor-pointer ${
                activeTab === "all"
                  ? "bg-slate-700/80 text-white font-black shadow-sm"
                  : "text-slate-400 hover:text-white"
              }`}
            >
              📊 Todos
            </button>
          </div>
        </div>

        {/* Status e Curvas Visíveis na Pista */}
        <div className="flex items-center gap-2">
          {view?.visibleTurns && view.visibleTurns.length > 0 && (
            <div className="hidden md:flex items-center gap-1 overflow-hidden max-w-[260px]">
              {view.visibleTurns.slice(0, 10).map((t) => (
                <span
                  key={`turn-${t.n}`}
                  title={`${t.name} (${t.d}m)`}
                  className="px-1.5 py-0.5 rounded bg-cyan-950/40 border border-cyan-800/40 text-[9px] font-mono text-cyan-300 font-bold"
                >
                  T{t.n}
                </span>
              ))}
              {view.visibleTurns.length > 10 && (
                <span className="text-[9px] text-slate-500 font-mono">+{view.visibleTurns.length - 10}</span>
              )}
            </div>
          )}
          <span className="text-[10px] text-[var(--color-dim)] font-mono">
            {view ? view.rangeText : "aguardando telemetria…"}
          </span>
        </div>
      </div>

      {/* Conteúdo dos Gráficos com Layout Amplo e Despoluído */}
      {view ? (
        <div className="flex min-h-0 flex-1 p-2">
          {/* Aba 1: Velocidade & Deltas (Modo Principal F1) */}
          {activeTab === "speed_delta" && (
            <div className="grid grid-cols-1 md:grid-cols-3 gap-3 w-full h-full min-h-0">
              <Chart
                title="VELOCIDADE"
                unit="km/h"
                xUnit={view.isSpatial ? "m" : "s"}
                t={view.coords}
                series={view.speed}
                yMin={0}
                yMax={360}
                turns={view.visibleTurns}
                showTurnBadges={true}
              />
              {view.deltaSpeed && (
                <Chart
                  title="DELTA VELOCIDADE"
                  unit="km/h"
                  xUnit={view.isSpatial ? "m" : "s"}
                  t={view.coords}
                  series={view.deltaSpeed}
                  turns={view.visibleTurns}
                  showTurnBadges={false}
                />
              )}
              {view.deltaTime && (
                <Chart
                  title="DELTA TEMPO (A vs B)"
                  unit="s"
                  xUnit="m"
                  t={view.coords}
                  series={view.deltaTime}
                  turns={view.visibleTurns}
                  showTurnBadges={false}
                />
              )}
            </div>
          )}

          {/* Aba 2: Pedais & Câmbio */}
          {activeTab === "pedals_gear" && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3 w-full h-full min-h-0">
              <Chart
                title="ACELERADOR / FREIO"
                unit="%"
                xUnit={view.isSpatial ? "m" : "s"}
                t={view.coords}
                series={view.pedals}
                yMin={0}
                yMax={100}
                turns={view.visibleTurns}
                showTurnBadges={true}
              />
              <Chart
                title="MARCHA"
                unit="gear"
                xUnit={view.isSpatial ? "m" : "s"}
                t={view.coords}
                series={view.gear}
                yMin={0}
                yMax={8}
                turns={view.visibleTurns}
                showTurnBadges={false}
              />
            </div>
          )}

          {/* Aba 3: Todos os Gráficos (Visão Completa em Grid) */}
          {activeTab === "all" && (
            <div className="grid grid-cols-2 lg:grid-cols-5 gap-2 w-full h-full min-h-0 overflow-x-auto">
              <Chart
                title="VELOCIDADE"
                unit="km/h"
                xUnit={view.isSpatial ? "m" : "s"}
                t={view.coords}
                series={view.speed}
                yMin={0}
                yMax={360}
                turns={view.visibleTurns}
                showTurnBadges={true}
              />
              {view.deltaSpeed && (
                <Chart
                  title="DELTA VELOCIDADE"
                  unit="km/h"
                  xUnit={view.isSpatial ? "m" : "s"}
                  t={view.coords}
                  series={view.deltaSpeed}
                  turns={view.visibleTurns}
                  showTurnBadges={false}
                />
              )}
              {view.deltaTime && (
                <Chart
                  title="DELTA TEMPO"
                  unit="s"
                  xUnit="m"
                  t={view.coords}
                  series={view.deltaTime}
                  turns={view.visibleTurns}
                  showTurnBadges={false}
                />
              )}
              <Chart
                title="ACELERADOR / FREIO"
                unit="%"
                xUnit={view.isSpatial ? "m" : "s"}
                t={view.coords}
                series={view.pedals}
                yMin={0}
                yMax={100}
                turns={view.visibleTurns}
                showTurnBadges={false}
              />
              <Chart
                title="MARCHA"
                unit="g"
                xUnit={view.isSpatial ? "m" : "s"}
                t={view.coords}
                series={view.gear}
                yMin={0}
                yMax={8}
                turns={view.visibleTurns}
                showTurnBadges={false}
              />
            </div>
          )}
        </div>
      ) : (
        <div className="flex flex-1 items-center justify-center text-[11px] text-[var(--color-dim)]">
          {status === "conectado" ? "buscando telemetria dos pilotos selecionados…" : "sem conexão"}
        </div>
      )}
    </section>
  );
}
