import type { Driver, Fidelity, SessionMeta } from "../types";
import type { Status } from "../ws/useSession";

function fmtClock(t: number): string {
  const s = Math.max(0, Math.floor(t));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const sec = s % 60;
  return [h, m, sec].map((v) => String(v).padStart(2, "0")).join(":");
}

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
  t: number;
  playing: boolean;
  rate: number;
  status: Status;
}

export function TopBar({ session, fidelity, roster, t, playing, rate, status }: Props) {
  return (
    <header className="panel grid-area-[top] flex items-center gap-6 px-4" style={{ gridArea: "top" }}>
      <div className="flex items-center gap-2">
        <span
          className="inline-block h-2.5 w-2.5 rounded-full"
          style={{ background: STATUS_COLOR[status] }}
        />
        <span className="text-[11px] font-semibold tracking-wide" style={{ color: STATUS_COLOR[status] }}>
          {status.toUpperCase()}
        </span>
      </div>

      <div className="min-w-0">
        <div className="truncate text-lg font-bold leading-tight">
          {session ? `${session.circuit} · ${session.year}` : "carregando sessão…"}
        </div>
        <div className="text-[11px]" style={{ color: "var(--color-muted)" }}>
          {session ? session.session_name : "—"} · {roster.length} pilotos
        </div>
      </div>

      <div className="flex items-center gap-5">
        <Metric label="TEMPO" value={fmtClock(t)} mono />
        <Metric label="VELOCIDADE" value={`${rate}×`} mono />
        <Metric label="ESTADO" value={playing ? "PLAY" : "PAUSE"} />
      </div>

      {fidelity && (
        <div className="ml-auto rounded-md border px-3 py-1" style={{ borderColor: "var(--color-line)" }}>
          <div className="text-[10px] font-semibold" style={{ color: "var(--color-cyan)" }}>
            TIER {fidelity.tier} · SETORES {fidelity.sectors.toUpperCase()}
          </div>
          <div className="text-[10px]" style={{ color: "var(--color-dim)" }}>
            telemetria {fidelity.telemetry_hz} Hz · rádio {fidelity.radio ? "sim" : "não"}
          </div>
        </div>
      )}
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
