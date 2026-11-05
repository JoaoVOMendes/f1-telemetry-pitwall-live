import { useCallback, useEffect, useState } from "react";
import { clamp, fmtClock, pct, seekStep } from "../lib/format";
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
  const [draft, setDraft] = useState<number | null>(null);

  const lo = span?.start ?? 0;
  const hi = span?.end ?? lo + 1;
  const value = draft ?? clamp(t, lo, hi);
  const step = seekStep(hi - lo);

  const commit = useCallback(
    (v: number) => {
      setDraft(null);
      onSeek(v);
    },
    [onSeek],
  );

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
        onSeek(clamp(value + d, lo, hi));
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [toggle, onSeek, value, lo, hi]);

  const disabled = span === null;

  return (
    <section className="panel flex items-center gap-3 px-3" style={{ gridArea: "trn" }}>
      <button
        type="button"
        onClick={toggle}
        disabled={disabled}
        title={playing ? "Pausar (espaço)" : "Reproduzir (espaço)"}
        className="btn-play"
        aria-label={playing ? "Pausar" : "Reproduzir"}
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
          aria-label="Posição na sessão"
          onChange={(e) => setDraft(Number(e.target.value))}
          onPointerUp={() => draft !== null && commit(draft)}
          onKeyUp={() => draft !== null && commit(draft)}
          onBlur={() => draft !== null && commit(draft)}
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
