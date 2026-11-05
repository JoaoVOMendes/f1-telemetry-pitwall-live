import { useEffect } from "react";
import { TopBar } from "./components/TopBar";
import { Transport } from "./components/Transport";
import { TimingTower } from "./components/TimingTower";
import { TrackMap } from "./components/TrackMap";
import { TelemetryCompare } from "./components/TelemetryCompare";
import { useSession } from "./ws/useSession";

const WINDOW_S = 90;

export default function App() {
  const s = useSession();

  // pede a telemetria dos dois primeiros sempre que a janela muda o suficiente
  useEffect(() => {
    if (s.status !== "conectado" || s.rows.length < 2) return;
    const drivers = [s.rows[0].n, s.rows[1].n];

    const ask = () => {
      const to = s.t;
      s.send({ kind: "sub_telemetry", drivers, frm: Math.max(0, to - WINDOW_S), to });
    };

    ask();
    const id = window.setInterval(ask, 3000);
    return () => window.clearInterval(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [s.status, s.rows[0]?.n, s.rows[1]?.n, Math.floor(s.t / WINDOW_S)]);

  return (
    <div className="grid-app">
      <TopBar
        session={s.session}
        fidelity={s.fidelity}
        roster={s.roster}
        t={s.t}
        playing={s.playing}
        rate={s.rate}
        status={s.status}
      />
      <Transport
        t={s.t}
        playing={s.playing}
        rate={s.rate}
        span={s.span}
        onPlay={s.play}
        onPause={s.pause}
        onSeek={s.seek}
        onRate={s.setRate}
      />
      <TimingTower rows={s.rows} roster={s.roster} />
      <TrackMap track={s.track} cars={s.cars} roster={s.roster} />
      <section
        className="panel flex items-center justify-center px-4 text-center"
        style={{ gridArea: "eng" }}
      >
        <div>
          <h2 className="mb-1 text-xs font-semibold" style={{ color: "var(--color-muted)" }}>
            ENGENHEIRO IA
          </h2>
          <p className="text-[11px]" style={{ color: "var(--color-dim)" }}>
            pipeline de rádio chega na Fase 5
          </p>
        </div>
      </section>
      <TelemetryCompare telemetry={s.telemetry} roster={s.roster} status={s.status} />
    </div>
  );
}
