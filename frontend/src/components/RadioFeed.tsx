import { useMemo, useRef, useState } from "react";
import type { Driver, RadioItem, StrategyItem, TowerRow } from "../types";
import { PitWindowWidget } from "./PitWindowWidget";

interface Props {
  radios: RadioItem[];
  strategy: StrategyItem[];
  roster: Driver[];
  rows?: TowerRow[];
  selectedDriverNumber?: number | null;
  onSelectDriver?: (n: number) => void;
  trackCondition?: string;
}

export function RadioFeed({
  radios,
  strategy,
  roster,
  rows = [],
  selectedDriverNumber = null,
  onSelectDriver = () => {},
  trackCondition = "green",
}: Props) {
  const [tab, setTab] = useState<"pitwindow" | "strategy" | "radio">("radio");
  const [voiceMuted, setVoiceMuted] = useState(false);
  const [radioFx, setRadioFx] = useState(true);
  const [autoPlayMode, setAutoPlayMode] = useState<"off" | "original" | "ptbr">("off");
  const [filterDriver, setFilterDriver] = useState<number | "all">("all");
  const [, setSpeakingText] = useState<string | null>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const lastPlayedUrlRef = useRef<string | null>(null);

  const driverMap = useMemo(() => {
    const map = new Map<number, Driver>();
    for (const d of roster) {
      map.set(d.number, d);
    }
    return map;
  }, [roster]);

  // Função para tocar o rádio dublado em PT-BR (TTS)
  const speakPtBr = (text: string) => {
    if (voiceMuted || !text) return;
    setSpeakingText(text);
    if (!audioRef.current) {
      audioRef.current = new Audio();
      audioRef.current.onended = () => setSpeakingText(null);
      audioRef.current.onerror = () => setSpeakingText(null);
    }
    audioRef.current.src = `/tts?text=${encodeURIComponent(text)}&fx=${radioFx}`;
    audioRef.current.play().catch((err) => {
      console.warn("Reprodução de TTS bloqueada:", err);
      setSpeakingText(null);
    });
  };

  // Função para tocar o áudio ORIGINAL direto da F1 / OpenF1
  const playOriginalRadio = (url: string) => {
    if (!url) return;
    if (!audioRef.current) {
      audioRef.current = new Audio();
      audioRef.current.onended = () => setSpeakingText(null);
      audioRef.current.onerror = () => setSpeakingText(null);
    }
    audioRef.current.src = url;
    audioRef.current.play().catch((err) => {
      console.warn("Reprodução do áudio original bloqueada:", err);
      setSpeakingText(null);
    });
  };

  // Auto-play de novos rádios transmitidos durante a corrida
  useState(() => {
    if (autoPlayMode === "off" || radios.length === 0) return;
    const latest = radios[0];
    if (latest && latest.url && latest.url !== lastPlayedUrlRef.current) {
      lastPlayedUrlRef.current = latest.url;
      if (autoPlayMode === "original") {
        playOriginalRadio(latest.url);
      } else if (autoPlayMode === "ptbr" && latest.translation) {
        speakPtBr(latest.translation);
      }
    }
  });

  const filteredRadios = useMemo(() => {
    if (filterDriver === "all") return radios;
    return radios.filter((r) => r.n === filterDriver);
  }, [radios, filterDriver]);

  return (
    <section className="panel flex flex-col p-2.5 overflow-hidden" style={{ gridArea: "eng" }}>
      {/* Header com Tabs e Controles de Voz */}
      <div className="flex items-center justify-between pb-1.5 mb-1.5 border-b border-[#222]">
        <div className="flex items-center gap-1">
          <button
            onClick={() => setTab("radio")}
            className={`text-[10px] font-bold tracking-wider uppercase px-2 py-0.5 rounded transition-colors ${
              tab === "radio"
                ? "bg-zinc-800 text-sky-400 border border-sky-500/30"
                : "text-zinc-500 hover:text-zinc-300"
            }`}
          >
            RÁDIO ({radios.length})
          </button>
          <button
            onClick={() => setTab("pitwindow")}
            className={`text-[10px] font-bold tracking-wider uppercase px-2 py-0.5 rounded transition-colors ${
              tab === "pitwindow"
                ? "bg-zinc-800 text-amber-400 border border-amber-500/30"
                : "text-zinc-500 hover:text-zinc-300"
            }`}
          >
            BOX
          </button>
          <button
            onClick={() => setTab("strategy")}
            className={`text-[10px] font-bold tracking-wider uppercase px-2 py-0.5 rounded transition-colors ${
              tab === "strategy"
                ? "bg-zinc-800 text-purple-400 border border-purple-500/30"
                : "text-zinc-500 hover:text-zinc-300"
            }`}
          >
            ESTRATÉGIA
          </button>
        </div>

        <div className="flex items-center gap-1">
          {/* Toggle de Auto-Play no Live */}
          <button
            onClick={() =>
              setAutoPlayMode((m) => (m === "off" ? "original" : m === "original" ? "ptbr" : "off"))
            }
            className={`text-[9px] px-1.5 py-0.5 rounded font-mono font-bold transition-colors ${
              autoPlayMode === "original"
                ? "bg-sky-900 text-sky-200 border border-sky-600"
                : autoPlayMode === "ptbr"
                ? "bg-emerald-900 text-emerald-200 border border-emerald-600"
                : "bg-zinc-800 text-zinc-500 hover:text-zinc-300"
            }`}
            title="Auto-Play ao vivo: Off -> Tocar Original -> Tocar Dublado PT-BR"
          >
            {autoPlayMode === "off" ? "AUTO: OFF" : autoPlayMode === "original" ? "⚡ AUTO: ORIG" : "⚡ AUTO: PT"}
          </button>

          <button
            onClick={() => setRadioFx(!radioFx)}
            className={`text-[9px] px-1 py-0.5 rounded font-mono font-semibold transition-colors ${
              radioFx
                ? "bg-sky-950/60 text-sky-300 border border-sky-800/40"
                : "bg-zinc-800/60 text-zinc-400 border border-zinc-700/40"
            }`}
            title="Efeito acústico de rádio de equipe (comunicador VHF/UHF de F1)"
          >
            {radioFx ? "📻 FX" : "RAW"}
          </button>
          <button
            onClick={() => setVoiceMuted(!voiceMuted)}
            className={`text-[9px] px-1.5 py-0.5 rounded font-mono font-semibold transition-colors ${
              voiceMuted
                ? "bg-rose-950/60 text-rose-300 border border-rose-800/40"
                : "bg-emerald-950/60 text-emerald-300 border border-emerald-800/40"
            }`}
            title="Ativar/Desativar voz do engenheiro IA"
          >
            {voiceMuted ? "🔇" : "🔊"}
          </button>
        </div>
      </div>

      {/* Conteúdo Aba Pit Window */}
      {tab === "pitwindow" && (
        <PitWindowWidget
          strategy={strategy}
          rows={rows}
          roster={roster}
          selectedDriverNumber={selectedDriverNumber}
          onSelectDriver={onSelectDriver}
          trackCondition={trackCondition}
        />
      )}

      {/* Conteúdo Aba Estratégia */}
      {tab === "strategy" && (
        <div className="flex-1 overflow-y-auto space-y-1.5 pr-1 custom-scroll">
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
                  className="bg-[#151821] border border-zinc-800 rounded p-1.5 text-xs flex flex-col gap-1 shadow-sm"
                >
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-1.5">
                      <span className="w-1.5 h-3 rounded-full" style={{ backgroundColor: teamColor }} />
                      <span className="font-bold text-zinc-200 text-[11px]">
                        P{st.current_pos} {st.code} #{st.n}
                      </span>
                    </div>
                    <div className="flex items-center gap-1">
                      {st.undercut_viable && (
                        <span className="text-[8px] px-1 rounded bg-amber-950/70 text-amber-300 border border-amber-800 uppercase font-mono font-bold animate-pulse">
                          UNDERCUT {st.undercut_target}
                        </span>
                      )}
                      <button
                        onClick={() => speakPtBr(st.insight)}
                        className="text-[9px] px-1 py-0.5 rounded bg-zinc-800 hover:bg-zinc-700 text-zinc-300 transition-colors"
                        title="Ouvir aviso do engenheiro em PT-BR"
                      >
                        🔊 PT
                      </button>
                    </div>
                  </div>

                  <p className="text-zinc-300 text-[10px] leading-tight">
                    {st.insight}
                  </p>

                  <div className="flex items-center justify-between text-[9px] text-zinc-500 pt-0.5 border-t border-zinc-800/50">
                    <span>Pit Delta: {st.pit_loss_s.toFixed(1)}s</span>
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
        <div className="flex flex-col flex-1 min-h-0">
          {/* Seletor rápido de filtro por piloto */}
          <div className="flex items-center justify-between pb-1 mb-1 text-[10px] text-zinc-400 border-b border-zinc-800/40">
            <span>Filtrar:</span>
            <select
              value={filterDriver}
              onChange={(e) => setFilterDriver(e.target.value === "all" ? "all" : Number(e.target.value))}
              className="bg-[#12151d] text-zinc-200 border border-zinc-700/60 rounded px-1.5 py-0.5 text-[10px] focus:outline-none"
            >
              <option value="all">Todos os Pilotos</option>
              {roster.map((d) => (
                <option key={`rf-${d.number}`} value={d.number}>
                  #{d.number} {d.code} - {d.name}
                </option>
              ))}
            </select>
          </div>

          <div className="flex-1 overflow-y-auto space-y-1.5 pr-1 custom-scroll">
            {filteredRadios.length === 0 ? (
              <div className="h-full flex flex-col items-center justify-center text-center text-zinc-500 py-6">
                <div className="text-lg mb-1">📻</div>
                <p className="text-xs font-medium">Aguardando comunicações de rádio...</p>
                <p className="text-[10px] text-zinc-600 mt-0.5">Transcrições automáticas aparecerão aqui</p>
              </div>
            ) : (
              filteredRadios.map((r, i) => {
                const driver = driverMap.get(r.n);
                const teamColor = driver?.color || "#e10600";
                const isReady = r.state === "ready";
                return (
                  <div
                    key={`${r.url}-${i}`}
                    className="bg-[#141720] border border-zinc-800/70 hover:border-zinc-700 rounded p-1.5 text-xs flex flex-col gap-1 shadow-sm transition-colors"
                  >
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-1.5">
                        <span className="w-1.5 h-2.5 rounded-full" style={{ backgroundColor: teamColor }} />
                        <span className="font-bold text-zinc-200 text-[11px]">
                          {driver?.code ?? `#${r.n}`}
                        </span>
                        <span className="text-[10px] text-zinc-400 truncate max-w-[110px]">
                          {driver?.name ?? `Piloto #${r.n}`}
                        </span>
                      </div>
                      
                      {/* Botões de Áudio: Original (EN) e Dublado (PT) */}
                      <div className="flex items-center gap-1 shrink-0">
                        {r.url && (
                          <button
                            onClick={() => playOriginalRadio(r.url)}
                            className="text-[9px] px-1.5 py-0.5 rounded bg-zinc-800 hover:bg-sky-900/60 text-sky-300 border border-sky-800/40 transition-colors font-mono font-bold"
                            title="Ouvir áudio original da transmissão oficial de F1 (em inglês)"
                          >
                            ▶ ORIGINAL
                          </button>
                        )}
                        {isReady && r.translation && (
                          <button
                            onClick={() => speakPtBr(r.translation!)}
                            className="text-[9px] px-1.5 py-0.5 rounded bg-zinc-800 hover:bg-emerald-900/60 text-emerald-300 border border-emerald-800/40 transition-colors font-mono font-bold"
                            title="Ouvir dublagem em Português (PT-BR) com voz do Engenheiro IA"
                          >
                            🔊 PT-BR
                          </button>
                        )}
                      </div>
                    </div>

                    {/* Texto Traduzido Principal em Destaque */}
                    {r.translation && (
                      <div className="text-[11px] font-medium text-emerald-400 bg-emerald-950/20 px-1.5 py-0.5 rounded border border-emerald-900/30 leading-snug">
                        💬 {r.translation}
                      </div>
                    )}

                    {/* Texto Original em Inglês (Compacto / Discreto) */}
                    {r.text && (
                      <div className="text-[10px] text-zinc-400 italic px-1 truncate hover:text-clip" title={r.text}>
                        "{r.text}"
                      </div>
                    )}

                    {r.state === "transcribing" && (
                      <div className="text-[9px] text-amber-400 flex items-center gap-1 px-1">
                        <span className="animate-spin text-[8px]">⏳</span> Transcrevendo...
                      </div>
                    )}
                  </div>
                );
              })
            )}
          </div>
        </div>
      )}
    </section>
  );
}
