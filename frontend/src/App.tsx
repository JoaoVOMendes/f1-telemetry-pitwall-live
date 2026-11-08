import { useEffect, useState, useMemo } from "react";
import { TopBar } from "./components/TopBar";
import { Transport } from "./components/Transport";
import { TimingTower } from "./components/TimingTower";
import { TrackMap } from "./components/TrackMap";
import { TelemetryCompare } from "./components/TelemetryCompare";
import { RadioFeed } from "./components/RadioFeed";
import { SessionSelectorModal } from "./components/SessionSelectorModal";
import { RaceControlTicker } from "./components/RaceControlTicker";
import { useSession } from "./ws/useSession";

const WINDOW_S = 90;

export default function App() {
  const s = useSession();
  const [modalOpen, setModalOpen] = useState(false);
  const [selectedLap, setSelectedLap] = useState<number | null>(null);

  // Pilotos selecionados para a telemetria comparativa (Head-to-Head)
  const [selectedDrivers, setSelectedDrivers] = useState<[number | null, number | null]>([null, null]);

  // Se não houver seleção manual (ou pilotos saíram), usa os 2 líderes por padrão
  const effectiveDrivers = useMemo<[number, number] | null>(() => {
    if (s.rows.length < 2) return null;
    let [d1, d2] = selectedDrivers;

    const availableNumbers = new Set(s.roster.map((r) => r.number));
    if (d1 === null || !availableNumbers.has(d1)) {
      d1 = s.rows[0]?.n ?? null;
    }
    if (d2 === null || !availableNumbers.has(d2) || d2 === d1) {
      d2 = s.rows.find((r) => r.n !== d1)?.n ?? s.rows[1]?.n ?? null;
    }

    if (d1 === null || d2 === null) return null;
    return [d1, d2];
  }, [selectedDrivers, s.rows, s.roster]);

  const handleSelectDriverA = (num: number) => {
    setSelectedDrivers(([_, curB]) => [num, curB === num ? (s.roster.find((r) => r.number !== num)?.number ?? null) : curB]);
  };

  const handleSelectDriverB = (num: number) => {
    setSelectedDrivers(([curA, _]) => [curA === num ? (s.roster.find((r) => r.number !== num)?.number ?? null) : curA, num]);
  };

  const handleSwapDrivers = () => {
    setSelectedDrivers(([curA, curB]) => [curB ?? effectiveDrivers?.[1] ?? null, curA ?? effectiveDrivers?.[0] ?? null]);
  };

  // Clique na Timing Tower alterna/define o piloto selecionado
  const handleTowerDriverClick = (driverNum: number) => {
    setSelectedDrivers(([curA, curB]) => {
      const activeA = curA ?? effectiveDrivers?.[0];
      const activeB = curB ?? effectiveDrivers?.[1];

      if (driverNum === activeA) return [curA, curB];
      if (driverNum === activeB) return [driverNum, activeA ?? null];
      // Substitui o piloto B por padrão para manter piloto A como referência
      return [activeA ?? null, driverNum];
    });
  };

  // Pede a telemetria dos pilotos selecionados sempre que o tempo, volta ou pilotos mudarem
  useEffect(() => {
    if (s.status !== "conectado" || !effectiveDrivers) return;
    const [d1, d2] = effectiveDrivers;

    const ask = () => {
      const to = s.t;
      s.send({
        kind: "sub_telemetry",
        drivers: [d1, d2],
        frm: Math.max(0, to - WINDOW_S),
        to,
        lap: selectedLap ?? undefined,
      });
    };

    ask();
    const id = window.setInterval(ask, 2500);
    return () => window.clearInterval(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [s.status, effectiveDrivers?.[0], effectiveDrivers?.[1], selectedLap, Math.floor(s.t / WINDOW_S)]);

  return (
    <div className="grid-app">
      <TopBar
        session={s.session}
        fidelity={s.fidelity}
        roster={s.roster}
        weather={s.weather}
        t={s.t}
        playing={s.playing}
        rate={s.rate}
        status={s.status}
        onOpenSelector={() => setModalOpen(true)}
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
      <RaceControlTicker events={s.raceControl} />
      <TimingTower
        rows={s.rows}
        roster={s.roster}
        selectedDrivers={[effectiveDrivers?.[0] ?? null, effectiveDrivers?.[1] ?? null]}
        onSelectDriver={handleTowerDriverClick}
      />
      <TrackMap
        track={s.track}
        cars={s.cars}
        carsT={s.carsT}
        roster={s.roster}
        t={s.t}
        playing={s.playing}
        rate={s.rate}
        raceControl={s.raceControl}
      />
      <RadioFeed
        radios={s.radios}
        strategy={s.strategy}
        roster={s.roster}
        rows={s.rows}
        selectedDriverNumber={effectiveDrivers?.[0] ?? null}
        onSelectDriver={(n) => handleSelectDriverA(n)}
        trackCondition={s.raceControl[0]?.flag ?? "green"}
        playing={s.playing}
      />
      <TelemetryCompare
        telemetry={s.telemetry}
        roster={s.roster}
        status={s.status}
        driverA={effectiveDrivers?.[0] ?? null}
        driverB={effectiveDrivers?.[1] ?? null}
        onSelectDriverA={handleSelectDriverA}
        onSelectDriverB={handleSelectDriverB}
        onSwapDrivers={handleSwapDrivers}
        track={s.track}
        selectedLap={selectedLap}
        onSelectLap={setSelectedLap}
        currentSessionLap={s.rows[0]?.lap ?? 14}
      />

      <SessionSelectorModal
        isOpen={modalOpen}
        onClose={() => setModalOpen(false)}
        currentCircuit={s.session?.circuit}
      />
    </div>
  );
}
