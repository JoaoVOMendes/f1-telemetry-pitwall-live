import { TopBar } from "./components/TopBar";
import { TimingTower } from "./components/TimingTower";
import { TrackMap } from "./components/TrackMap";
import { useSession } from "./ws/useSession";

export default function App() {
  const s = useSession();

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
    </div>
  );
}
