import { useI18n } from "../i18n";
import type { Driver, TowerRow } from "../types";

const SECTOR_COLOR: Record<string, string> = {
  best: "var(--color-best)",
  personal: "var(--color-personal)",
  slower: "var(--color-dim)",
  running: "var(--color-warn)",
  none: "var(--color-dim)",
};

const TYRE_COLOR: Record<string, string> = {
  S: "var(--color-danger)",
  M: "var(--color-warn)",
  H: "var(--color-ink)",
  I: "var(--color-personal)",
  W: "var(--color-cyan)",
};

function fmtGap(v: number | null, leaderLabel: string): string {
  if (v === null) return "—";
  if (v === 0) return leaderLabel;
  return `+${v.toFixed(3)}`;
}

interface Props {
  rows: TowerRow[];
  roster: Driver[];
  selectedDrivers?: [number | null, number | null];
  onSelectDriver?: (driverNumber: number) => void;
}

export function TimingTower({ rows, roster, selectedDrivers = [null, null], onSelectDriver }: Props) {
  const { m } = useI18n();
  const byNumber = new Map(roster.map((d) => [d.number, d]));
  const [driverA, driverB] = selectedDrivers;

  return (
    <section className="panel flex min-h-0 flex-col" style={{ gridArea: "tower" }}>
      <div className="flex items-baseline justify-between px-3 py-1">
        <h2 className="text-xs font-semibold" style={{ color: "var(--color-muted)" }}>
          TIMING TOWER
        </h2>
        <span className="text-[10px]" style={{ color: "var(--color-dim)" }}>
          {rows.length} {m.cars}
        </span>
      </div>

      <div className="grid grid-cols-[24px_44px_1fr_52px_28px_24px] gap-x-1 px-3 pb-1 text-[10px] font-semibold"
           style={{ color: "var(--color-dim)" }}>
        <span>P</span>
        <span>{m.colDriver}</span>
        <span>GAP</span>
        <span className="text-right">{m.colTyre}</span>
        <span className="text-right">{m.colSectors}</span>
        <span className="text-right">{m.colLast}</span>
      </div>

      <div className="min-h-0 flex-1 overflow-auto">
        {rows.map((r) => {
          const driver = byNumber.get(r.n);
          const out = r.status === "OUT";
          const isA = r.n === driverA;
          const isB = r.n === driverB;
          const isSelected = isA || isB;

          return (
            <div
              key={r.n}
              onClick={() => onSelectDriver?.(r.n)}
              title={onSelectDriver ? `${m.compareDriverPrefix} (#${r.n} ${r.code})` : undefined}
              className={`grid grid-cols-[24px_44px_1fr_52px_28px_24px] items-center gap-x-1 px-3 py-0.5 text-[12px] leading-tight transition-colors ${
                onSelectDriver ? "cursor-pointer hover:bg-[#1a2130]" : ""
              } ${isSelected ? (isA ? "bg-[#3671c6]/15 font-semibold" : "bg-[#ff8000]/15 font-semibold") : ""}`}
              style={{ opacity: out ? 0.45 : 1 }}
            >
              <span className="num text-[11px] flex items-center gap-0.5" style={{ color: isSelected ? "var(--color-ink)" : "var(--color-muted)" }}>
                {r.pos ?? (out ? "OUT" : "–")}
                {isA && <span className="text-[9px] px-1 rounded bg-[#3671c6] text-white font-bold leading-none">A</span>}
                {isB && <span className="text-[9px] px-1 rounded bg-[#ff8000] text-black font-bold leading-none">B</span>}
              </span>
              <span className="flex items-center gap-1 font-semibold">
                <span
                  className="inline-block h-3 w-[3px] rounded-sm"
                  style={{ background: driver?.color ?? "var(--color-dim)" }}
                />
                {r.code}
              </span>
              <span className="num truncate text-[11px]" style={{ color: "var(--color-muted)" }}>
                {fmtGap(r.gap_leader, m.leader)}
              </span>
              <span className="flex items-center justify-end gap-1">
                <span className="num text-[10px]" style={{ color: "var(--color-dim)" }}>
                  {r.tyre_age || ""}
                </span>
                <span
                  className="num inline-flex h-3.5 w-3.5 items-center justify-center rounded-full border text-[8px] font-bold"
                  style={{
                    borderColor: TYRE_COLOR[r.compound ?? ""] ?? "var(--color-dim)",
                    color: TYRE_COLOR[r.compound ?? ""] ?? "var(--color-dim)",
                  }}
                >
                  {r.compound ?? "–"}
                </span>
              </span>
              <span className="num text-right text-[10px]" style={{ color: "var(--color-dim)" }}>
                {r.sectors.map((s, i) => (
                  <span key={i} style={{ color: SECTOR_COLOR[r.sector_state[i]] ?? "var(--color-dim)" }}>
                    {s !== null ? "●" : "·"}
                  </span>
                ))}
              </span>
              <span className="num text-right text-[10px]" style={{ color: "var(--color-muted)" }}>
                {r.last_lap ? r.last_lap.toFixed(1) : "—"}
              </span>
            </div>
          );
        })}
        {rows.length === 0 && (
          <div className="px-3 py-6 text-center text-[11px]" style={{ color: "var(--color-dim)" }}>
            {m.awaitingTiming}
          </div>
        )}
      </div>
    </section>
  );
}
