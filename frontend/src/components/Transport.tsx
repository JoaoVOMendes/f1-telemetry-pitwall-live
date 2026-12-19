import { useCallback, useEffect, useRef, useState } from "react";
import { useI18n } from "../i18n";
import { clamp, fmtClock, pct } from "../lib/format";
import type { Span } from "../types";

const RATES = [0.25, 0.5, 1, 2, 4, 8];

interface Props {
  t: number;
  playing: boolean;
  rate: number;
  span: Span | null;
  onPlay: () => void;
  onPause: () => void;
  onSeek: (t: number) => void;
  onRate: (x: number) => void;
}

/**
 * Controles de transporte: play/pause, scrubber e velocidade.
 *
 * O scrubber mantém um valor local enquanto o usuário arrasta — o relógio do
 * servidor continua correndo e sobrescreveria o dedo no meio do gesto.
 */
export function Transport({ t, playing, rate, span, onPlay, onPause, onSeek, onRate }: Props) {
  const { m } = useI18n();
  const [draft, setDraft] = useState<number | null>(null);
  const [displayT, setDisplayT] = useState<number>(t);
  const syncRef = useRef({ t, at: performance.now(), playing, rate, span });
  const isDraggingRef = useRef(false);

  useEffect(() => {
    const sync = syncRef.current;
    const now = performance.now();
    const est = sync.t + (sync.playing ? ((now - sync.at) / 1000) * sync.rate : 0);
    if (sync.playing !== playing || sync.rate !== rate || Math.abs(est - t) > 0.4) {
      syncRef.current = { t, at: now, playing, rate, span };
      setDisplayT(t);
    } else {
      syncRef.current.span = span;
    }
  }, [t, playing, rate, span]);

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
      const capped = sync.span ? Math.min(sync.span.end, current) : current;
      setDisplayT(capped);
    }, 100);
    return () => window.clearInterval(interval);
  }, [playing]);

  const lo = span?.start ?? 0;
  const hi = span?.end ?? lo + 1;
  const value = draft ?? clamp(displayT, lo, hi);
  const step = 0.1; // scrubber suave e responsivo

  const commitSeek = useCallback(
    (v: number) => {
      isDraggingRef.current = false;
      setDraft(null);
      setDisplayT(v);
      syncRef.current = {
        t: v,
        at: performance.now(),
        playing,
        rate,
        span: syncRef.current.span,
      };
      onSeek(v);
    },
    [onSeek, playing, rate],
  );

  const handlePointerDown = () => {
    isDraggingRef.current = true;
  };

  const handlePointerUp = (e: React.PointerEvent<HTMLInputElement>) => {
    const v = Number((e.target as HTMLInputElement).value);
    commitSeek(v);
  };

  const handleChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const v = Number(e.target.value);
    if (!isDraggingRef.current) {
      // Clique direto na barra sem arrastar: aplica o seek imediatamente!
      commitSeek(v);
    } else {
      // Arrastando continuamente: atualiza apenas a prévia visual
      setDraft(v);
    }
  };

  const toggle = useCallback(() => {
    if (playing) onPause();
    else onPlay();
  }, [playing, onPlay, onPause]);

  // atalhos: espaço alterna, setas andam 5 s
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const el = e.target as HTMLElement | null;
      const tag = el?.tagName ?? "";
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
      if (e.code === "Space") {
        e.preventDefault();
        toggle();
      } else if (e.code === "ArrowLeft" || e.code === "ArrowRight") {
        e.preventDefault();
        const d = e.code === "ArrowRight" ? 5 : -5;
        commitSeek(clamp(value + d, lo, hi));
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [toggle, commitSeek, value, lo, hi]);

  const disabled = span === null;

  return (
    <section className="panel flex items-center gap-3 px-3" style={{ gridArea: "trn" }}>
      <button
        type="button"
        onClick={toggle}
        disabled={disabled}
        title={playing ? m.pauseShortcut : m.playShortcut}
        className="btn-play"
        aria-label={playing ? m.pause : m.play}
      >
        {playing ? "❚❚" : "▶"}
      </button>

      <div className="num text-[11px] tabular-nums" style={{ color: "var(--color-muted)" }}>
        {fmtClock(value)}
      </div>

      <div className="relative flex-1">
        <div className="rail">
          <div className="rail-fill" style={{ width: `${pct(value, lo, hi)}%` }} />
        </div>
        <input
          type="range"
          className="scrub"
          min={lo}
          max={hi}
          step={step}
          value={value}
          disabled={disabled}
          aria-label={m.sessionPosition}
          onPointerDown={handlePointerDown}
          onPointerUp={handlePointerUp}
          onChange={handleChange}
          onKeyUp={(e) => commitSeek(Number((e.target as HTMLInputElement).value))}
          onBlur={() => draft !== null && commitSeek(draft)}
        />
      </div>

      <div className="num text-[11px] tabular-nums" style={{ color: "var(--color-dim)" }}>
        {fmtClock(hi)}
      </div>

      <div className="flex items-center gap-1">
        {RATES.map((r) => {
          const on = Math.abs(r - rate) < 1e-9;
          return (
            <button
              key={r}
              type="button"
              onClick={() => onRate(r)}
              disabled={disabled}
              className={`btn-rate ${on ? "on" : ""}`}
              aria-pressed={on}
            >
              {r}×
            </button>
          );
        })}
      </div>
    </section>
  );
}
