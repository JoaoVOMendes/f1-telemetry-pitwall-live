export interface Driver {
  number: number;
  code: string;
  name: string;
  team: string;
  color: string;
}

export interface SessionMeta {
  session_key: number;
  year: number;
  circuit: string;
  session_name: string;
  date_start: string;
  tier: "A" | "B";
}

export interface Fidelity {
  tier: "A" | "B";
  sectors: "exact" | "derived" | "none";
  telemetry_hz: number;
  radio: boolean;
  drs: boolean;
  tyre: boolean;
}

/** Faixa navegável da sessão — limites do scrubber. */
export interface Span {
  start: number;
  end: number;
}

export type SectorState = "best" | "personal" | "slower" | "running" | "none";

export interface CarPos {
  n: number;
  x: number;
  y: number;
  p: number;
  pit: 0 | 1;
  drs: number;
}

export interface TowerRow {
  n: number;
  code: string;
  pos: number | null;
  gap_leader: number | null;
  gap_ahead: number | null;
  lap: number;
  compound: "S" | "M" | "H" | "I" | "W" | null;
  tyre_age: number;
  last_lap: number | null;
  sectors: (number | null)[];
  sector_state: SectorState[];
  in_pit: 0 | 1;
  status: "RUN" | "OUT" | "DNS" | "DSQ";
}

export interface TrackTurn {
  n: number;
  name: string;
  x: number;
  y: number;
  p: number;
}

export interface TrackDrsZone {
  id: number;
  start_p: number;
  end_p: number;
  name?: string;
}

export interface Track {
  circuit: string;
  length_m: number;
  splits_m: number[];
  drs_zones: (number[] | TrackDrsZone)[];
  turns?: TrackTurn[];
  xy: [number, number][];
}


export interface TelemetrySeries {
  n: number;
  t: number[];
  d?: number[];
  speed: number[];
  throttle: number[];
  brake: number[];
  gear: number[];
}

export interface Telemetry {
  kind: "telemetry";
  frm: number;
  to: number;
  lap?: number | null;
  series: TelemetrySeries[];
}

export interface SubTelemetry {
  kind: "sub_telemetry";
  drivers: number[];
  frm: number;
  to: number;
  lap?: number | null;
}
export interface RadioItem {
  n: number;
  url: string;
  text: string | null;
  translation: string | null;
  state: "transcribing" | "translating" | "ready" | "rejected";
  t?: number;
}

export interface StrategyItem {
  n: number;
  code: string;
  current_pos: number | null;
  predicted_return_pos: number | null;
  gap_to_leader: number | null;
  pit_loss_s: number;
  rejoin_behind_code: string | null;
  rejoin_ahead_code: string | null;
  undercut_target: string | null;
  undercut_viable: boolean;
  insight: string;
}

export interface RaceControlEvent {
  category: string;
  flag: string | null;
  message: string;
  scope: string | null;
  sector: number | null;
  driver_number: number | null;
}

export interface Weather {
  air_c: number | null;
  track_c: number | null;
  humidity: number | null;
  rain: boolean | null;
  wind_speed: number | null;
  wind_direction: number | null;
  pressure: number | null;
}

export interface PositionTimelineFrame {
  t: number;
  cars: {
    n: number;
    p: number;
    drs: number;
    pit: 0 | 1;
  }[];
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

export type ServerMsg =
  | {
      kind: "hello";
      t: number;
      session: SessionMeta;
      roster: Driver[];
      track: unknown;
      fidelity: Fidelity;
      span: Span | null;
    }
  | { kind: "clock"; t: number; rate: number; playing: boolean }
  | { kind: "positions"; t: number; cars: CarPos[] }
  | { kind: "timing"; t: number; rows: TowerRow[] }
  | { kind: "radio"; t: number; item: RadioItem }
  | { kind: "strategy"; t: number; predictions: StrategyItem[] }
  | { kind: "weather"; t: number; w: Weather }
  | { kind: "race_control"; t: number; event: RaceControlEvent }
  | Telemetry;
