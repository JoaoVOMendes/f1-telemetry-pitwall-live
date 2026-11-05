import { useEffect, useMemo, useRef } from "react";
import type { CarPos, Driver, Track } from "../types";

interface Props {
  track: Track | null;
  cars: CarPos[];
  roster: Driver[];
}

function cumulative(xy: [number, number][]): number[] {
  const cum = [0];
  for (let i = 1; i < xy.length; i++) {
    const dx = xy[i][0] - xy[i - 1][0];
    const dy = xy[i][1] - xy[i - 1][1];
    cum.push(cum[i - 1] + Math.hypot(dx, dy));
  }
  return cum;
}

function at(p: number, xy: [number, number][], cum: number[]): [number, number] {
  const total = cum[cum.length - 1];
  const s = (((p % 1) + 1) % 1) * total;
  let lo = 0;
  let hi = cum.length - 1;
  while (lo < hi - 1) {
    const mid = (lo + hi) >> 1;
    if (cum[mid] <= s) lo = mid;
    else hi = mid;
  }
  const span = cum[hi] - cum[lo] || 1;
  const k = (s - cum[lo]) / span;
  return [xy[lo][0] + k * (xy[hi][0] - xy[lo][0]), xy[lo][1] + k * (xy[hi][1] - xy[lo][1])];
}

interface InterpolatedCar {
  n: number;
  currentP: number;
  prevP: number;
  targetP: number;
  speedP: number; // velocidade estimada de arco por segundo (progresso/seg)
  lastUpdate: number;
  drs: number;
  pit: 0 | 1;
}

