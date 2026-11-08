import { useEffect, useRef, useState } from "react";
import { fmtClock } from "../lib/format";
import type { Driver, Fidelity, SessionMeta, Weather } from "../types";
import type { Status } from "../ws/useSession";
import { WeatherWidget } from "./WeatherWidget";

const STATUS_COLOR: Record<Status, string> = {
  conectando: "var(--color-warn)",
  conectado: "var(--color-personal)",
  reconectando: "var(--color-warn)",
  offline: "var(--color-danger)",
};

interface Props {
  session: SessionMeta | null;
  fidelity: Fidelity | null;
  roster: Driver[];
  weather: Weather | null;
  t: number;
  playing: boolean;
  rate: number;
  status: Status;
  onOpenSelector?: () => void;
}

export function TopBar({ session, fidelity, roster, weather, t, playing, rate, status, onOpenSelector }: Props) {
  const [displayT, setDisplayT] = useState<number>(t);
  const syncRef = useRef({ t, at: performance.now(), playing, rate });

  useEffect(() => {
    const sync = syncRef.current;
    const now = performance.now();
    const est = sync.t + (sync.playing ? ((now - sync.at) / 1000) * sync.rate : 0);
    if (sync.playing !== playing || sync.rate !== rate || Math.abs(est - t) > 0.4) {
      syncRef.current = { t, at: now, playing, rate };
      setDisplayT(t);
    }
  }, [t, playing, rate]);

  useEffect(() => {
    if (!playing) {
      setDisplayT(syncRef.current.t);
      return;
    }
    const interval = window.setInterval(() => {
      const sync = syncRef.current;
      if (!sync.playing) return;
      const now = performance.now();
      const current = sync.t + ((now - sync.at) / 1000) * sync.rate;
      setDisplayT(current);
    }, 100);
    return () => window.clearInterval(interval);
  }, [playing]);

  return (
    <header className="panel grid-area-[top] flex items-center justify-between gap-4 px-4" style={{ gridArea: "top" }}>
      <div className="flex items-center gap-5">
        <div className="flex items-center gap-2">
          <span
            className="inline-block h-2.5 w-2.5 rounded-full"
            style={{ background: STATUS_COLOR[status] }}
          />
          <span className="text-[11px] font-semibold tracking-wide" style={{ color: STATUS_COLOR[status] }}>
            {status.toUpperCase()}
          </span>
        </div>

        <div className="min-w-0 flex items-center gap-3">
          <div>
            <div className="truncate text-lg font-bold leading-tight">
              {session ? `${session.circuit} · ${session.year}` : "carregando sessão…"}
            </div>
            <div className="text-[11px]" style={{ color: "var(--color-muted)" }}>
              {session ? session.session_name : "—"} · {roster.length} pilotos
            </div>
          </div>
          {onOpenSelector && (
            <button
              onClick={onOpenSelector}
              className="text-[11px] px-2 py-1 rounded bg-zinc-800 hover:bg-zinc-700 text-zinc-300 font-semibold border border-zinc-700 transition-colors"
              title="Selecionar corrida ou replay"
            >
              🏁 Trocar GP
            </button>
          )}
        </div>

        <div className="flex items-center gap-5">
          <Metric label="TEMPO" value={fmtClock(displayT)} mono />
          <Metric label="VELOCIDADE" value={`${rate}×`} mono />
          <Metric label="ESTADO" value={playing ? "PLAY" : "PAUSE"} />
        </div>
      </div>

      {/* Direita: Widget de Clima */}
      <div className="flex items-center gap-3">
        <WeatherWidget weather={weather} />

        {fidelity && (
          <div className="rounded-md border px-3 py-1" style={{ borderColor: "var(--color-line)" }}>
            <div className="text-[10px] font-semibold" style={{ color: "var(--color-cyan)" }}>
              TIER {fidelity.tier} · SETORES {fidelity.sectors.toUpperCase()}
            </div>
            <div className="text-[10px]" style={{ color: "var(--color-dim)" }}>
              telemetria {fidelity.telemetry_hz} Hz · rádio {fidelity.radio ? "sim" : "não"}
            </div>
          </div>
        )}
      </div>
    </header>
  );
}

function Metric({ label, value, mono }: { label: string; value: string; mono?: boolean }) {
  return (
    <div>
      <div className="text-[10px] font-semibold" style={{ color: "var(--color-dim)" }}>
        {label}
      </div>
      <div className={`text-sm ${mono ? "num" : ""}`}>{value}</div>
    </div>
  );
}
