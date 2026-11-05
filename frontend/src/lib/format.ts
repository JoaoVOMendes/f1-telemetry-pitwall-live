/** Formatação e matemática de UI — funções puras, sem React. */

/** Segundos de sessão → `hh:mm:ss`. Negativo ou inválido vira `00:00:00`. */
export function fmtClock(t: number | null | undefined): string {
  if (t === null || t === undefined || !Number.isFinite(t)) return "00:00:00";
  const s = Math.max(0, Math.floor(t));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const sec = s % 60;
  return [h, m, sec].map((v) => String(v).padStart(2, "0")).join(":");
}

export function clamp(v: number, lo: number, hi: number): number {
  if (hi < lo) return lo;
  return Math.min(hi, Math.max(lo, v));
}

/** Posição fracionária de `v` em `[lo, hi]` — 0 quando não há faixa. */
export function pct(v: number, lo: number, hi: number): number {
  if (!Number.isFinite(lo) || !Number.isFinite(hi) || hi <= lo) return 0;
  return clamp(((v - lo) / (hi - lo)) * 100, 0, 100);
}

/** Passo do scrubber: fino em janelas curtas, grosso em corridas inteiras. */
export function seekStep(spanS: number): number {
  if (!Number.isFinite(spanS) || spanS <= 0) return 1;
  if (spanS <= 300) return 0.5;
  if (spanS <= 3600) return 1;
  return 5;
}
