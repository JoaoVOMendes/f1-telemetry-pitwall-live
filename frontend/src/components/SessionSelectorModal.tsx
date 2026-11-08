import { useEffect, useState } from "react";

export interface SessionItem {
  id: string;
  name: string;
  circuit: string;
  year: number;
  tier: "A" | "B";
  path: string;
  laps_total?: number;
  is_full_race?: boolean;
}

export interface CalendarItem {
  round: number;
  name: string;
  circuit: string;
  country: string;
  date: string;
  year: number;
  status?: "finished" | "current" | "upcoming";
  tier: "A" | "B";
  is_local: boolean;
  fixture_id?: string | null;
  is_full_race?: boolean;
  laps_total?: number;
  has_track?: boolean;
}

interface Props {
  isOpen: boolean;
  onClose: () => void;
  currentCircuit?: string;
}

export function SessionSelectorModal({ isOpen, onClose, currentCircuit }: Props) {
  const [sessions, setSessions] = useState<SessionItem[]>([]);
  const [calendar, setCalendar] = useState<CalendarItem[]>([]);
  const [selectedYear, setSelectedYear] = useState<number>(2026);
  const [tab, setTab] = useState<"calendar" | "local" | "signalr">("calendar");
  const [loading, setLoading] = useState(false);
  const [switchingId, setSwitchingId] = useState<string | null>(null);
  const [connectingSignalR, setConnectingSignalR] = useState(false);
  const [isSignalRActive, setIsSignalRActive] = useState(false);

  const fetchCatalog = (year = selectedYear) => {
    setLoading(true);
    fetch(`/sessions?year=${year}`)
      .then((r) => r.json())
      .then((data) => {
        if (data.local) setSessions(data.local);
        if (data.calendar) setCalendar(data.calendar);
        if (data.is_signalr !== undefined) setIsSignalRActive(data.is_signalr);
      })
      .catch((err) => console.error("Erro ao carregar catálogo de GPs:", err))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    if (!isOpen) return;
    fetchCatalog(selectedYear);
  }, [isOpen, selectedYear]);

  const handleSwitchSession = (fixtureId: string) => {
    setSwitchingId(fixtureId);
    fetch(`/sessions/switch?fixture_id=${encodeURIComponent(fixtureId)}`, { method: "POST" })
      .then((r) => r.json())
      .then((res) => {
        if (res.ok) {
          fetchCatalog(selectedYear);
          onClose();
        } else {
          alert(`Falha ao carregar GP: ${res.error || "Erro desconhecido"}`);
        }
      })
      .catch((err) => alert(`Erro de rede: ${err}`))
      .finally(() => setSwitchingId(null));
  };

  const handleLoadGP = (circuit: string, year: number, roundNum: number) => {
    setSwitchingId(circuit);
    fetch(`/sessions/load_gp?circuit=${encodeURIComponent(circuit)}&year=${year}&round_num=${roundNum}`, {
      method: "POST",
    })
      .then((r) => r.json())
      .then((res) => {
        if (res.ok) {
          fetchCatalog(selectedYear);
          onClose();
        } else {
          alert(`Falha ao carregar GP: ${res.error || "Erro desconhecido"}`);
        }
      })
      .catch((err) => alert(`Erro de rede: ${err}`))
      .finally(() => setSwitchingId(null));
  };

  const handleConnectSignalR = (circuitName = "Mexico City") => {
    setConnectingSignalR(true);
    fetch(`/sessions/switch_signalr?circuit=${encodeURIComponent(circuitName)}`, { method: "POST" })
      .then((r) => r.json())
      .then((res) => {
        if (res.ok) {
          fetchCatalog(selectedYear);
          onClose();
        } else {
          alert(`Falha ao conectar no SignalR oficial: ${res.error || "Erro desconhecido"}`);
        }
      })
      .catch((err) => alert(`Erro de rede: ${err}`))
      .finally(() => setConnectingSignalR(false));
  };

  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 backdrop-blur-sm p-4 animate-in fade-in">
      <div className="bg-[#12141a] border border-zinc-800 rounded-xl max-w-2xl w-full p-5 shadow-2xl flex flex-col max-h-[85vh]">
        {/* Cabeçalho do Modal */}
        <div className="flex items-center justify-between pb-3 border-b border-zinc-800">
          <div>
            <h2 className="text-sm font-black tracking-wider text-white uppercase flex items-center gap-2">
              🏁 CALENDÁRIO DE GRANDES PRÊMIOS & ACERVO
            </h2>
            <div className="flex items-center gap-2 mt-2">
              <button
                onClick={() => setTab("calendar")}
                className={`text-xs font-bold px-3 py-1 rounded transition-colors ${
                  tab === "calendar"
                    ? "bg-cyan-500/20 text-cyan-300 border border-cyan-500/40"
                    : "text-zinc-400 hover:text-white"
                }`}
              >
                📅 CALENDÁRIO DA TEMPORADA
              </button>
              <button
                onClick={() => setTab("local")}
                className={`text-xs font-bold px-3 py-1 rounded transition-colors ${
                  tab === "local"
                    ? "bg-emerald-500/20 text-emerald-300 border border-emerald-500/40"
                    : "text-zinc-400 hover:text-white"
                }`}
              >
                💾 SESSÕES COMPLETAS LOCAIS ({sessions.length})
              </button>
              <button
                onClick={() => setTab("signalr")}
                className={`text-xs font-bold px-3 py-1 rounded transition-colors flex items-center gap-1.5 ${
                  tab === "signalr"
                    ? "bg-amber-500/20 text-amber-300 border border-amber-500/40"
                    : "text-zinc-400 hover:text-amber-300"
                }`}
              >
                <span className="w-2 h-2 rounded-full bg-amber-400 animate-pulse" />
                ⚡ SIGNALR AO VIVO
              </button>
            </div>
          </div>
          <button
            onClick={onClose}
            className="text-zinc-400 hover:text-white text-lg p-1.5 rounded transition-colors"
          >
            ✕
          </button>
        </div>

        {/* Seletor de Temporada (2026, 2025, 2024) */}
        {tab === "calendar" && (
          <div className="flex items-center justify-between pt-3 pb-2 border-b border-zinc-800/60">
            <span className="text-[11px] font-bold text-zinc-400 uppercase tracking-wider">
              Escolha a Temporada:
            </span>
            <div className="flex items-center bg-[#0d1017] rounded-lg p-0.5 border border-zinc-800 text-xs font-bold">
              {[2026, 2025, 2024].map((yr) => (
                <button
                  key={`yr-${yr}`}
                  onClick={() => setSelectedYear(yr)}
                  className={`px-3 py-1 rounded transition-all cursor-pointer ${
                    selectedYear === yr
                      ? "bg-cyan-500 text-black font-black shadow"
                      : "text-zinc-400 hover:text-white"
                  }`}
                >
                  {yr} {yr === 2026 ? "★ ATUAL" : ""}
                </button>
              ))}
            </div>
          </div>
        )}

        {/* Lista de GPs */}
        <div className="flex-1 overflow-y-auto py-3 space-y-2.5 custom-scroll pr-1">
          {loading ? (
            <div className="text-center py-12 text-zinc-500 text-xs font-mono">
              Carregando dados da temporada {selectedYear}…
            </div>
          ) : tab === "calendar" ? (
            calendar.length === 0 ? (
              <div className="text-center py-12 text-zinc-500 text-xs">
                Nenhum Grande Prêmio encontrado para {selectedYear}.
              </div>
            ) : (
              calendar.map((gp) => {
                const isCurrent =
                  currentCircuit &&
                  gp.circuit.toLowerCase().includes(currentCircuit.toLowerCase());

                const isSwitching = Boolean(
                  switchingId && (switchingId === gp.circuit || (gp.fixture_id && switchingId === gp.fixture_id))
                );

                const status = gp.status || (gp.year < 2026 ? "finished" : "upcoming");

                return (
                  <div
                    key={`gp-cal-${gp.round}-${gp.circuit}`}
                    className={`p-3 rounded-lg border text-xs flex items-center justify-between transition-all ${
                      isCurrent
                        ? "bg-cyan-950/20 border-cyan-500/50 shadow"
                        : status === "current"
                        ? "bg-emerald-950/20 border-emerald-500/40 shadow-sm"
                        : "bg-[#161922] border-zinc-800/80 hover:border-zinc-700"
                    }`}
                  >
                    <div className="flex flex-col gap-1">
                      <div className="flex items-center gap-2">
                        <span className="font-mono text-[10px] px-1.5 py-0.5 rounded bg-zinc-800 text-zinc-300 font-bold">
                          R{String(gp.round).padStart(2, "0")}
                        </span>
                        <span className="font-bold text-white text-[13px]">{gp.name}</span>
                        {status === "current" && (
                          <span className="text-[9px] px-2 py-0.5 rounded bg-emerald-500/20 text-emerald-300 border border-emerald-500/40 font-bold font-mono animate-pulse">
                            🟢 ETAPA DO MOMENTO
                          </span>
                        )}
                        {status === "finished" && (
                          <span className="text-[9px] px-1.5 py-0.2 rounded bg-zinc-800/90 text-zinc-400 border border-zinc-700/60 font-mono font-semibold">
                            🏁 Realizado
                          </span>
                        )}
                        {status === "upcoming" && (
                          <span className="text-[9px] px-1.5 py-0.2 rounded bg-blue-950/60 text-blue-300 border border-blue-800/40 font-mono">
                            🗓️ Agendado
                          </span>
                        )}
                        {gp.is_full_race && (
                          <span className="text-[9px] px-1.5 py-0.2 rounded bg-emerald-950/70 text-emerald-300 border border-emerald-800/50 font-bold font-mono">
                            ✓ CORRIDA COMPLETA
                          </span>
                        )}
                        {gp.has_track && (
                          <span className="text-[9px] px-1.5 py-0.2 rounded bg-cyan-950/60 text-cyan-300 border border-cyan-800/40 font-mono">
                            MAPA 2D
                          </span>
                        )}
                      </div>
                      <div className="text-[11px] text-zinc-400">
                        Circuito: <span className="text-zinc-200 font-semibold">{gp.circuit}</span> ({gp.country}) · {gp.date}
                      </div>
                    </div>

                    <div className="flex items-center gap-1.5">
                      {isCurrent ? (
                        <span className="text-[10px] px-2.5 py-1 rounded bg-cyan-500/20 text-cyan-300 font-bold border border-cyan-500/40">
                          🟢 EM EXECUÇÃO
                        </span>
                      ) : status === "current" ? (
                        <>
                          <button
                            onClick={() => handleConnectSignalR(gp.circuit)}
                            disabled={connectingSignalR}
                            title="Conectar ao streaming ao vivo oficial (SignalR)"
                            className="px-3 py-1 bg-amber-500 hover:bg-amber-400 disabled:bg-zinc-700 text-black font-black rounded text-xs transition-all flex items-center gap-1 shadow cursor-pointer"
                          >
                            {connectingSignalR ? "⏳ Conectando..." : "⚡ Conectar Ao Vivo (SignalR)"}
                          </button>

                          <button
                            onClick={() => handleLoadGP(gp.circuit, gp.year, gp.round)}
                            disabled={isSwitching}
                            className="px-2.5 py-1 bg-zinc-800 hover:bg-zinc-700 disabled:bg-zinc-800 text-zinc-300 rounded text-xs font-bold transition-all flex items-center gap-1 border border-zinc-700 cursor-pointer"
                          >
                            {isSwitching ? "⏳ Carregando..." : "▶ Replay / Simulação"}
                          </button>
                        </>
                      ) : status === "finished" ? (
                        <button
                          onClick={() => handleLoadGP(gp.circuit, gp.year, gp.round)}
                          disabled={isSwitching}
                          className="px-3 py-1 bg-emerald-600 hover:bg-emerald-500 disabled:bg-zinc-700 text-white rounded text-xs font-bold transition-all flex items-center gap-1 shadow cursor-pointer"
                        >
                          {isSwitching
                            ? "⏳ Carregando..."
                            : gp.is_local
                            ? "▶ Replay Completo"
                            : "📥 Carregar GP"}
                        </button>
                      ) : (
                        <button
                          onClick={() => handleLoadGP(gp.circuit, gp.year, gp.round)}
                          disabled={isSwitching}
                          title="Simular Grande Prêmio virtual no traçado oficial"
                          className="px-2.5 py-1 bg-zinc-800 hover:bg-zinc-700 disabled:bg-zinc-800 text-zinc-300 rounded text-xs font-bold transition-all flex items-center gap-1 border border-zinc-700 cursor-pointer"
                        >
                          {isSwitching ? "⏳ Carregando..." : "🧪 Simulação Virtual"}
                        </button>
                      )}
                    </div>
                  </div>
                );
              })
            )
          ) : tab === "local" ? (
            sessions.length === 0 ? (
              <div className="text-center py-12 text-zinc-500 text-xs">
                Nenhuma corrida local gravada encontrada.
              </div>
            ) : (
              sessions.map((s) => {
                const isCurrent =
                  currentCircuit &&
                  s.circuit.toLowerCase().includes(currentCircuit.toLowerCase());
                return (
                  <div
                    key={s.id}
                    className={`p-3 rounded-lg border text-xs flex items-center justify-between transition-all ${
                      isCurrent
                        ? "bg-cyan-950/20 border-cyan-500/50 shadow"
                        : "bg-[#161922] border-zinc-800/80 hover:border-zinc-700"
                    }`}
                  >
                    <div className="flex flex-col gap-1">
                      <div className="flex items-center gap-2">
                        <span className="font-bold text-white text-[13px]">{s.name}</span>
                        {s.is_full_race ? (
                          <span className="text-[9px] px-1.5 py-0.2 rounded bg-emerald-950/70 text-emerald-300 border border-emerald-800/50 font-mono font-bold">
                            CORRIDA COMPLETA
                          </span>
                        ) : (
                          <span className="text-[9px] px-1.5 py-0.2 rounded bg-zinc-800 text-zinc-400 font-mono font-semibold">
                            TIER {s.tier}
                          </span>
                        )}
                      </div>
                      <div className="text-[11px] text-zinc-400">
                        Pista: <span className="text-zinc-200">{s.circuit}</span> · Temporada {s.year} {s.laps_total ? `· ${s.laps_total} voltas` : ""}
                      </div>
                    </div>

                    <div>
                      {isCurrent ? (
                        <span className="text-[10px] px-2.5 py-1 rounded bg-cyan-500/20 text-cyan-300 font-bold border border-cyan-500/40">
                          🟢 EM EXECUÇÃO
                        </span>
                      ) : (
                        <button
                          onClick={() => handleSwitchSession(s.id)}
                          disabled={switchingId === s.id}
                          className="px-3 py-1 bg-emerald-600 hover:bg-emerald-500 disabled:bg-zinc-700 text-white rounded text-xs font-bold transition-all flex items-center gap-1 shadow"
                        >
                          {switchingId === s.id ? "⏳ Carregando..." : "▶ Carregar GP"}
                        </button>
                      )}
                    </div>
                  </div>
                );
              })
            )
          ) : (
            /* Aba SignalR Oficial */
            <div className="space-y-3">
              <div className="p-3 rounded-lg bg-amber-950/30 border border-amber-800/40 text-xs text-amber-200">
                <div className="font-bold flex items-center gap-1.5 text-sm text-amber-100">
                  <span className="w-2 h-2 rounded-full bg-amber-400 animate-ping" />
                  FEED OFICIAL SIGNALR CORE (LIVETIMING.FORMULA1.COM)
                </div>
                <p className="text-[11px] text-zinc-300 mt-1">
                  Transmissão oficial ao vivo de telemetria da F1. Descompacta pacotes <code>Position.z</code> e <code>CarData.z</code> em milissegundos com calibração espacial de pista.
                </p>
                {isSignalRActive && (
                  <div className="mt-2 text-amber-400 font-bold text-[11px] flex items-center gap-1">
                    ✓ Conexão SignalR ativa no momento ({currentCircuit})
                  </div>
                )}
              </div>

              <div className="text-[11px] font-bold text-zinc-400 uppercase tracking-wider px-1">
                Selecione o Grande Prêmio para Conectar ao Vivo:
              </div>

              {[
                { name: "Grande Prêmio de São Paulo", circuit: "Interlagos", country: "Brasil" },
                { name: "Grande Prêmio da Cidade do México", circuit: "Mexico City", country: "México" },
                { name: "Grande Prêmio da Itália (Monza)", circuit: "Monza", country: "Itália" },
                { name: "Grande Prêmio da Bélgica (Spa)", circuit: "Spa", country: "Bélgica" },
                { name: "Grande Prêmio da Grã-Bretanha", circuit: "Silverstone", country: "Reino Unido" },
                { name: "Grande Prêmio de Mônaco", circuit: "Monaco", country: "Mônaco" },
                { name: "Grande Prêmio do Bahrein", circuit: "Sakhir", country: "Bahrein" },
              ].map((sig) => (
                <div
                  key={sig.circuit}
                  className="p-3 rounded-lg border border-zinc-800 bg-[#161922] hover:border-zinc-700 text-xs flex items-center justify-between"
                >
                  <div className="flex flex-col gap-0.5">
                    <span className="font-bold text-white text-[13px]">{sig.name}</span>
                    <span className="text-[11px] text-zinc-400">
                      Circuito: {sig.circuit} · {sig.country}
                    </span>
                  </div>

                  <button
                    onClick={() => handleConnectSignalR(sig.circuit)}
                    disabled={connectingSignalR}
                    className="px-3 py-1 bg-amber-600 hover:bg-amber-500 disabled:bg-zinc-700 text-white rounded text-xs font-bold transition-all flex items-center gap-1.5 shadow"
                  >
                    {connectingSignalR ? "⏳ Conectando..." : "⚡ Conectar SignalR"}
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Rodapé */}
        <div className="pt-3 border-t border-zinc-800 flex items-center justify-between text-[11px] text-zinc-400">
          <span>Acervo com sessões completas em <code>data/fixtures/</code></span>
          <button
            onClick={onClose}
            className="px-3 py-1 bg-zinc-800 hover:bg-zinc-700 text-white rounded text-xs transition-colors font-semibold"
          >
            Fechar
          </button>
        </div>
      </div>
    </div>
  );
}
