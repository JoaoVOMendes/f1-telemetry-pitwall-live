import { useEffect, useRef } from "react";
import uPlot from "uplot";
import "uplot/dist/uPlot.min.css";

export interface ChartSeries {
  label: string;
  color: string;
  data: number[];
  dash?: boolean;
  width?: number;
}

export interface ChartTurnMarker {
  n: number;
  name: string;
  d: number;
}

interface Props {
  title: string;
  t: number[];
  series: ChartSeries[];
  yMin?: number;
  yMax?: number;
  unit?: string;
  xUnit?: "m" | "s";
  turns?: ChartTurnMarker[];
  showTurnBadges?: boolean;
}

const AXIS = {
  stroke: "#5b677a",
  grid: { stroke: "#1b2231", width: 1 },
  ticks: { stroke: "#1b2231", width: 1 },
  font: "10px Segoe UI, system-ui, sans-serif",
  size: 28,
};

export function Chart({
  title,
  t,
  series,
  yMin,
  yMax,
  unit,
  xUnit = "s",
  turns,
  showTurnBadges = false,
}: Props) {
  const boxRef = useRef<HTMLDivElement | null>(null);
  const plotRef = useRef<uPlot | null>(null);

  useEffect(() => {
    const el = boxRef.current;
    if (!el) return;

    const opts: uPlot.Options = {
      width: el.clientWidth || 400,
      height: el.clientHeight || 150,
      padding: [8, 8, 0, 0],
      cursor: {
        show: true,
        x: true,
        y: false,
        drag: { setScale: false },
      },
      legend: { show: false },
      scales: { x: { time: false }, y: { range: () => [yMin ?? null, yMax ?? null] } },
      axes: [
        {
          ...AXIS,
          values: (_u, splits) =>
            splits.map((v) => (xUnit === "m" ? `${Math.round(v)}m` : `${Math.round(v)}s`)),
        },
        { ...AXIS, size: 38 },
      ],
      series: [
        {},
        ...series.map((s) => ({
          label: s.label,
          stroke: s.color,
          width: s.width ?? 1.5,
          dash: s.dash ? [4, 4] : undefined,
          points: { show: false },
        })),
      ],
      hooks: {
        draw: [
          (u: uPlot) => {
            if (!turns || turns.length === 0 || xUnit !== "m") return;
            const ctx = u.ctx;
            ctx.save();
            ctx.font = "bold 9px monospace";
            ctx.textAlign = "center";
            let lastBadgeX = -999;

            for (const turn of turns) {
              const cx = u.valToPos(turn.d, "x", true);
              if (cx >= u.bbox.left && cx <= u.bbox.left + u.bbox.width) {
                // Linha vertical sutil do corner (sem poluição)
                ctx.strokeStyle = "rgba(100, 116, 139, 0.25)";
                ctx.setLineDash([2, 3]);
                ctx.beginPath();
                ctx.moveTo(cx, u.bbox.top);
                ctx.lineTo(cx, u.bbox.top + u.bbox.height);
                ctx.stroke();

                // Badge de curva (T1, T2...) apenas se habilitado e com espaçamento anti-colisão
                if (showTurnBadges && cx - lastBadgeX >= 26) {
                  lastBadgeX = cx;
                  ctx.setLineDash([]);
                  ctx.fillStyle = "rgba(15, 23, 42, 0.85)";
                  ctx.fillRect(cx - 9, u.bbox.top + 2, 18, 12);
                  ctx.strokeStyle = "rgba(56, 189, 248, 0.6)";
                  ctx.lineWidth = 1;
                  ctx.strokeRect(cx - 9, u.bbox.top + 2, 18, 12);
                  ctx.fillStyle = "#38bdf8";
                  ctx.fillText(`T${turn.n}`, cx, u.bbox.top + 11);
                }
              }
            }
            ctx.restore();
          },
        ],
      },
    };

    const data: uPlot.AlignedData = [t, ...series.map((s) => s.data)];
    const plot = new uPlot(opts, data, el);
    plotRef.current = plot;

    const ro = new ResizeObserver(() => {
      plot.setSize({ width: el.clientWidth, height: el.clientHeight });
    });
    ro.observe(el);

    return () => {
      ro.disconnect();
      plot.destroy();
      plotRef.current = null;
    };
    // recriar só quando muda a estrutura de séries ou xUnit ou turns
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [series.length, yMin, yMax, title, xUnit, turns?.length]);

  useEffect(() => {
    plotRef.current?.setData([t, ...series.map((s) => s.data)] as uPlot.AlignedData);
  }, [t, series]);

  return (
    <div className="flex min-w-0 flex-1 flex-col">
      <div className="mb-1 flex items-baseline justify-between px-1">
        <span className="text-[10px] font-semibold" style={{ color: "var(--color-muted)" }}>
          {title}
        </span>
        <span className="num text-[10px]" style={{ color: "var(--color-dim)" }}>
          {unit ?? ""}
        </span>
      </div>
      <div className="flex flex-wrap gap-2 px-1 pb-1">
        {series.map((s) => (
          <span key={s.label} className="flex items-center gap-1 text-[9px]" style={{ color: "var(--color-muted)" }}>
            <span className="inline-block h-[2px] w-3" style={{ background: s.color }} />
            {s.label}
          </span>
        ))}
      </div>
      <div ref={boxRef} className="min-h-0 flex-1" />
    </div>
  );
}
