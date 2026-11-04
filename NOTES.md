# Projeto: F1 Telemetry PitWall Live

Central de Telemetria, Live Timing e Estratégia de Corrida em Tempo Real para Fórmula 1, combinando **OpenF1 API** (Tier A), **Jolpica + GeoJSON** (Tier B), **SignalR/FastF1** (opcionais) e um **Engenheiro de Corrida IA** (Gemini + TTS PT-BR).

> **Versão 1.1 · 2026-11-03.** Este documento é a **visão geral e a arquitetura de alto nível**.
> Detalhes vivem em um único lugar cada: plano e decisões em [`PLANO_E_DECISOES.md`](PLANO_E_DECISOES.md),
> contratos e código em [`ARQUITETURA_TECNICA.md`](ARQUITETURA_TECNICA.md), fontes e fidelidade em
> [`VIABILIDADE_E_FIDELIDADE.md`](VIABILIDADE_E_FIDELIDADE.md).

---

## 1. Visão Geral da Arquitetura

O sistema funciona tanto **Ao Vivo** (Treinos, Classificação, Sprint e Corrida) quanto em **Modo Replay / Simulador Histórico** (qualquer sessão, de 1950 até hoje). Live e replay compartilham o mesmo contrato de dados — muda apenas a implementação do relógio.

```text
┌──────────────────────────────────────────────────────────────────────────────┐
│                     F1 PITWALL LIVE — FRONTEND (React + Tailwind)            │
│  ┌─────────────────────────┬──────────────────────────┬───────────────────┐  │
│  │ 🗺️ MAPA 2D DO CIRCUITO  │ 📊 LEADERBOARD AO VIVO   │ 🎧 ENGENHEIRO IA  │  │
│  │ - Interpolação por arco │ - Gaps / Intervalos      │ - Alertas de Box  │  │
│  │ - Setores (Tier A)      │ - Composto & Idade Pneu  │ - Rádios Traduzid.│  │
│  │ - Zonas de DRS & Pit    │ - Pit Stops & Punições   │ - Voz (opcional)  │  │
│  ├─────────────────────────┴──────────────────────────┴───────────────────┤  │
│  │ 📈 TELEMETRIA COMPARATIVA (Speed, RPM, Gear, Throttle, Brake, DRS)     │  │
│  │    uPlot em canvas · janela sob demanda · 60 fps via requestAnimationFrame│
│  └────────────────────────────────────────────────────────────────────────┘  │
└──────────────────────────────────────┬───────────────────────────────────────┘
                                       │ WebSocket
                                       │ 10 Hz posição · telemetria sob demanda
                                       ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│                     BACKEND & ENGINE DE INGESTÃO (FastAPI)                   │
│  ┌─────────────────────────┬──────────────────────────┬───────────────────┐  │
│  │ 📡 CONECTOR AO VIVO     │ ⏪ MOTOR DE REPLAY       │ 🧠 AGENTE ESTRAT. │  │
│  │ - OpenF1 REST Polling   │ - Clock: play/pause/seek │ - Cálculo Undercut│  │
│  │ - Poller agregado       │ - Tier A: OpenF1         │ - Whisper + Gemini│  │
│  │ - Orçamento de req/s    │ - Tier B: Jolpica        │ - Fila assíncrona │  │
│  └─────────────────────────┴──────────────────────────┴───────────────────┘  │
│  ┌────────────────────────────────────────────────────────────────────────┐  │
│  │ 🕐 SESSION CLOCK + ÍNDICE TEMPORAL — a peça que unifica live e replay  │  │
│  └────────────────────────────────────────────────────────────────────────┘  │
└──────────────────────────────────────────────────────────────────────────────┘
```

---

## 2. Fontes de Dados e Estratégia Híbrida

O projeto funciona **24/7** (mesmo fora de fim de semana de GP) e cobre **todo o histórico** da F1, combinando duas fontes gratuitas em dois níveis de fidelidade declarados.

### Tier A — OpenF1 (`https://api.openf1.org/v1/`) · 2023 → hoje

Validado em 2026-11-03: 619 sessões, telemetria a **5,6 Hz**.

- `/car_data`: velocidade, RPM, marcha, acelerador, freio e DRS
- `/location`: coordenadas `X, Y, Z` dos carros para o mapa 2D
- `/intervals` e `/position`: gaps para o líder e para o carro da frente
- `/stints` e `/pit`: composto, idade do pneu e tempo de parada
- `/team_radio`: áudios `.mp3` oficiais dos rádios de equipe (CDN pública)
- `/race_control` e `/weather`: bandeiras, Safety Car, VSC, temperatura e chuva
- `/laps`: tempos de volta e setores **após** o fechamento da volta

> Duas restrições da API descobertas na prática: **`?limit=` não existe** (retorna 404) e
> **`session_key=latest` é inválido** (retorna 422). Paginação é feita por `date>=` / `date<=`.

### Tier B — Jolpica + GeoJSON · 1950 → 2022

- **Jolpica** (`api.jolpi.ca/ergast`): resultados, tempos de volta e pit stops de toda a história
- **`bacinger/f1-circuits`**: geometria real de 40 circuitos em GeoJSON (MIT)

O mapa é reconstruído convertendo fração de volta em distância de arco sobre essa geometria, modulada por um **perfil de velocidade de referência** extraído de uma sessão OpenF1 no mesmo circuito.

