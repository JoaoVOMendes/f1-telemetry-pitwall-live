import { useEffect, useMemo, useRef, useState } from "react";
import type { CarPos, Driver, PositionTimelineFrame, RaceControlEvent, Track } from "../types";

interface Props {
  track: Track | null;
  cars: CarPos[];
  carsT?: number;
  roster: Driver[];
  timeline?: PositionTimelineFrame[];
  t?: number;
  playing?: boolean;
  rate?: number;
  raceControl?: RaceControlEvent[];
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

interface CarSample {
  t: number; // tempo da simulação (s)
  p: number; // progresso [0, 1)
  drs: number;
  pit: 0 | 1;
}

interface CarState {
  history: CarSample[];
  currentP: number;
  drs: number;
  pit: 0 | 1;
}

export function TrackMap({
  track,
  cars,
  carsT = 0,
  roster,
  t = 0,
  playing = false,
  rate = 1,
  raceControl = [],
}: Props) {
  const [showTurns, setShowTurns] = useState(true);
  const [showDrsZones, setShowDrsZones] = useState(true);
  const [size, setSize] = useState<{ w: number; h: number }>({ w: 0, h: 0 });

  const trackCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const carsCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const containerRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;
    const updateSize = () => {
      const w = container.clientWidth;
      const h = container.clientHeight;
      if (w > 0 && h > 0) {
        setSize((prev) => (prev.w === w && prev.h === h ? prev : { w, h }));
      }
    };
    updateSize();
    const ro = new ResizeObserver(updateSize);
    ro.observe(container);
    return () => ro.disconnect();
  }, []);

  const cum = useMemo(() => (track ? cumulative(track.xy) : []), [track]);
  const byNumber = useMemo(() => new Map(roster.map((d) => [d.number, d])), [roster]);

  // Pré-calcula os limites da pista uma única vez (elimina alocações repetidas de array)
  const bounds = useMemo(() => {
    if (!track || !track.xy || track.xy.length === 0) return null;
    let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
    for (let i = 0; i < track.xy.length; i++) {
      const x = track.xy[i][0];
      const y = track.xy[i][1];
      if (x < minX) minX = x;
      if (x > maxX) maxX = x;
      if (y < minY) minY = y;
      if (y > maxY) maxY = y;
    }
    return { minX, maxX, minY, maxY };
  }, [track]);

  // Setores em bandeira amarela
  const yellowSectors = useMemo(() => {
    const yellows = new Set<number>();
    for (const ev of raceControl.slice(0, 5)) {
      if (ev.flag === "YELLOW" || ev.flag === "DOUBLE YELLOW") {
        if (ev.sector !== undefined && ev.sector !== null) {
          yellows.add(ev.sector);
        }
      }
    }
    return yellows;
  }, [raceControl]);

  // Buffer de histórico de amostras por carro para interpolação contínua a 60 FPS
  const carsMapRef = useRef<Map<number, CarState>>(new Map());
  const latestSampleTRef = useRef<number>(0);

  // Estado do relógio de renderização monotônico (Phase-Locked Loop suave a 60 FPS)
  const renderClockRef = useRef<{
    renderT: number;
    lastFrameNow: number;
    playing: boolean;
    rate: number;
    initialized: boolean;
  }>({
    renderT: 0,
    lastFrameNow: performance.now(),
    playing,
    rate,
    initialized: false,
  });

  useEffect(() => {
    renderClockRef.current.playing = playing;
    renderClockRef.current.rate = rate;
  }, [playing, rate]);

  // Recebe SOMENTE pacotes de posições reais do WebSocket e alimenta o buffer de interpolação
  useEffect(() => {
    if (!cars || cars.length === 0) return;
    const map = carsMapRef.current;
    const sampleT = carsT > 0 ? carsT : t;
    const prevSampleT = latestSampleTRef.current;
    latestSampleTRef.current = sampleT;

    // Se houve seek ou primeiro pacote, ressincroniza o relógio de renderização
    if (!renderClockRef.current.initialized || Math.abs(sampleT - prevSampleT) > 1.5) {
      renderClockRef.current.renderT = sampleT;
      renderClockRef.current.lastFrameNow = performance.now();
      renderClockRef.current.initialized = true;
    }

    for (let i = 0; i < cars.length; i++) {
      const car = cars[i];
      let entry = map.get(car.n);
      if (!entry) {
        entry = {
          history: [{ t: sampleT, p: car.p, drs: car.drs, pit: car.pit }],
          currentP: car.p,
          drs: car.drs,
          pit: car.pit,
        };
        map.set(car.n, entry);
      } else {
        const h = entry.history;
        const last = h[h.length - 1];
        // Se houve salto brusco no tempo da sessão (seek), reinicia o histórico
        if (last && Math.abs(sampleT - last.t) > 1.5) {
          h.length = 0;
        }
        // Insere apenas amostras de posição novas (evita duplicatas de re-render)
        if (!last || sampleT > last.t + 0.005) {
          h.push({ t: sampleT, p: car.p, drs: car.drs, pit: car.pit });
          if (h.length > 12) h.shift();
        } else if (Math.abs(sampleT - last.t) <= 0.005) {
          last.p = car.p;
          last.drs = car.drs;
          last.pit = car.pit;
        }
        entry.drs = car.drs;
        entry.pit = car.pit;
      }
    }
    // Importante: depende EXCLUSIVAMENTE de [cars, carsT] para que mensagens de clock/timing/weather
    // não injetem amostras falsas com mesmo `p` e `t` diferente no buffer de interpolação!
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cars, carsT]);

  // Desenha a pista estática em cache no canvas de fundo (trackCanvas)
  useEffect(() => {
    const container = containerRef.current;
    const trackCanvas = trackCanvasRef.current;
    const carsCanvas = carsCanvasRef.current;
    if (!container || !trackCanvas || !carsCanvas || !track || !bounds) return;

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

    const pad = 36;
    const { minX, maxX, minY, maxY } = bounds;
    const scale = Math.min((w - pad * 2) / (maxX - minX || 1), (h - pad * 2) / (maxY - minY || 1));
    const ox = (w - (maxX - minX) * scale) / 2 - minX * scale;
    const oy = (h - (maxY - minY) * scale) / 2 - minY * scale;
    const tx = (x: number) => x * scale + ox;
    const ty = (y: number) => h - (y * scale + oy);

    // Asfalto principal
    ctx.lineJoin = "round";
    ctx.lineCap = "round";
    ctx.beginPath();
    for (let i = 0; i < track.xy.length; i++) {
      const [x, y] = track.xy[i];
      if (i === 0) ctx.moveTo(tx(x), ty(y));
      else ctx.lineTo(tx(x), ty(y));
    }
    ctx.closePath();
    ctx.strokeStyle = "#242d3d";
    ctx.lineWidth = 15;
    ctx.stroke();

    // Faixa interna escura do asfalto
    ctx.strokeStyle = "#121824";
    ctx.lineWidth = 9;
    ctx.stroke();

    // Setores com bandeira amarela
    const totalPts = track.xy.length;
    const split1Idx = Math.floor(totalPts * ((track.splits_m?.[0] ?? 1893) / track.length_m));
    const split2Idx = Math.floor(totalPts * ((track.splits_m?.[1] ?? 3364) / track.length_m));

    const sectors = [
      { id: 1, start: 0, end: split1Idx },
      { id: 2, start: split1Idx, end: split2Idx },
      { id: 3, start: split2Idx, end: totalPts },
    ];

    sectors.forEach((sec) => {
      if (yellowSectors.has(sec.id)) {
        ctx.beginPath();
        for (let i = sec.start; i <= sec.end; i++) {
          const pt = track.xy[i % totalPts];
          if (i === sec.start) ctx.moveTo(tx(pt[0]), ty(pt[1]));
          else ctx.lineTo(tx(pt[0]), ty(pt[1]));
        }
        ctx.strokeStyle = "rgba(234, 179, 8, 0.75)";
        ctx.lineWidth = 13;
        ctx.stroke();
      }
    });

    // Zonas de DRS
    if (showDrsZones && track.drs_zones && track.drs_zones.length > 0) {
      track.drs_zones.forEach((zone: any) => {
        const startP = zone.start_p !== undefined ? zone.start_p : Array.isArray(zone) ? zone[0] : undefined;
        const endP = zone.end_p !== undefined ? zone.end_p : Array.isArray(zone) ? zone[1] : undefined;
        if (startP === undefined || endP === undefined) return;

        ctx.save();
        ctx.beginPath();
        const steps = 40;
        let delta = endP - startP;
        if (delta < 0) delta += 1.0;

        for (let i = 0; i <= steps; i++) {
          const currP = (startP + (i / steps) * delta) % 1.0;
          const [px, py] = at(currP, track.xy, cum);
          if (i === 0) ctx.moveTo(tx(px), ty(py));
          else ctx.lineTo(tx(px), ty(py));
        }

        ctx.strokeStyle = "#10b981";
        ctx.lineWidth = 4;
        ctx.setLineDash([6, 4]);
        ctx.stroke();
        ctx.restore();
      });
    }

    // Splits de setor
    for (const split of track.splits_m ?? []) {
      const p = split / track.length_m;
      const [x, y] = at(p, track.xy, cum);
      ctx.beginPath();
      ctx.arc(tx(x), ty(y), 4, 0, Math.PI * 2);
      ctx.fillStyle = "#38bdf8";
      ctx.fill();
    }

    // Curvas oficiais numeradas
    if (showTurns && track.turns && track.turns.length > 0) {
      track.turns.forEach((turn) => {
        const [x, y] = turn.x !== undefined && turn.y !== undefined
          ? [turn.x, turn.y]
          : at(turn.p, track.xy, cum);
        const [cx, cy] = [tx(x), ty(y)];

        ctx.beginPath();
        ctx.arc(cx, cy, 7.5, 0, Math.PI * 2);
        ctx.fillStyle = "#0c131f";
        ctx.fill();
        ctx.lineWidth = 1.5;
        ctx.strokeStyle = "#38bdf8";
        ctx.stroke();

        ctx.fillStyle = "#38bdf8";
        ctx.font = "bold 7px monospace";
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillText(`T${turn.n}`, cx, cy + 0.5);
      });
    }

    // Linha de chegada
    const [sx, sy] = at(0, track.xy, cum);
    ctx.beginPath();
    ctx.moveTo(tx(sx) - 7, ty(sy) - 7);
    ctx.lineTo(tx(sx) + 7, ty(sy) + 7);
    ctx.strokeStyle = "#e6edf3";
    ctx.lineWidth = 3;
    ctx.stroke();
  }, [track, cum, bounds, showTurns, showDrsZones, yellowSectors, size]);

  // Render loop contínuo a 60 FPS com interpolação de alta fidelidade
  useEffect(() => {
    let animId: number;

    const render = (now: number) => {
      const container = containerRef.current;
      const carsCanvas = carsCanvasRef.current;
      if (!container || !carsCanvas || !track || !bounds || cum.length === 0) {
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

      const pad = 36;
      const { minX, maxX, minY, maxY } = bounds;
      const scale = Math.min((w - pad * 2) / (maxX - minX || 1), (h - pad * 2) / (maxY - minY || 1));
      const ox = (w - (maxX - minX) * scale) / 2 - minX * scale;
      const oy = (h - (maxY - minY) * scale) / 2 - minY * scale;
      const tx = (x: number) => x * scale + ox;
      const ty = (y: number) => h - (y * scale + oy);

      // Tempo da simulação fluido e estritamente monotônico a 60 FPS via Phase-Locked Loop (PLL)
      const rc = renderClockRef.current;
      const frameDt = Math.max(0, Math.min(0.1, (now - rc.lastFrameNow) / 1000));
      rc.lastFrameNow = now;

      const latestSampleT = latestSampleTRef.current;
      if (rc.playing && latestSampleT > 0) {
        // Mantém renderT ~220ms atrás da amostra mais recente para interpolar sempre entre [s0, s1] reais
        const targetBuffer = 0.22 * rc.rate;
        const targetT = latestSampleT - targetBuffer;
        const err = targetT - rc.renderT;

        if (Math.abs(err) > 1.5) {
          // Ressincronização imediata em caso de seek
          rc.renderT = targetT;
        } else {
          // Ajuste proporcional suave da velocidade (PLL entre 0.85x e 1.15x da taxa nominal)
          const pllFactor = Math.max(0.85, Math.min(1.15, 1.0 + err * 1.5));
          const nextT = rc.renderT + frameDt * rc.rate * pllFactor;
          // Nunca ultrapassa a amostra mais recente para não congelar esperando pacote futuro
          rc.renderT = Math.min(latestSampleT, Math.max(rc.renderT, nextT));
        }
      } else if (!rc.playing && latestSampleT > 0) {
        rc.renderT = latestSampleT;
      }

      const renderT = rc.renderT;

      const carsMap = carsMapRef.current;
      for (const [driverNum, state] of carsMap.entries()) {
        const hist = state.history;
        if (hist.length === 0) continue;

        let p = hist[hist.length - 1].p;
        let drs = state.drs;
        let pit = state.pit;

        if (hist.length === 1 || !rc.playing) {
          p = hist[hist.length - 1].p;
        } else if (renderT <= hist[0].t) {
          p = hist[0].p;
          drs = hist[0].drs;
          pit = hist[0].pit;
        } else if (renderT >= hist[hist.length - 1].t) {
          // Extrapolação suave caso o pacote de rede atrase alguns milissegundos
          const s1 = hist[hist.length - 2] || hist[0];
          const s2 = hist[hist.length - 1];
          const dt = Math.max(0.01, s2.t - s1.t);
          let dp = s2.p - s1.p;
          if (dp > 0.5) dp -= 1.0;
          else if (dp < -0.5) dp += 1.0;
          const speed = Math.max(0, Math.min(0.035, dp / dt));
          const extraT = Math.min(1.5, renderT - s2.t);
          p = (((s2.p + speed * extraT) % 1.0) + 1.0) % 1.0;
          drs = s2.drs;
          pit = s2.pit;
        } else {
          // Interpolação linear exata entre os dois pontos que cercam renderT
          let idx = 0;
          for (let i = 0; i < hist.length - 1; i++) {
            if (renderT >= hist[i].t && renderT <= hist[i + 1].t) {
              idx = i;
              break;
            }
          }
          const s0 = hist[idx];
          const s1 = hist[idx + 1];
          const dt = s1.t - s0.t || 0.001;
          const alpha = Math.max(0, Math.min(1, (renderT - s0.t) / dt));
          let dp = s1.p - s0.p;
          if (dp > 0.5) dp -= 1.0;
          else if (dp < -0.5) dp += 1.0;
          p = (((s0.p + alpha * dp) % 1.0) + 1.0) % 1.0;
          drs = alpha > 0.5 ? s1.drs : s0.drs;
          pit = alpha > 0.5 ? s1.pit : s0.pit;
        }

        state.currentP = p;

        const [x, y] = at(p, track.xy, cum);
        const driver = byNumber.get(driverNum);
        const px = tx(x);
        const py = ty(y);

        // Halo de DRS ativo
        const hasDrs = drs === 10 || drs === 12 || drs === 14;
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

        // Círculo base do carro
        ctx.beginPath();
        ctx.arc(px, py, 7.5, 0, Math.PI * 2);
        ctx.fillStyle = driver?.color ?? "#8b98a9";
        ctx.fill();
        ctx.lineWidth = 2;
        ctx.strokeStyle = "#0b0e14";
        ctx.stroke();

        // Código de 3 letras do piloto
        if (driver?.code) {
          ctx.fillStyle = "#ffffff";
          ctx.font = "bold 7px sans-serif";
          ctx.textAlign = "center";
          ctx.textBaseline = "middle";
          ctx.fillText(driver.code, px, py);
        }

        // Indicador de Pit Lane
        if (pit === 1) {
          ctx.beginPath();
          ctx.arc(px, py, 10.5, 0, Math.PI * 2);
          ctx.strokeStyle = "#ffd166";
          ctx.lineWidth = 2;
          ctx.stroke();
        }
      }

      animId = requestAnimationFrame(render);
    };

    animId = requestAnimationFrame(render);
    return () => cancelAnimationFrame(animId);
  }, [track, cum, bounds, byNumber]);

  return (
    <section className="panel relative flex min-h-0 flex-col" style={{ gridArea: "map" }}>
      <div className="flex items-center justify-between px-3 py-1.5 z-10 border-b border-zinc-800/60">
        <div className="flex items-center gap-2">
          <h2 className="text-xs font-semibold" style={{ color: "var(--color-muted)" }}>
            MAPA 2D ({track?.circuit?.toUpperCase() || "CARREGANDO..."})
          </h2>
          <span className="text-[10px]" style={{ color: "var(--color-dim)" }}>
            {track ? `${(track.length_m / 1000).toFixed(3)} km • 60 FPS` : "sem traçado"}
          </span>
        </div>

        {/* Toggles de Camadas (Curvas Oficiais e Zonas DRS) */}
        <div className="flex items-center gap-2">
          <button
            onClick={() => setShowTurns(!showTurns)}
            className={`text-[9px] px-1.5 py-0.5 rounded font-mono font-bold transition-colors ${
              showTurns
                ? "bg-sky-950 text-sky-300 border border-sky-800"
                : "bg-zinc-800 text-zinc-500 hover:text-zinc-300"
            }`}
            title="Alternar marcadores das curvas oficiais (T1 a T17)"
          >
            CURVAS {showTurns ? "ON" : "OFF"}
          </button>
          <button
            onClick={() => setShowDrsZones(!showDrsZones)}
            className={`text-[9px] px-1.5 py-0.5 rounded font-mono font-bold transition-colors ${
              showDrsZones
                ? "bg-emerald-950 text-emerald-300 border border-emerald-800"
                : "bg-zinc-800 text-zinc-500 hover:text-zinc-300"
            }`}
            title="Alternar zonas de ativação de asa móvel (DRS)"
          >
            DRS {showDrsZones ? "ON" : "OFF"}
          </button>
        </div>
      </div>

      <div ref={containerRef} className="relative min-h-0 flex-1 w-full h-full">
        {/* Canvas de fundo: Traçado estático desenhado em cache */}
        <canvas ref={trackCanvasRef} className="absolute inset-0 block pointer-events-none" />
        {/* Canvas de frente: 20 carros interpolados a 60 FPS limpos */}
        <canvas ref={carsCanvasRef} className="absolute inset-0 block pointer-events-none" />

        {/* Notificação Flutuante de Bandeira Amarela em Setor */}
        {yellowSectors.size > 0 && (
          <div className="absolute top-2 left-2 bg-yellow-500/90 text-black px-2 py-0.5 rounded text-[10px] font-mono font-bold shadow animate-pulse pointer-events-none">
            ⚠️ BANDEIRA AMARELA NO SETOR {Array.from(yellowSectors).join(", ")}
          </div>
        )}

        {!track && (
          <div className="absolute inset-0 flex items-center justify-center text-xs text-zinc-500">
            Aguardando geometria do circuito...
          </div>
        )}
      </div>
    </section>
  );
}