export function TrackMap({ track, cars, roster }: Props) {
  const trackCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const carsCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const containerRef = useRef<HTMLDivElement | null>(null);

  const cum = useMemo(() => (track ? cumulative(track.xy) : []), [track]);
  const byNumber = useMemo(() => new Map(roster.map((d) => [d.number, d])), [roster]);

  // Estado interno dos carros para interpolação preditiva contínua
  const interpolatedCarsRef = useRef<Map<number, InterpolatedCar>>(new Map());

  // Atualiza os alvos de interpolação e estima a velocidade de cada carro ao receber pacotes
  useEffect(() => {
    const now = performance.now();
    const map = interpolatedCarsRef.current;

    for (const car of cars) {
      const existing = map.get(car.n);
      if (!existing) {
        map.set(car.n, {
          n: car.n,
          currentP: car.p,
          prevP: car.p,
          targetP: car.p,
          speedP: 0.012, // fallback inicial razoável (~80s por volta)
          lastUpdate: now,
          drs: car.drs,
          pit: car.pit,
        });
      } else {
        const dt = Math.max(0.01, (now - existing.lastUpdate) / 1000);
        let dp = car.p - existing.targetP;
        if (dp > 0.5) dp -= 1.0;
        else if (dp < -0.5) dp += 1.0;

        // Se o carro avançou para frente, calibra a velocidade contínua
        if (dp > 0 && dp < 0.2) {
          const instantSpeed = dp / dt;
          existing.speedP = existing.speedP * 0.4 + instantSpeed * 0.6;
        }

        existing.prevP = existing.targetP;
        existing.targetP = car.p;
        existing.lastUpdate = now;
        existing.drs = car.drs;
        existing.pit = car.pit;
      }
    }
  }, [cars]);

  // Redimensiona os canvases e desenha o traçado estático (em cache)
  useEffect(() => {
    const container = containerRef.current;
    const trackCanvas = trackCanvasRef.current;
    const carsCanvas = carsCanvasRef.current;
    if (!container || !trackCanvas || !carsCanvas || !track) return;

    const dpr = window.devicePixelRatio || 1;
    const w = container.clientWidth;
    const h = container.clientHeight;

    trackCanvas.width = Math.max(1, Math.floor(w * dpr));
    trackCanvas.height = Math.max(1, Math.floor(h * dpr));
    trackCanvas.style.width = `${w}px`;
    trackCanvas.style.height = `${h}px`;

    carsCanvas.width = Math.max(1, Math.floor(w * dpr));
    carsCanvas.height = Math.max(1, Math.floor(h * dpr));
    carsCanvas.style.width = `${w}px`;
    carsCanvas.style.height = `${h}px`;

    const ctx = trackCanvas.getContext("2d");
    if (!ctx) return;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);

    const xs = track.xy.map((p) => p[0]);
    const ys = track.xy.map((p) => p[1]);
    const minX = Math.min(...xs);
    const maxX = Math.max(...xs);
    const minY = Math.min(...ys);
    const maxY = Math.max(...ys);
    const pad = 36;
    const scale = Math.min((w - pad * 2) / (maxX - minX || 1), (h - pad * 2) / (maxY - minY || 1));
    const ox = (w - (maxX - minX) * scale) / 2 - minX * scale;
    const oy = (h - (maxY - minY) * scale) / 2 - minY * scale;
    const tx = (x: number) => x * scale + ox;
    const ty = (y: number) => h - (y * scale + oy);

    // Asfalto do circuito
    ctx.lineJoin = "round";
    ctx.lineCap = "round";
    ctx.beginPath();
    track.xy.forEach(([x, y], i) => (i === 0 ? ctx.moveTo(tx(x), ty(y)) : ctx.lineTo(tx(x), ty(y))));
    ctx.closePath();
    ctx.strokeStyle = "#242d3d";
    ctx.lineWidth = 15;
    ctx.stroke();
    ctx.strokeStyle = "#121824";
    ctx.lineWidth = 9;
    ctx.stroke();

    // Splits de setor
    for (const split of track.splits_m ?? []) {
      const p = split / track.length_m;
      const [x, y] = at(p, track.xy, cum);
      ctx.beginPath();
      ctx.arc(tx(x), ty(y), 4, 0, Math.PI * 2);
      ctx.fillStyle = "#38bdf8";
      ctx.fill();
    }

    // Linha de chegada
    const [sx, sy] = at(0, track.xy, cum);
    ctx.beginPath();
    ctx.moveTo(tx(sx) - 7, ty(sy) - 7);
    ctx.lineTo(tx(sx) + 7, ty(sy) + 7);
    ctx.strokeStyle = "#e6edf3";
    ctx.lineWidth = 3;
    ctx.stroke();
  }, [track, cum]);

  // Loop contínuo a 60 FPS com Dead Reckoning + LERP para eliminação total de travamentos
  useEffect(() => {
    let animId: number;
    let lastFrameTime = performance.now();

    const render = (now: number) => {
      const dt = Math.min(0.05, Math.max(0.001, (now - lastFrameTime) / 1000));
      lastFrameTime = now;

      const container = containerRef.current;
      const carsCanvas = carsCanvasRef.current;
      if (!container || !carsCanvas || !track || cum.length === 0) {
        animId = requestAnimationFrame(render);
        return;
      }

      const dpr = window.devicePixelRatio || 1;
      const w = container.clientWidth;
      const h = container.clientHeight;
      const ctx = carsCanvas.getContext("2d");
      if (!ctx) return;

      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, w, h);

      const xs = track.xy.map((p) => p[0]);
      const ys = track.xy.map((p) => p[1]);
      const minX = Math.min(...xs);
      const maxX = Math.max(...xs);
      const minY = Math.min(...ys);
      const maxY = Math.max(...ys);
      const pad = 36;
      const scale = Math.min((w - pad * 2) / (maxX - minX || 1), (h - pad * 2) / (maxY - minY || 1));
      const ox = (w - (maxX - minX) * scale) / 2 - minX * scale;
      const oy = (h - (maxY - minY) * scale) / 2 - minY * scale;
      const tx = (x: number) => x * scale + ox;
      const ty = (y: number) => h - (y * scale + oy);

      // Dead Reckoning: continua avançando o progresso do carro continuamente com o delta de tempo
      interpolatedCarsRef.current.forEach((car) => {
        // Projeção contínua (avaliação dead-reckoning)
        const predictedP = (car.currentP + car.speedP * dt) % 1.0;

        // Erro entre a previsão contínua e o alvo do servidor
        let diff = car.targetP - predictedP;
        if (diff > 0.5) diff -= 1.0;
        else if (diff < -0.5) diff += 1.0;

        // Suaviza a convergência contra o alvo sem degraus bruscos
        const correctedP = predictedP + diff * 0.12;
        car.currentP = ((correctedP % 1.0) + 1.0) % 1.0;

        const [x, y] = at(car.currentP, track.xy, cum);
        const driver = byNumber.get(car.n);
        const px = tx(x);
        const py = ty(y);

        // Indicador de DRS ativo
        const hasDrs = car.drs === 10 || car.drs === 12 || car.drs === 14;
        if (hasDrs) {
          ctx.beginPath();
          ctx.arc(px, py, 11, 0, Math.PI * 2);
          ctx.strokeStyle = "#10b981";
          ctx.lineWidth = 2.5;
          ctx.stroke();

          ctx.fillStyle = "#10b981";
          ctx.font = "bold 8px monospace";
          ctx.textAlign = "center";
          ctx.fillText("DRS", px, py - 13);
        }

        // Bolinha do carro
        ctx.beginPath();
        ctx.arc(px, py, 7.5, 0, Math.PI * 2);
        ctx.fillStyle = driver?.color ?? "#8b98a9";
        ctx.fill();
        ctx.lineWidth = 2;
        ctx.strokeStyle = "#0b0e14";
        ctx.stroke();

        // Letras do código do piloto (ex: VER, HAM, NOR)
        if (driver?.code) {
          ctx.fillStyle = "#ffffff";
          ctx.font = "bold 7px sans-serif";
          ctx.textAlign = "center";
          ctx.textBaseline = "middle";
          ctx.fillText(driver.code, px, py);
        }

        // Indicador de Pit Lane
        if (car.pit === 1) {
          ctx.beginPath();
          ctx.arc(px, py, 10.5, 0, Math.PI * 2);
          ctx.strokeStyle = "#ffd166";
          ctx.lineWidth = 2;
          ctx.stroke();
        }
      });

      animId = requestAnimationFrame(render);
    };

    animId = requestAnimationFrame(render);
    return () => cancelAnimationFrame(animId);
  }, [track, cum, byNumber]);

  return (
    <section className="panel relative flex min-h-0 flex-col" style={{ gridArea: "map" }}>
      <div className="flex items-baseline justify-between px-3 py-2 z-10">
        <h2 className="text-xs font-semibold" style={{ color: "var(--color-muted)" }}>
          MAPA DO CIRCUITO 2D ({track?.circuit?.toUpperCase() || "CARREGANDO..."})
        </h2>
        <span className="text-[10px]" style={{ color: "var(--color-dim)" }}>
          {track ? `${(track.length_m / 1000).toFixed(3)} km • 60 FPS` : "sem traçado"}
        </span>
      </div>

      <div ref={containerRef} className="relative min-h-0 flex-1 w-full h-full">
        {/* Canvas de fundo: Asfalto e splits desenhados uma única vez */}
        <canvas ref={trackCanvasRef} className="absolute inset-0 block pointer-events-none" />
        {/* Canvas de frente: Bolinhas animadas a 60 FPS com Dead Reckoning */}
        <canvas ref={carsCanvasRef} className="absolute inset-0 block pointer-events-none" />

        {!track && (
          <div className="absolute inset-0 flex items-center justify-center text-xs text-zinc-500">
            Aguardando geometria do circuito...
          </div>
        )}
      </div>
    </section>
  );
}
