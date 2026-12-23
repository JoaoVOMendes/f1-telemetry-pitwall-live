import { useSyncExternalStore } from "react";
import type { Status } from "./ws/useSession";

export type Lang = "pt-BR" | "en";

const STORAGE_KEY = "pitwall_lang";

function detectInitialLang(): Lang {
  if (typeof window !== "undefined") {
    try {
      const saved = window.localStorage.getItem(STORAGE_KEY);
      if (saved === "en" || saved === "pt-BR") return saved;
    } catch {
      // Ignore storage access failures
    }
  }
  return "pt-BR";
}

let currentLang: Lang = detectInitialLang();
const listeners = new Set<() => void>();

function syncDocLang(lang: Lang) {
  if (typeof document !== "undefined") {
    document.documentElement.lang = lang;
  }
}

syncDocLang(currentLang);

export function setLang(next: Lang) {
  if (next === currentLang) return;
  currentLang = next;
  syncDocLang(next);
  if (typeof window !== "undefined") {
    try {
      window.localStorage.setItem(STORAGE_KEY, next);
    } catch {
      // Ignore storage access failures
    }
  }
  for (const listener of listeners) {
    listener();
  }
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

function getSnapshot(): Lang {
  return currentLang;
}

const MESSAGES = {
  "pt-BR": {
    loadingSession: "carregando sessão…",
    drivers: "pilotos",
    switchGp: "Trocar GP",
    switchGpTitle: "Selecionar corrida ou replay",
    timeLabel: "TEMPO",
    speedLabel: "VELOCIDADE",
    stateLabel: "ESTADO",
    sectorsLabel: "SETORES",
    telemetryLabel: "telemetria",
    radioLabel: "rádio",
    yes: "sim",
    no: "não",
    langToggleTitle: "Switch interface language to English",
    play: "Reproduzir",
    pause: "Pausar",
    playShortcut: "Reproduzir (espaço)",
    pauseShortcut: "Pausar (espaço)",
    sessionPosition: "Posição na sessão",
    leader: "LÍDER",
    cars: "carros",
    colDriver: "PILOTO",
    colTyre: "PNEU",
    colSectors: "V",
    colLast: "ÚLT",
    awaitingTiming: "aguardando dados da torre…",
    compareDriverPrefix: "Clique para comparar telemetria",
    flagGreen: "🟢 BANDEIRA VERDE",
    flagRed: "🔴 BANDEIRA VERMELHA",
    flagSc: "🚗 SAFETY CAR",
    flagVsc: "🟡 VSC ATIVO",
    flagYellow: "🟡 BANDEIRA AMARELA",
    trackTag: "[PISTA]",
    trackClear: "Pista limpa · Nenhum incidente registrado",
    fiaDecisions: "📋 DETERMINAÇÕES FIA",
    fiaDecisionsTitle: "Abrir janela suspensa com o histórico de determinações e punições da FIA",
    fiaModalTitle: "FIA Race Control · Mensagens Oficiais",
    fiaModalEmpty: "Nenhuma mensagem registrada pela direção de prova nesta sessão.",
    sectorWord: "Setor",
    close: "Fechar",
    status: {
      conectando: "CONECTANDO",
      conectado: "CONECTADO",
      reconectando: "RECONECTANDO",
      offline: "OFFLINE",
    } as Record<Status, string>,
  },
  en: {
    loadingSession: "loading session…",
    drivers: "drivers",
    switchGp: "Switch GP",
    switchGpTitle: "Select race or replay",
    timeLabel: "TIME",
    speedLabel: "SPEED",
    stateLabel: "STATE",
    sectorsLabel: "SECTORS",
    telemetryLabel: "telemetry",
    radioLabel: "radio",
    yes: "yes",
    no: "no",
    langToggleTitle: "Mudar idioma da interface para Português (PT-BR)",
    play: "Play",
    pause: "Pause",
    playShortcut: "Play (space)",
    pauseShortcut: "Pause (space)",
    sessionPosition: "Session position",
    leader: "LEADER",
    cars: "cars",
    colDriver: "DRIVER",
    colTyre: "TYRE",
    colSectors: "S",
    colLast: "LAST",
    awaitingTiming: "awaiting timing tower data…",
    compareDriverPrefix: "Click to compare telemetry",
    flagGreen: "🟢 GREEN FLAG",
    flagRed: "🔴 RED FLAG",
    flagSc: "🚗 SAFETY CAR",
    flagVsc: "🟡 VSC ACTIVE",
    flagYellow: "🟡 YELLOW FLAG",
    trackTag: "[TRACK]",
    trackClear: "Track clear · No incidents reported",
    fiaDecisions: "📋 FIA STEWARDS",
    fiaDecisionsTitle: "Open FIA race control and stewards decisions history",
    fiaModalTitle: "FIA Race Control · Official Messages",
    fiaModalEmpty: "No race control messages recorded in this session.",
    sectorWord: "Sector",
    close: "Close",
    status: {
      conectando: "CONNECTING",
      conectado: "CONNECTED",
      reconectando: "RECONNECTING",
      offline: "OFFLINE",
    } as Record<Status, string>,
  },
} as const;

export function useI18n() {
  const lang = useSyncExternalStore(subscribe, getSnapshot, getSnapshot);
  return {
    lang,
    setLang,
    m: MESSAGES[lang],
  };
}
