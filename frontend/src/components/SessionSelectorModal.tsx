import { useEffect, useState } from "react";

export interface SessionItem {
  id: string;
  name: string;
  circuit: string;
  year: number;
  tier: "A" | "B";
  path: string;
}

export interface RemoteSessionItem {
  session_key: number;
  circuit: string;
  country: string;
  date: string;
  year: number;
  name: string;
  tier: "A";
}

interface Props {
  isOpen: boolean;
  onClose: () => void;
  currentCircuit?: string;
}

export function SessionSelectorModal({ isOpen, onClose, currentCircuit }: Props) {
  const [sessions, setSessions] = useState<SessionItem[]>([]);
  const [remoteSessions, setRemoteSessions] = useState<RemoteSessionItem[]>([]);
  const [tab, setTab] = useState<"local" | "remote" | "live">("local");
  const [loading, setLoading] = useState(false);
  const [downloadingKey, setDownloadingKey] = useState<number | null>(null);
  const [switchingId, setSwitchingId] = useState<string | null>(null);
  const [connectingLive, setConnectingLive] = useState(false);
  const [isLiveActive, setIsLiveActive] = useState(false);

  const fetchCatalog = () => {
    setLoading(true);
    fetch("/sessions?year=2024")
      .then((r) => r.json())
      .then((data) => {
        if (data.local) setSessions(data.local);
        if (data.remote) setRemoteSessions(data.remote);
        if (data.is_live !== undefined) setIsLiveActive(data.is_live);
      })
      .catch((err) => console.error("Erro ao carregar sessões:", err))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    if (!isOpen) return;
    fetchCatalog();
  }, [isOpen]);

  const handleSwitchSession = (fixtureId: string) => {
    setSwitchingId(fixtureId);
    fetch(`/sessions/switch?fixture_id=${encodeURIComponent(fixtureId)}`, { method: "POST" })
      .then((r) => r.json())
      .then((res) => {
        if (res.ok) {
          fetchCatalog();
          onClose();
        } else {
          alert(`Falha ao carregar GP: ${res.error || "Erro desconhecido"}`);
        }
      })
      .catch((err) => alert(`Erro de rede: ${err}`))
      .finally(() => setSwitchingId(null));
  };

  const handleConnectLive = (sessionKey: number) => {
    setConnectingLive(true);
    fetch(`/sessions/switch_live?session_key=${sessionKey}`, { method: "POST" })
      .then((r) => r.json())
      .then((res) => {
        if (res.ok) {
          fetchCatalog();
          onClose();
        } else {
          alert(`Falha ao conectar no modo ao vivo: ${res.error || "Erro desconhecido"}`);
        }
      })
      .catch((err) => alert(`Erro de rede: ${err}`))
      .finally(() => setConnectingLive(false));
  };

  const handleDownload = (key: number) => {
    setDownloadingKey(key);
    fetch(`/sessions/download?session_key=${key}`, { method: "POST" })
      .then((r) => r.json())
      .then((res) => {
        if (res.ok) {
          fetchCatalog();
          setTab("local");
        } else {
          alert(`Falha no download: ${res.error || "Erro desconhecido"}`);
        }
      })
      .catch((err) => alert(`Erro de rede: ${err}`))
      .finally(() => setDownloadingKey(null));
  };

  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-sm p-4 animate-in fade-in">
      <div className="bg-[#121214] border border-zinc-800 rounded-lg max-w-xl w-full p-5 shadow-2xl flex flex-col max-h-[82vh]">
        <div className="flex items-center justify-between pb-3 border-b border-zinc-800">
          <div>
            <h2 className="text-sm font-bold tracking-wider text-zinc-100 uppercase flex items-center gap-2">
              🏁 ACERVO & CONEXÃO AO VIVO (PITWALL)
            </h2>
            <div className="flex items-center gap-2 mt-1">
              <button
                onClick={() => setTab("local")}
                className={`text-xs font-semibold px-2 py-0.5 rounded transition-colors ${
                  tab === "local" ? "bg-zinc-800 text-sky-400 border border-sky-500/30" : "text-zinc-500 hover:text-zinc-300"
                }`}
              >
                💾 REPLAY LOCAL ({sessions.length})
              </button>
              <button
                onClick={() => setTab("live")}
                className={`text-xs font-semibold px-2 py-0.5 rounded transition-colors flex items-center gap-1 ${
                  tab === "live" ? "bg-rose-950/80 text-rose-300 border border-rose-500/40" : "text-zinc-500 hover:text-rose-400"
                }`}
              >
                <span className="w-1.5 h-1.5 rounded-full bg-rose-500 animate-pulse" />
                🔴 AO VIVO (OPENF1)
              </button>
              <button
                onClick={() => setTab("remote")}
                className={`text-xs font-semibold px-2 py-0.5 rounded transition-colors ${
                  tab === "remote" ? "bg-zinc-800 text-sky-400 border border-sky-500/30" : "text-zinc-500 hover:text-zinc-300"
                }`}
              >
                🌐 BAIXAR GP ({remoteSessions.length})
              </button>
            </div>
          </div>
          <button
            onClick={onClose}
            className="text-zinc-400 hover:text-zinc-100 text-lg px-2 py-0.5 rounded transition-colors"
          >
            ✕
          </button>
        </div>

        <div className="flex-1 overflow-y-auto py-3 space-y-2 custom-scroll pr-1">
          {loading ? (
            <div className="text-center py-8 text-zinc-500 text-xs">Consultando catálogo...</div>
          ) : tab === "live" ? (
            <div className="space-y-3">
              <div className="p-3 rounded bg-rose-950/30 border border-rose-800/40 text-xs text-rose-200">
                <div className="font-bold flex items-center gap-1.5 text-sm text-rose-100">
                  <span className="w-2 h-2 rounded-full bg-rose-500 animate-ping" />
                  CONEXÃO AO VIVO COM OPENF1 (LIVE STREAM)
                </div>
                <p className="text-[11px] text-zinc-300 mt-1">
                  Conecta o PitWall ao feed de telemetria ao vivo da OpenF1 API (Token Bucket 1 req/s, taxa segura, anti-429).
                </p>
                {isLiveActive && (
                  <div className="mt-2 text-emerald-400 font-semibold text-[11px] flex items-center gap-1">
                    ✓ Modo Ao Vivo ativo no momento ({currentCircuit})
                  </div>
                )}
              </div>

              <div className="text-[11px] font-bold text-zinc-400 uppercase tracking-wider px-1">
                Sessões disponíveis para conexão ao vivo:
              </div>

              {[
                { key: 11404, name: "Grande Prêmio da Cidade do México 2026", circuit: "Mexico City", year: 2026 },
                { key: 9636, name: "Grande Prêmio de São Paulo (Interlagos)", circuit: "Interlagos", year: 2024 },
                { key: 9472, name: "Grande Prêmio do Bahrein (Sakhir)", circuit: "Sakhir", year: 2024 },
              ].map((liveOpt) => (
                <div
                  key={liveOpt.key}
                  className="p-3 rounded border border-zinc-800 bg-[#18181b] hover:border-zinc-700 text-xs flex items-center justify-between"
                >
                  <div className="flex flex-col gap-0.5">
                    <div className="flex items-center gap-2">
                      <span className="font-bold text-zinc-100">{liveOpt.name}</span>
                      <span className="text-[9px] px-1.5 py-0.2 rounded bg-rose-950/70 text-rose-300 border border-rose-800/50 font-mono font-bold">
                        OPENF1 LIVE
                      </span>
                    </div>
                    <span className="text-[11px] text-zinc-400">
                      Circuito: {liveOpt.circuit} · Session Key #{liveOpt.key}
                    </span>
                  </div>

                  <button
                    onClick={() => handleConnectLive(liveOpt.key)}
                    disabled={connectingLive}
                    className="px-3 py-1.5 bg-rose-600 hover:bg-rose-500 disabled:bg-zinc-700 text-white rounded text-xs font-bold transition-all flex items-center gap-1.5 shadow"
                  >
                    {connectingLive ? "⏳ Conectando..." : "🔴 Conectar Ao Vivo"}
                  </button>
                </div>
              ))}
            </div>
          ) : tab === "local" ? (
            sessions.length === 0 ? (
              <div className="text-center py-8 text-zinc-500 text-xs">Nenhuma sessão local encontrada.</div>
            ) : (
              sessions.map((s) => {
                const isCurrent = currentCircuit && s.circuit.toLowerCase().includes(currentCircuit.toLowerCase());
                return (
                  <div
                    key={s.id}
                    className={`p-3 rounded border text-xs flex items-center justify-between transition-all ${
                      isCurrent
                        ? "bg-sky-950/20 border-sky-500/60 shadow-sm"
                        : "bg-[#18181b] border-zinc-800 hover:border-zinc-700"
                    }`}
                  >
                    <div className="flex flex-col gap-1">
                      <div className="flex items-center gap-2">
                        <span className="font-bold text-zinc-100 text-[13px]">{s.name}</span>
                        <span
                          className={`text-[9px] px-1.5 py-0.2 rounded font-mono font-semibold ${
                            s.tier === "A"
                              ? "bg-emerald-950/70 text-emerald-300 border border-emerald-800/50"
                              : "bg-blue-950/70 text-blue-300 border border-blue-800/50"
                          }`}
                        >
                          TIER {s.tier} {s.tier === "A" ? "(GPS + Telemetria)" : "(Cronometragem)"}
                        </span>
                      </div>
                      <div className="text-[11px] text-zinc-400">
                        Circuito: <span className="text-zinc-300">{s.circuit}</span> · Temporada {s.year}
                      </div>
                    </div>

                    <div className="flex items-center gap-2">
                      {isCurrent ? (
                        <span className="text-[10px] px-2 py-1 rounded bg-sky-500/20 text-sky-400 font-bold border border-sky-500/30">
                          EM EXECUÇÃO
                        </span>
                      ) : (
                        <button
                          onClick={() => handleSwitchSession(s.id)}
                          disabled={switchingId === s.id}
                          className="px-2.5 py-1 bg-emerald-600 hover:bg-emerald-500 disabled:bg-zinc-700 text-white rounded text-xs font-semibold transition-colors flex items-center gap-1 shadow"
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
            remoteSessions.length === 0 ? (
              <div className="text-center py-8 text-zinc-500 text-xs">Nenhuma corrida remota disponível.</div>
            ) : (
              remoteSessions.map((r) => {
                const isDownloaded = sessions.some((s) => s.id.includes(String(r.session_key)));
                const isBusy = downloadingKey === r.session_key;
                return (
                  <div
                    key={r.session_key}
                    className="p-3 rounded border border-zinc-800 bg-[#18181b] hover:border-zinc-700 text-xs flex items-center justify-between"
                  >
                    <div className="flex flex-col gap-1">
                      <div className="flex items-center gap-2">
                        <span className="font-bold text-zinc-100 text-[13px]">{r.name}</span>
                        <span className="text-[9px] px-1.5 py-0.2 rounded bg-zinc-800 text-zinc-400 font-mono">
                          {r.date}
                        </span>
                      </div>
                      <div className="text-[11px] text-zinc-400">
                        Pista: <span className="text-zinc-300">{r.circuit} ({r.country})</span>
                      </div>
                    </div>

                    <div>
                      {isDownloaded ? (
                        <span className="text-[10px] px-2 py-1 rounded bg-emerald-950/60 text-emerald-300 font-bold border border-emerald-800/40">
                          ✓ BAIXADO
                        </span>
                      ) : (
                        <button
                          onClick={() => handleDownload(r.session_key)}
                          disabled={isBusy}
                          className="px-2.5 py-1 bg-sky-600 hover:bg-sky-500 disabled:bg-zinc-700 text-white rounded text-xs font-semibold transition-colors flex items-center gap-1 shadow"
                        >
                          {isBusy ? "⏳ Baixando..." : "📥 Baixar GP"}
                        </button>
                      )}
                    </div>
                  </div>
                );
              })
            )
          )}
        </div>

        <div className="pt-3 border-t border-zinc-800 flex items-center justify-between text-[11px] text-zinc-500">
          <span>Acervo persistente em <code>data/fixtures/</code></span>
          <button
            onClick={onClose}
            className="px-3 py-1 bg-zinc-800 hover:bg-zinc-700 text-zinc-200 rounded text-xs transition-colors"
          >
            Fechar
          </button>
        </div>
      </div>
    </div>
  );
}
