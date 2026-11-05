import { useMemo, useRef, useState } from "react";
import type { Driver, RadioItem, StrategyItem } from "../types";

interface Props {
  radios: RadioItem[];
  strategy: StrategyItem[];
  roster: Driver[];
}

export function RadioFeed({ radios, strategy, roster }: Props) {
  const [tab, setTab] = useState<"strategy" | "radio">("strategy");
  const [voiceMuted, setVoiceMuted] = useState(false);
  const [radioFx, setRadioFx] = useState(true);
  const [speakingText, setSpeakingText] = useState<string | null>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);

  const driverMap = useMemo(() => {
    const map = new Map<number, Driver>();
    for (const d of roster) {
      map.set(d.number, d);
    }
    return map;
  }, [roster]);

  const speak = (text: string) => {
    if (voiceMuted || !text) return;
    setSpeakingText(text);
    if (!audioRef.current) {
      audioRef.current = new Audio();
      audioRef.current.onended = () => setSpeakingText(null);
      audioRef.current.onerror = () => setSpeakingText(null);
    }
    audioRef.current.src = `/tts?text=${encodeURIComponent(text)}&fx=${radioFx}`;
    audioRef.current.play().catch((err) => {
      console.warn("Reprodução automática bloqueada pelo navegador:", err);
      setSpeakingText(null);
    });
  };

  return (
    <section className="panel flex flex-col p-3 overflow-hidden" style={{ gridArea: "eng" }}>
      {/* Header com Tabs e Controles de Voz */}
      <div className="flex items-center justify-between pb-2 mb-2 border-b border-[#222]">
        <div className="flex items-center gap-2">
          <button
            onClick={() => setTab("strategy")}
            className={`text-xs font-bold tracking-wider uppercase px-2 py-0.5 rounded transition-colors ${
              tab === "strategy"
                ? "bg-zinc-800 text-sky-400 border border-sky-500/30"
                : "text-zinc-500 hover:text-zinc-300"
            }`}
          >
            ESTRATÉGIA IA
          </button>
          <button
            onClick={() => setTab("radio")}
            className={`text-xs font-bold tracking-wider uppercase px-2 py-0.5 rounded transition-colors ${
              tab === "radio"
                ? "bg-zinc-800 text-sky-400 border border-sky-500/30"
                : "text-zinc-500 hover:text-zinc-300"
            }`}
          >
            RÁDIO ({radios.length})
          </button>
        </div>

        <div className="flex items-center gap-1.5">
          <button
            onClick={() => setRadioFx(!radioFx)}
            className={`text-[10px] px-1.5 py-0.5 rounded font-mono font-semibold transition-colors flex items-center gap-1 ${
              radioFx
                ? "bg-sky-950/60 text-sky-300 border border-sky-800/40"
                : "bg-zinc-800/60 text-zinc-400 border border-zinc-700/40"
            }`}
            title="Efeito acústico de rádio de equipe (comunicador VHF/UHF de F1)"
          >
            <span>{radioFx ? "📻 FX RÁDIO" : "🎙️ LIMPO"}</span>
          </button>
          <button
            onClick={() => setVoiceMuted(!voiceMuted)}
            className={`text-[10px] px-2 py-0.5 rounded font-mono font-semibold transition-colors flex items-center gap-1 ${
              voiceMuted
                ? "bg-rose-950/60 text-rose-300 border border-rose-800/40"
                : "bg-emerald-950/60 text-emerald-300 border border-emerald-800/40"
            }`}
            title="Ativar/Desativar voz do engenheiro IA"
          >
            <span>{voiceMuted ? "🔇 MUDO" : "🔊 VOZ IA"}</span>
          </button>
        </div>
      </div>

      {/* Conteúdo Aba Estratégia */}
      {tab === "strategy" && (
        <div className="flex-1 overflow-y-auto space-y-2 pr-1 custom-scroll">
          {strategy.length === 0 ? (
            <div className="h-full flex flex-col items-center justify-center text-center text-zinc-500 py-6">
              <div className="text-xl mb-1">⏱️</div>
              <p className="text-xs font-medium">Calculando janelas de parada...</p>
              <p className="text-[10px] text-zinc-600 mt-1">Previsões de undercut e retorno aparecerão aqui</p>
            </div>
          ) : (
            strategy.slice(0, 10).map((st) => {
              const driver = driverMap.get(st.n);
              const teamColor = driver?.color || "#e10600";
              return (
                <div
                  key={`strat-${st.n}`}
                  className="bg-[#18181b] border border-zinc-800/80 rounded p-2 text-xs flex flex-col gap-1 shadow-sm"
                >
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-1.5">
                      <span className="w-1.5 h-3 rounded-full" style={{ backgroundColor: teamColor }} />
                      <span className="font-bold text-zinc-200">
                        P{st.current_pos} {st.code} #{st.n}
                      </span>
                    </div>
                    <div className="flex items-center gap-1">
                      {st.undercut_viable && (
                        <span className="text-[9px] px-1 rounded bg-amber-950/70 text-amber-300 border border-amber-800/50 uppercase font-mono font-bold animate-pulse">
                          UNDERCUT {st.undercut_target}
                        </span>
                      )}
                      <button
                        onClick={() => speak(st.insight)}
                        className="text-[10px] px-1.5 py-0.5 rounded bg-zinc-800 hover:bg-zinc-700 text-zinc-300 transition-colors"
                        title="Ouvir aviso do engenheiro"
                      >
                        🔊
                      </button>
                    </div>
                  </div>

                  <p className="text-zinc-300 text-[11px] leading-tight">
                    {st.insight}
                  </p>

                  <div className="flex items-center justify-between text-[10px] text-zinc-500 pt-1 border-t border-zinc-800/50 mt-0.5">
                    <span>Delta de Pit: {st.pit_loss_s.toFixed(1)}s</span>
                    <span>
                      {st.rejoin_behind_code ? `Atrás de ${st.rejoin_behind_code}` : "Livre"}
                    </span>
                  </div>
                </div>
              );
            })
          )}
        </div>
      )}

      {/* Conteúdo Aba Rádio */}
      {tab === "radio" && (
        <div className="flex-1 overflow-y-auto space-y-2 pr-1 custom-scroll">
          {radios.length === 0 ? (
            <div className="h-full flex flex-col items-center justify-center text-center text-zinc-500 py-6">
              <div className="text-xl mb-1">📻</div>
              <p className="text-xs font-medium">Aguardando comunicações de rádio...</p>
              <p className="text-[10px] text-zinc-600 mt-1">Transcrições automáticas aparecerão aqui</p>
            </div>
          ) : (
            radios.map((r, idx) => {
              const driver = driverMap.get(r.n);
              const teamColor = driver?.color || "#e10600";
              const tradText = r.translation || r.text;
              return (
                <div
                  key={`${r.url}-${idx}`}
                  className="bg-[#18181b] border border-zinc-800/80 rounded p-2 text-xs flex flex-col gap-1 shadow-sm"
                >
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-1.5">
                      <span className="w-1.5 h-3 rounded-full" style={{ backgroundColor: teamColor }} />
                      <span className="font-bold text-zinc-200">
                        {driver ? `${driver.code} #${r.n}` : `Car #${r.n}`}
                      </span>
                      <span className="text-[10px] text-zinc-400">{driver?.team || ""}</span>
                    </div>
                    <div className="flex items-center gap-1.5">
                      {tradText && (
                        <button
                          onClick={() => speak(tradText)}
                          className="text-[10px] px-1.5 py-0.5 rounded bg-zinc-800 hover:bg-zinc-700 text-sky-300 transition-colors flex items-center gap-1"
                          title="Ouvir dublagem em português"
                        >
                          🔊 PT-BR
                        </button>
                      )}
                      <span
                        className={`text-[9px] px-1 rounded uppercase tracking-wider ${
                          r.state === "ready"
                            ? "bg-emerald-950/70 text-emerald-400 border border-emerald-800/40"
                            : r.state === "rejected"
                            ? "bg-rose-950/50 text-rose-400 border border-rose-800/40"
                            : "bg-amber-950/50 text-amber-300 border border-amber-800/40"
                        }`}
                      >
                        {r.state === "ready" ? "IA OK" : r.state === "rejected" ? "RUÍDO" : "PROCESSANDO"}
                      </span>
                    </div>
                  </div>

                  {r.text && (
                    <p className="text-zinc-300 italic text-[11px] leading-tight">
                      &ldquo;{r.text}&rdquo;
                    </p>
                  )}

                  {r.translation && r.translation.trim().toLowerCase() !== r.text?.trim().toLowerCase() && (
                    <p className="text-sky-300 font-medium text-[11px] leading-tight bg-sky-950/20 rounded p-1 border-l-2 border-sky-500">
                      🇧🇷 {r.translation}
                    </p>
                  )}

                  {r.url && (
                    <div className="pt-1 flex items-center justify-between text-[10px] text-zinc-500">
                      <audio
                        src={r.url}
                        controls
                        preload="none"
                        className="h-5 w-full mt-1 opacity-70 hover:opacity-100 transition-opacity"
                      />
                    </div>
                  )}
                </div>
              );
            })
          )}
        </div>
      )}

      {/* Indicador de fala ativa */}
      {speakingText && (
        <div className="mt-2 py-1 px-2 bg-sky-950/70 border border-sky-500/40 rounded text-[10px] text-sky-200 flex items-center gap-2 animate-pulse">
          <span>🎙️</span>
          <span className="truncate">Engenheiro falando: {speakingText}</span>
        </div>
      )}
    </section>
  );
}
