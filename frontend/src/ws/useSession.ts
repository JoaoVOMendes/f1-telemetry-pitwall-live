import { useCallback, useEffect, useRef, useState } from "react";
import type { CarPos, Driver, Fidelity, RaceControlEvent, RadioItem, SessionMeta, ServerMsg, Span, StrategyItem, Telemetry, TowerRow, Track, Weather } from "../types";

export type Status = "conectando" | "conectado" | "reconectando" | "offline";

export interface SessionState {
  status: Status;
  session: SessionMeta | null;
  roster: Driver[];
  fidelity: Fidelity | null;
  track: Track | null;
  span: Span | null;
  cars: CarPos[];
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
}

const WS_URL = `${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws`;

export function useSession() {
  const [state, setState] = useState<SessionState>({
    status: "conectando",
    session: null,
    roster: [],
    fidelity: null,
    track: null,
    span: null,
    cars: [],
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
  });

  const wsRef = useRef<WebSocket | null>(null);
  const retry = useRef(0);
  const timer = useRef<number | null>(null);

  const connect = useCallback(() => {
    const ws = new WebSocket(WS_URL);
    wsRef.current = ws;

    ws.onopen = () => {
      retry.current = 0;
      setState((s) => ({ ...s, status: "conectado" }));
    };

    ws.onmessage = (ev) => {
      const msg = JSON.parse(ev.data) as ServerMsg;
      setState((s) => {
        switch (msg.kind) {
          case "hello": {
            // Quando a sessão é trocada, busca o novo traçado correspondente
            fetch("/track")
              .then((r) => (r.ok ? r.json() : null))
              .then((track: Track | null) => {
                setState((prev) => ({ ...prev, track: track && Array.isArray(track.xy) ? track : null }));
              })
              .catch(() => undefined);

            return {
              ...s,
              session: msg.session,
              roster: msg.roster,
              fidelity: msg.fidelity,
              span: msg.span ?? null,
              cars: [],
              rows: [],
              radios: [],
              raceControl: [],
              strategy: [],
              weather: null,
              telemetry: null,
            };
          }
          case "clock":
            return { ...s, t: msg.t, playing: msg.playing, rate: msg.rate, lastMessageAt: Date.now() };
          case "positions":
            return { ...s, cars: msg.cars, t: msg.t, lastMessageAt: Date.now() };
          case "timing":
            return { ...s, rows: msg.rows, t: msg.t, lastMessageAt: Date.now() };
          case "radio": {
            // Mantém os últimos rádios no feed (máximo 20 itens)
            const exists = s.radios.some((r) => r.url === msg.item.url);
            const updated = exists
              ? s.radios.map((r) => (r.url === msg.item.url ? msg.item : r))
              : [msg.item, ...s.radios].slice(0, 20);
            return { ...s, radios: updated, t: msg.t, lastMessageAt: Date.now() };
          }
          case "telemetry":
            return { ...s, telemetry: msg };
          case "strategy":
            return { ...s, strategy: msg.predictions, t: msg.t, lastMessageAt: Date.now() };
          case "weather":
            return { ...s, weather: msg.w, t: msg.t, lastMessageAt: Date.now() };
          case "race_control": {
            const updatedRc = [msg.event, ...s.raceControl.filter((rc) => rc.message !== msg.event.message)].slice(0, 30);
            return { ...s, raceControl: updatedRc, t: msg.t, lastMessageAt: Date.now() };
          }
          default:
            return s;
        }
      });
    };

    ws.onclose = () => {
      setState((s) => ({ ...s, status: "reconectando" }));
      const delay = Math.min(500 * 2 ** retry.current, 8000);
      retry.current += 1;
      timer.current = window.setTimeout(connect, delay);
    };

    ws.onerror = () => ws.close();
  }, []);

  useEffect(() => {
    connect();
    return () => {
      if (timer.current) window.clearTimeout(timer.current);
      wsRef.current?.close();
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