### Opcionais

- **SignalR oficial** (`livetiming.formula1.com`): baixíssima latência, mas exige assinatura F1TV, não é documentado e pode quebrar sem aviso. **Fora do caminho crítico.**
- **FastF1**: desde a v3.9.0 exige assinatura F1TV. Só faz sentido para replay pré-2023.

---

## 3. Funcionalidades Diferenciais

### A. Mapa Interativo da Pista em Tempo Real
- Renderização em HTML5 Canvas sobre o traçado oficial, com interpolação por **progresso de arco** — o carro nunca sai da pista e o ruído de GPS desaparece.
- Bolinhas com a cor da equipe e sigla do piloto (`VER`, `NOR`, `LEC`, `HAM`, `BOR`).
- Destaque visual quando o piloto abre o DRS ou entra no Pit Lane.

### B. Telemetria "Ghost Car" (Head-to-Head)
- Seleção de 2 pilotos para comparar **Velocidade, Acelerador, Freio, Marcha e RPM**.
- Delta de tempo contínuo ao longo da volta, mostrando onde um ganha ou perde.
- Gráficos em canvas (uPlot) com decimação LTTB — janelas longas sem perda visual.

### C. Central de Estratégia & Janela de Pit Stop (Undercut Predictor)
- Monitoramento da degradação de pneus (ritmo médio das últimas 5 voltas).
- Cálculo da **Janela de Box**: posição de retorno considerando perda de pit lane normal vs Safety Car / VSC.
- A UI **mostra as premissas** (perda estimada, degradação, confiança) — nunca um número solto.

### D. Engenheiro de Corrida IA & Tradutor de Rádio Ao Vivo
- **Transcrição e Tradução de Rádios:** ao surgir um áudio em `/team_radio`, o sistema baixa o `.mp3`, transcreve com **faster-whisper** (`distil-small.en`, 1,5–2,5 s em CPU), filtra alucinações com portões de qualidade, traduz para PT-BR com **Gemini 2.5 Flash** e exibe na tela. Dublagem por voz é opcional e fica fora do MVP.
- **Engenheiro Virtual no Chat:** responde perguntas como *"Quem está virando mais rápido de pneu duro?"* analisando a tabela ao vivo.

---

## 4. Stack Tecnológica

| Camada | Tecnologia | Função no Projeto | Custo |
| :--- | :--- | :--- | :--- |
| **Frontend** | React + Vite + Tailwind CSS | Dashboard estilo Pit Wall em modo escuro de alto contraste | Grátis |
| **Gráficos & Mapa** | HTML5 Canvas + **uPlot** | Traçado 2D a 60 fps e curvas de telemetria sem engasgos | Grátis |
| **Backend & Stream** | Python 3.12 · FastAPI + WebSockets + AsyncIO | Ingestão assíncrona e broadcast local a 10 Hz | Grátis |
| **Dados Tier A** | **OpenF1 API** | Telemetria ao vivo, GPS, pneus e rádios (2023+) | Grátis |
| **Dados Tier B** | **Jolpica** + **GeoJSON** | Histórico completo e geometria dos circuitos | Grátis |
| **Áudio & Rádios** | `faster-whisper` | Transcrição dos rádios em inglês | Grátis |
| **Inteligência** | Gemini 2.5 Flash (`google-genai`) | Tradução de gírias de F1, análise estratégica e chat | Grátis / Tier Free |
| **Voz** *(fora do MVP)* | **Piper** (local) | Narração do engenheiro em PT-BR | Grátis |

---

## 5. Plano de Execução

O plano detalhado — com fases, critérios de pronto, experimentos de validação e decisões pendentes — vive em **[`PLANO_E_DECISOES.md`](PLANO_E_DECISOES.md)**.

Em resumo, são **7 fases + 1 spike**, ordenadas por risco:

| Fase | Entrega |
| :-- | :--- |
| 0 | Contrato de dados, `Clock`, `TimeSeries`, fixture gravada |
| 1 | Adapters de replay (OpenF1 Tier A / Jolpica Tier B) + CLI |
| 2 | Timing Tower + status bar + `fidelity` |
| 3 | Track Builder (GeoJSON + Procrustes), mapa 2D, comparativo |
| 4 | Ingestão ao vivo OpenF1 |
| 5 | Pipeline de rádio (sem voz) |
| 6 | Estratégia + Engenheiro IA |
| — | SignalR (spike descartável) |

A **Fase 0 não existia** no plano original. Ela é a razão de o resto não precisar de refatoração: sem contrato congelado, live e replay viram dois códigos divergentes.

---

## 6. Convenções e Limites

- **Live e replay são o mesmo código.** Troca-se apenas a implementação do `Clock`.
- **Fidelidade declarada.** Toda sessão carrega `fidelity.tier` (A ou B). A UI nunca finge que o Tier B tem GPS, compostos ou rádio.
- **Degradação explícita.** Dados ausentes aparecem como `—` com o motivo, nunca inventados.
- **Nada bloqueia o broadcast.** Áudio, LLM e download vivem em workers separados, com fila.
- **Persistência desde o início.** Buffer quente em RAM + Parquet em disco.
- **Uso pessoal e local.** Sem deploy público e sem redistribuição de áudio de rádio (conteúdo da F1).
