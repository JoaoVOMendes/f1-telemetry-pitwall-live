import type { Weather } from "../types";

interface Props {
  weather: Weather | null;
}

export function WeatherWidget({ weather }: Props) {
  if (!weather) {
    return (
      <div className="flex items-center gap-2 px-2.5 py-1 rounded bg-[#10141d] border border-[#232b3b] text-[10px] text-zinc-500">
        <span className="animate-pulse">☁️</span>
        <span>clima indisponível</span>
      </div>
    );
  }

  const { air_c, track_c, humidity, rain, wind_speed, wind_direction, pressure } = weather;

  return (
    <div
      className="flex items-center gap-3 px-3 py-1 rounded-md bg-[#0f131a] border border-[#263143] shadow-sm select-none"
      title={
        pressure != null
          ? `Pressão atmosférica: ${pressure.toFixed(1)} hPa · Direção do vento: ${wind_direction ?? "—"}°`
          : undefined
      }
    >
      {/* Indicador de Chuva / Pista */}
      <div className="flex items-center gap-1.5">
        <span className="text-sm leading-none" role="img" aria-label="Condição">
          {rain ? "🌧️" : "☀️"}
        </span>
        <div className="flex flex-col">
          <span
            className={`text-[9px] font-black uppercase tracking-wider px-1 py-0.5 rounded leading-none ${
              rain ? "bg-cyan-500/20 text-cyan-400 border border-cyan-500/40" : "bg-emerald-500/20 text-emerald-400"
            }`}
          >
            {rain ? "PISTA MOLHADA" : "PISTA SECA"}
          </span>
        </div>
      </div>

      <div className="h-5 w-[1px] bg-zinc-800" />

      {/* Temperaturas: Pista e Ar */}
      <div className="flex items-center gap-2 text-[11px]">
        <div className="flex items-baseline gap-1" title="Temperatura da Pista">
          <span className="text-[10px] text-zinc-400 font-medium">PISTA:</span>
          <span className="font-bold text-amber-400 num">
            {track_c != null ? `${track_c.toFixed(1)}°C` : "—"}
          </span>
        </div>

        <div className="flex items-baseline gap-1" title="Temperatura do Ar">
          <span className="text-[10px] text-zinc-400 font-medium">AR:</span>
          <span className="font-bold text-zinc-200 num">
            {air_c != null ? `${air_c.toFixed(1)}°C` : "—"}
          </span>
        </div>
      </div>

      <div className="h-5 w-[1px] bg-zinc-800" />

      {/* Umidade e Vento */}
      <div className="flex items-center gap-2.5 text-[10px] text-zinc-300">
        <div className="flex items-center gap-1" title="Umidade Relativa">
          <span className="text-zinc-500">💧</span>
          <span className="font-semibold num">{humidity != null ? `${Math.round(humidity)}%` : "—"}</span>
        </div>

        {wind_speed != null && (
          <div className="flex items-center gap-1" title="Velocidade e direção do vento">
            <span className="text-zinc-500">💨</span>
            <span className="font-semibold num">{wind_speed.toFixed(1)} m/s</span>
            {wind_direction != null && (
              <span
                className="inline-block text-[9px] text-zinc-400 transform transition-transform"
                style={{ transform: `rotate(${wind_direction}deg)` }}
                title={`${wind_direction}°`}
              >
                ↑
              </span>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
