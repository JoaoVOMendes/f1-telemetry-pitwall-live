import { useState } from "react";
import type { RaceControlEvent } from "../types";

interface Props {
  events: RaceControlEvent[];
}

export function RaceControlTicker({ events }: Props) {
  const [historyOpen, setHistoryOpen] = useState(false);

  // Evento mais recente
  const latest = events[0] ?? null;

  // Status geral da prova
  let trackStatus = "🟢 BANDEIRA VERDE";
  let statusBg = "bg-emerald-950/70 border-emerald-500/40 text-emerald-300";

  const msg = latest?.message.toUpperCase() || "";
  const isRed = latest?.flag === "RED" || msg.includes("RED FLAG");
  const isSC = latest?.category === "SafetyCar" || msg.includes("SAFETY CAR");
  const isVSC = latest?.category === "VSC" || msg.includes("VIRTUAL SAFETY CAR");
  const isYellow = latest?.flag === "YELLOW" || msg.includes("YELLOW");

  if (isRed) {
    trackStatus = "🔴 BANDEIRA VERMELHA";
    statusBg = "bg-rose-950/90 border-rose-500 text-rose-200 animate-pulse";
  } else if (isSC) {
    trackStatus = "🚗 SAFETY CAR";
    statusBg = "bg-amber-950/90 border-amber-500 text-amber-200 font-bold animate-pulse";
  } else if (isVSC) {
    trackStatus = "🟡 VSC ATIVO";
    statusBg = "bg-amber-950/80 border-amber-600/70 text-amber-300";
  } else if (isYellow) {
    trackStatus = "🟡 BANDEIRA AMARELA";
    statusBg = "bg-yellow-950/80 border-yellow-500/80 text-yellow-300";
  }

  return (
    <>
      <section
        className="flex items-center justify-between gap-3 px-3 py-1 bg-[#10141d] border border-[#222b3a] rounded-lg shadow-sm text-xs select-none"
        style={{ gridArea: "rc" }}
      >
        {/* Lado Esquerdo: Pill de Status Geral da FIA */}
        <div className="flex items-center gap-2">
          <div className={`px-2.5 py-0.5 rounded text-[10px] font-black tracking-wider uppercase border ${statusBg}`}>
            {trackStatus}
          </div>
          <span className="text-[10px] font-bold text-zinc-500 uppercase tracking-widest hidden sm:inline">
            FIA RACE CONTROL
          </span>
        </div>

        {/* Centro: Ticker com a mensagem mais recente ou status */}
        <div className="min-w-0 flex-1 flex items-center gap-2">
          {latest ? (
            <div className="flex items-center gap-2 min-w-0 text-[11px] text-zinc-200 truncate">
              <span className="text-[10px] text-zinc-400 font-mono shrink-0">
                {latest.scope ? `[${latest.scope}${latest.sector ? ` S${latest.sector}` : ""}]` : "[PISTA]"}
              </span>
              <span className="truncate font-medium">{latest.message}</span>
            </div>
          ) : (
            <span className="text-[11px] text-zinc-500 italic">Pista limpa · Nenhum incidente registrado</span>
          )}
        </div>

      {/* Lado Direito: Botão para abrir o log histórico completo */}
      <button
        onClick={() => setHistoryOpen(true)}
        className="text-[10px] px-2.5 py-1 rounded bg-[#161c28] hover:bg-[#20293a] text-cyan-400 font-mono font-bold border border-[#2b3548] transition-colors shrink-0 flex items-center gap-1.5 cursor-pointer shadow-xs"
        title="Abrir janela suspensa com o histórico de determinações e punições da FIA"
      >
        <span>📋 DETERMINAÇÕES FIA</span>
        <span className="bg-cyan-950/80 border border-cyan-500/40 px-1.5 py-0.2 rounded text-cyan-300 text-[10px]">
          {events.length}
        </span>
      </button>
      </section>

      {/* Modal / Gaveta de Histórico Completo de Mensagens */}
      {historyOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-xs p-4">
          <div className="bg-[#121620] border border-[#2b3548] rounded-xl shadow-2xl max-w-lg w-full max-h-[80vh] flex flex-col overflow-hidden">
            <div className="flex items-center justify-between px-4 py-3 border-b border-zinc-800 bg-[#161c28]">
              <div className="flex items-center gap-2">
                <span className="text-base">🏁</span>
                <h3 className="font-bold text-sm text-zinc-100 uppercase tracking-wider">
                  FIA Race Control · Mensagens Oficiais
                </h3>
              </div>
              <button
                onClick={() => setHistoryOpen(false)}
                className="text-zinc-400 hover:text-white p-1 rounded hover:bg-zinc-800 text-sm font-bold"
              >
                ✕
              </button>
            </div>

            <div className="flex-1 overflow-y-auto p-3 space-y-2 custom-scroll">
              {events.length === 0 ? (
                <div className="text-center py-8 text-zinc-500 text-xs">
                  Nenhuma mensagem registrada pela direção de prova nesta sessão.
                </div>
              ) : (
                events.map((rc, idx) => {
                  const m = rc.message.toUpperCase();
                  const isY = rc.flag === "YELLOW" || m.includes("YELLOW");
                  const isG = rc.flag === "GREEN" || m.includes("CLEAR");
                  const isR = rc.flag === "RED" || m.includes("RED");
                  const isS = rc.category === "SafetyCar" || m.includes("SAFETY CAR");
                  const isV = rc.category === "VSC" || m.includes("VIRTUAL SAFETY CAR");

                  let bColor = "bg-zinc-800 text-zinc-300 border-zinc-700";
                  let bTitle = rc.category;
                  if (isR) {
                    bColor = "bg-rose-950 text-rose-300 border-rose-600";
                    bTitle = "RED FLAG";
                  } else if (isS) {
                    bColor = "bg-amber-950 text-amber-300 border-amber-500 font-bold";
                    bTitle = "SAFETY CAR";
                  } else if (isV) {
                    bColor = "bg-amber-950 text-amber-300 border-amber-600";
                    bTitle = "VSC";
                  } else if (isY) {
                    bColor = "bg-yellow-950 text-yellow-300 border-yellow-600";
                    bTitle = "YELLOW FLAG";
                  } else if (isG) {
                    bColor = "bg-emerald-950 text-emerald-300 border-emerald-600";
                    bTitle = "CLEAR";
                  }

                  return (
                    <div
                      key={`hist-${idx}`}
                      className="bg-[#181f2c] border border-zinc-800/80 rounded-lg p-2.5 text-xs flex flex-col gap-1 shadow-xs"
                    >
                      <div className="flex items-center justify-between">
                        <span className={`text-[9px] px-1.5 py-0.5 rounded font-mono font-bold uppercase border ${bColor}`}>
                          {bTitle}
                        </span>
                        {rc.scope && (
                          <span className="text-[10px] text-zinc-400 font-mono">
                            {rc.scope} {rc.sector ? `Setor ${rc.sector}` : ""}
                          </span>
                        )}
                      </div>
                      <p className="text-zinc-200 font-medium text-[11px] leading-snug mt-0.5">
                        {rc.message}
                      </p>
                    </div>
                  );
                })
              )}
            </div>

            <div className="p-3 border-t border-zinc-800/80 bg-[#141924] flex justify-end">
              <button
                onClick={() => setHistoryOpen(false)}
                className="px-3 py-1 bg-zinc-800 hover:bg-zinc-700 text-zinc-200 rounded text-xs font-semibold"
              >
                Fechar
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
