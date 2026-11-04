import { useCallback, useEffect, useRef, useState } from "react";
import type { CarPos, Driver, Fidelity, SessionMeta, ServerMsg, Telemetry, TowerRow, Track } from "../types";

export type Status = "conectando" | "conectado" | "reconectando" | "offline";

export interface SessionState {
  status: Status;
  session: SessionMeta | null;
  roster: Driver[];
  fidelity: Fidelity | null;
  track: Track | null;
  cars: CarPos[];
  rows: TowerRow[];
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
    cars: [],
    rows: [],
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
          case "hello":
            return { ...s, session: msg.session, roster: msg.roster, fidelity: msg.fidelity };
          case "clock":
            return { ...s, t: msg.t, playing: msg.playing, rate: msg.rate, lastMessageAt: Date.now() };
          case "positions":
            return { ...s, cars: msg.cars, t: msg.t, lastMessageAt: Date.now() };
          case "timing":
            return { ...s, rows: msg.rows, t: msg.t, lastMessageAt: Date.now() };
          case "telemetry":
            return { ...s, telemetry: msg };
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

  return { ...state, send };
}
