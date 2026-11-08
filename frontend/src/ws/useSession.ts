import { useCallback, useEffect, useRef, useState } from "react";
import type { CarPos, Driver, Fidelity, PositionTimelineFrame, RaceControlEvent, RadioItem, SessionMeta, ServerMsg, Span, StrategyItem, Telemetry, TowerRow, Track, Weather } from "../types";

export type Status = "conectando" | "conectado" | "reconectando" | "offline";

export interface SessionState {
  status: Status;
  session: SessionMeta | null;
  roster: Driver[];
  fidelity: Fidelity | null;
  track: Track | null;
  span: Span | null;
  cars: CarPos[];
  carsT: number;
  rows: TowerRow[];
  radios: RadioItem[];
  raceControl: RaceControlEvent[];
  strategy: StrategyItem[];
  weather: Weather | null;
  telemetry: Telemetry | null;
  t: number;
  playing: boolean;
  rate: number;
  lastMessageAt: number;
  timeline: PositionTimelineFrame[];
}

const isLocalDev = typeof window !== "undefined" && (location.hostname === "localhost" || location.hostname === "127.0.0.1");
const WS_URL = isLocalDev && (location.port === "5174" || location.port === "5173")
  ? `ws://${location.hostname}:8000/ws`
  : `${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws`;

export function useSession() {
  const [state, setState] = useState<SessionState>({
    status: "conectando",
    session: null,
    roster: [],
    fidelity: null,
    track: null,
    span: null,
    cars: [],
    carsT: 0,
    rows: [],
    radios: [],
    raceControl: [],
    strategy: [],
    weather: null,
    telemetry: null,
    t: 0,
    playing: false,
    rate: 1,
    lastMessageAt: 0,
    timeline: [],
  });

  const wsRef = useRef<WebSocket | null>(null);
  const retry = useRef(0);
  const timer = useRef<number | null>(null);

  const connect = useCallback(() => {
    if (timer.current !== null) {
      window.clearTimeout(timer.current);
      timer.current = null;
    }
    if (wsRef.current) {
      const prev = wsRef.current;
      prev.onopen = null;
      prev.onmessage = null;
      prev.onclose = null;
      prev.onerror = null;
      try {
        prev.close();
      } catch {
        // ignore
      }
      wsRef.current = null;
    }

    const ws = new WebSocket(WS_URL);
    wsRef.current = ws;

    ws.onopen = () => {
      if (wsRef.current !== ws) return;
      retry.current = 0;
      setState((s) => ({ ...s, status: "conectado" }));
    };

    ws.onmessage = (ev) => {
      if (wsRef.current !== ws) return;
      const msg = JSON.parse(ev.data) as ServerMsg;
      setState((s) => {
        switch (msg.kind) {
          case "hello": {
            // Traçado pré-carregado diretamente no handshake (0ms de atraso)
            const preloadedTrack = msg.track && Array.isArray((msg.track as any).xy) && (msg.track as any).xy.length > 0
              ? (msg.track as unknown as Track)
              : null;

            if (!preloadedTrack) {
              fetch("/track")
                .then((r) => (r.ok ? r.json() : null))
                .then((track: Track | null) => {
                  setState((prev) => ({ ...prev, track: track && Array.isArray(track.xy) ? track : null }));
                })
                .catch(() => undefined);
            }

            return {
              ...s,
              session: msg.session,
              roster: msg.roster,
              fidelity: msg.fidelity,
              span: msg.span ?? null,
              track: preloadedTrack ?? s.track,
              t: msg.t,
              cars: [],
              carsT: msg.t,
              rows: [],
              radios: [],
              raceControl: [],
              strategy: [],
              weather: null,
              telemetry: null,
              timeline: [],
            };
          }
          case "clock":
            return { ...s, t: msg.t, playing: msg.playing, rate: msg.rate, lastMessageAt: Date.now() };
          case "positions":
            return {
              ...s,
              cars: msg.cars,
              carsT: msg.t,
              t: Math.abs(msg.t - s.t) > 1.0 ? msg.t : Math.max(s.t, msg.t),
              lastMessageAt: Date.now(),
            };
          case "timing":
            return { ...s, rows: msg.rows, lastMessageAt: Date.now() };
          case "radio": {
            // Mantém os rádios no feed em ordem cronológica reversa
            const item = { ...msg.item, t: msg.item.t ?? msg.t };
            const exists = s.radios.some((r) => r.url === item.url);
            const updated = exists
              ? s.radios.map((r) => (r.url === item.url ? { ...r, ...item } : r))
              : [item, ...s.radios].slice(0, 30);
            return { ...s, radios: updated, lastMessageAt: Date.now() };
          }
          case "telemetry":
            return { ...s, telemetry: msg };
          case "strategy":
            return { ...s, strategy: msg.predictions, lastMessageAt: Date.now() };
          case "weather":
            return { ...s, weather: msg.w, lastMessageAt: Date.now() };
          case "race_control": {
            const updatedRc = [msg.event, ...s.raceControl.filter((rc) => rc.message !== msg.event.message)].slice(0, 30);
            return { ...s, raceControl: updatedRc, lastMessageAt: Date.now() };
          }
          default:
            return s;
        }
      });
    };

    ws.onclose = () => {
      if (wsRef.current !== ws) return;
      setState((s) => ({ ...s, status: "reconectando" }));
      const delay = Math.min(500 * 2 ** retry.current, 5000);
      retry.current += 1;
      timer.current = window.setTimeout(connect, delay);
    };

    ws.onerror = () => {
      if (wsRef.current !== ws) return;
      ws.close();
    };
  }, []);

  useEffect(() => {
    connect();
    return () => {
      if (timer.current !== null) {
        window.clearTimeout(timer.current);
        timer.current = null;
      }
      if (wsRef.current) {
        const ws = wsRef.current;
        ws.onopen = null;
        ws.onmessage = null;
        ws.onclose = null;
        ws.onerror = null;
        wsRef.current = null;
        try {
          ws.close();
        } catch {
          // ignore
        }
      }
    };
  }, [connect]);

  useEffect(() => {
    fetch("/track")
      .then((r) => (r.ok ? r.json() : null))
      .then((track: Track | null) => {
        if (track && Array.isArray(track.xy)) setState((s) => ({ ...s, track }));
      })
      .catch(() => undefined);
  }, []);

  const send = useCallback((msg: unknown) => {
    const ws = wsRef.current;
    if (ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify(msg));
  }, []);

  const play = useCallback(() => send({ kind: "play" }), [send]);
  const pause = useCallback(() => send({ kind: "pause" }), [send]);
  const seek = useCallback((t: number) => send({ kind: "seek", t }), [send]);
  const setRate = useCallback((x: number) => send({ kind: "rate", x }), [send]);

  return { ...state, send, play, pause, seek, setRate };
}
