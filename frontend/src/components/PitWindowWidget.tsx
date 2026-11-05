import { useState, useMemo } from "react";
import type { Driver, StrategyItem, TowerRow } from "../types";

interface Props {
  strategy: StrategyItem[];
  rows: TowerRow[];
  roster: Driver[];
  selectedDriverNumber: number | null;
  onSelectDriver: (n: number) => void;
  trackCondition?: string;
}

export function PitWindowWidget({
  strategy,
  rows,
  roster,
  selectedDriverNumber,
  onSelectDriver,
  trackCondition = "green",
}: Props) {
  const [filterMode, setFilterMode] = useState<"all" | "viable">("all");

  const driverMap = useMemo(() => new Map(roster.map((d) => [d.number, d])), [roster]);
  const rowMap = useMemo(() => new Map(rows.map((r) => [r.n, r])), [rows]);

  // Piloto selecionado ativo (ou o líder)
  const activeNumber = selectedDriverNumber ?? rows[0]?.n ?? strategy[0]?.n ?? null;
  const activeStrat = strategy.find((s) => s.n === activeNumber);
  const activeRow = activeNumber !== null ? rowMap.get(activeNumber) : null;
  const activeDriver = activeNumber !== null ? driverMap.get(activeNumber) : null;

  const filteredStrategy = useMemo(() => {
    if (filterMode === "viable") {
      return strategy.filter((s) => s.undercut_viable);
    }
    return strategy;
  }, [strategy, filterMode]);

  return (
    <div className="flex flex-col h-full overflow-hidden text-xs">
      {/* Mini banner de status de pit lane */}
      <div className="flex items-center justify-between px-2 py-1.5 bg-zinc-900/90 border-b border-zinc-800">
        <div className="flex items-center gap-2">
          <span className="font-mono font-bold text-amber-400">⏱️ JANELA DE BOX</span>
          <span
            className={`text-[9px] uppercase px-1.5 py-0.2 rounded font-semibold ${
              trackCondition === "SC"
                ? "bg-amber-950 text-amber-300 border border-amber-800"
                : trackCondition === "VSC"
                ? "bg-yellow-950 text-yellow-300 border border-yellow-800"
                : "bg-emerald-950 text-emerald-300 border border-emerald-800"
            }`}
          >
            {trackCondition === "green" ? "Pista Livre" : trackCondition}
          </span>
        </div>
        <div className="flex items-center gap-1">
          <button
            onClick={() => setFilterMode("all")}
            className={`px-1.5 py-0.5 rounded text-[10px] ${
              filterMode === "all" ? "bg-zinc-700 text-white font-bold" : "text-zinc-500 hover:text-zinc-300"
            }`}
          >
            GRID
          </button>
          <button
            onClick={() => setFilterMode("viable")}
            className={`px-1.5 py-0.5 rounded text-[10px] ${
              filterMode === "viable" ? "bg-amber-600/60 text-amber-200 font-bold" : "text-zinc-500 hover:text-zinc-300"
            }`}
          >
            UNDERCUTS
          </button>
        </div>
      </div>

      {/* Destaque do Piloto Selecionado */}
      {activeStrat && activeDriver && (
        <div className="p-2.5 bg-gradient-to-r from-zinc-900 to-zinc-800/80 border-b border-zinc-700/60 flex flex-col gap-1.5">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <span className="w-2 h-4 rounded-full" style={{ backgroundColor: activeDriver.color }} />
              <div>
                <span className="font-bold text-zinc-100 text-sm">
                  P{activeStrat.current_pos} {activeStrat.code} #{activeStrat.n}
                </span>
                <span className="text-[10px] text-zinc-400 ml-1.5">{activeDriver.team}</span>
              </div>
            </div>
            <div className="text-right font-mono">
              <div className="text-[11px] text-zinc-400">
                Perda no Pit: <span className="text-amber-400 font-bold">{activeStrat.pit_loss_s.toFixed(1)}s</span>
              </div>
            </div>
          </div>

          {/* Gráfico / Barra de Retorno de Tráfego */}
          <div className="bg-black/50 p-2 rounded border border-zinc-800/80 flex flex-col gap-1">
            <div className="flex items-center justify-between text-[11px]">
              <span className="text-zinc-400">Posição Atual:</span>
              <span className="font-bold text-emerald-400">P{activeStrat.current_pos}</span>
            </div>
            <div className="flex items-center justify-between text-[11px]">
              <span className="text-zinc-400">Retorno após Pit Stop:</span>
              <span className="font-bold text-amber-400">
                P{activeStrat.predicted_return_pos}{" "}
                <span className="text-[10px] font-normal text-zinc-400">
                  (-{(activeStrat.predicted_return_pos ?? 1) - (activeStrat.current_pos ?? 1)} posições)
                </span>
              </span>
            </div>
            <div className="flex items-center justify-between text-[10px] text-zinc-400 border-t border-zinc-800/60 pt-1 mt-0.5">
              <span>
                Sai atrás de:{" "}
                <strong className="text-zinc-200">{activeStrat.rejoin_behind_code || "Ninguém (Líder)"}</strong>
              </span>
              <span>
                Sai à frente de:{" "}
                <strong className="text-zinc-200">{activeStrat.rejoin_ahead_code || "Fim do grid"}</strong>
              </span>
            </div>
          </div>

          {/* Pneu atual */}
          {activeRow && (
            <div className="flex items-center justify-between text-[10px] text-zinc-400 px-0.5">
              <span>
                Composto: <strong className="text-zinc-200">{activeRow.compound || "—"}</strong> ({activeRow.tyre_age}{" "}
                voltas)
              </span>
              {activeStrat.undercut_viable && (
                <span className="text-amber-400 font-bold animate-pulse">
                  ⚡ Oportunidade de Undercut em {activeStrat.undercut_target}
                </span>
              )}
            </div>
          )}
        </div>
      )}

      {/* Lista do Grid */}
      <div className="flex-1 overflow-y-auto divide-y divide-zinc-800/60 custom-scroll">
        {filteredStrategy.map((s) => {
          const d = driverMap.get(s.n);
          const isSelected = s.n === activeNumber;
          return (
            <div
              key={`pit-${s.n}`}
              onClick={() => onSelectDriver(s.n)}
              className={`px-2.5 py-1.5 flex items-center justify-between cursor-pointer transition-colors ${
                isSelected ? "bg-sky-950/40 border-l-2 border-sky-400" : "hover:bg-zinc-800/40"
              }`}
            >
              <div className="flex items-center gap-2">
                <span className="w-1.5 h-3 rounded-full" style={{ backgroundColor: d?.color || "#e10600" }} />
                <span className="font-mono font-bold text-zinc-300">
                  P{s.current_pos} {s.code}
                </span>
                {s.undercut_viable && (
                  <span className="text-[8px] px-1 rounded bg-amber-950/70 text-amber-300 border border-amber-800 font-bold uppercase">
                    ✂️ Undercut
                  </span>
                )}
              </div>

              <div className="flex items-center gap-3 font-mono text-[11px]">
                <div className="text-right">
                  <span className="text-zinc-500 text-[9px] mr-1">Retorna</span>
                  <span className="font-bold text-amber-300">P{s.predicted_return_pos}</span>
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
