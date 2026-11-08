# Projeto: F1 Telemetry PitWall Live

Central de Telemetria, Live Timing e Estratégia de Corrida em Tempo Real para Fórmula 1, combinando **OpenF1 API**, **SignalR Live Stream Oficial**, **FastF1** (análise técnica e replay histórico) e um **Engenheiro de Corrida IA** (Gemini + TTS PT-BR).

---

## 1. Visão Geral da Arquitetura

O sistema funciona tanto **Ao Vivo** (durante Treinos Livres, Classificação, Sprint e Corrida) quanto em **Modo Replay / Simulador Histórico** (permitindo testar e assistir qualquer corrida passada como se estivesse acontecendo em tempo real).

```text
┌──────────────────────────────────────────────────────────────────────────────┐
│                     F1 PITWALL LIVE — FRONTEND (React + Tailwind)            │
│  ┌─────────────────────────┬──────────────────────────┬───────────────────┐  │
│  │ 🗺️ MAPA 2D DO CIRCUITO  │ 📊 LEADERBOARD AO VIVO   │ 🎧 ENGENHEIRO IA  │  │
│  │ - Posição GPS (X, Y, Z) │ - Gaps / Intervalos      │ - Alertas de Box  │  │
│  │ - Setores (Roxo/Verde)  │ - Composto & Idade Pneu  │ - Rádios Traduzid.│  │
│  │ - Zonas de DRS & Pit    │ - Pit Stops & Punições   │ - Voz Neural PTBR │  │
│  ├─────────────────────────┴──────────────────────────┴───────────────────┤  │
│  │ 📈 TELEMETRIA COMPARATIVA (Speed, RPM, Gear, Throttle, Brake, DRS)     │  │
│  └────────────────────────────────────────────────────────────────────────┘  │
└──────────────────────────────────────┬───────────────────────────────────────┘
                                       │ WebSockets (60fps / Low Latency)
                                       ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│                     BACKEND & ENGINE DE INGESTÃO (FastAPI)                   │
│  ┌─────────────────────────┬──────────────────────────┬───────────────────┐  │
│  │ 📡 CONECTOR AO VIVO     │ ⏪ MOTOR DE REPLAY       │ 🧠 AGENTE ESTRAT. │  │
│  │ - OpenF1 REST Polling   │ - FastF1 Cache Local     │ - Cálculo Undercut│  │
│  │ - F1 SignalR WebSocket  │ - Simulador de Clock     │ - Whisper + Gemini│  │
│  └─────────────────────────┴──────────────────────────┴───────────────────┘  │
└──────────────────────────────────────────────────────────────────────────────┘
```

---

## 2. Fontes de Dados e Estratégia Híbrida

Para garantir que o projeto funcione **24/7** (mesmo fora de finais de semana de GP) e tenha latência mínima durante as corridas:

1. **OpenF1 API (`https://api.openf1.org/v1/`) — Camada Principal Gratuita:**
   - `/car_data`: Velocidade, RPM, marcha, acelerador (`0-100%`), freio e status do DRS a ~3.7 Hz.
   - `/location`: Coordenadas `X, Y, Z` dos 20 carros na pista para renderização do mapa 2D ao vivo.
   - `/intervals` & `/position`: Gaps para o líder e para o carro da frente em tempo real.
   - `/stints` & `/pit`: Composto de pneu atual (`SOFT`, `MEDIUM`, `HARD`, `INTER`, `WET`), voltas de uso e tempo de parada.
   - `/team_radio`: Áudios `.mp3` oficiais dos pilotos e engenheiros assim que são transmitidos.
   - `/race_control` & `/weather`: Bandeiras amarelas, Safety Car, VSC, temperatura da pista e chuva.

2. **F1 Official SignalR Stream (`livetiming.formula1.com/signalr`) — Baixíssima Latência:**
   - Conexão via WebSocket para receber os pacotes brutos de cronometragem oficial com o mesmo delay da F1TV.

3. **FastF1 + Jolpica/Ergast — Replay, Telemetria Fina e Histórico:**
   - Permite selecionar qualquer GP (ex: *GP de São Paulo 2024* ou *Abu Dhabi 2021*) e dar **Play** para que o backend emita os pacotes no WebSocket exatamente como num GP ao vivo.
   - Essencial para desenvolvimento, testes de UI e análise pós-corrida.

---

## 3. Funcionalidades Diferenciais

### A. Mapa Interativo da Pista em Tempo Real
- Renderização em HTML5 Canvas / SVG do traçado oficial do circuito a partir das coordenadas de telemetria.
- Bolinhas identificadas com a cor da equipe e sigla do piloto (`VER`, `NOR`, `LEC`, `HAM`, `BOR`).
- Destaque visual quando o piloto abre a asa móvel (**DRS Ativo**) ou entra no Pit Lane.

### B. Telemetria "Ghost Car" (Head-to-Head)
- Seleção de 2 pilotos (ex: Verstappen vs Norris) para comparar em tempo real:
  - Gráfico sincronizado de **Velocidade (km/h)**, **Acelerador (%)**, **Freio**, **Marcha (1-8)** e **RPM**.
  - Delta de tempo contínuo ao longo da volta para ver exatamente em qual curva um piloto ganha ou perde tempo.

### C. Central de Estratégia & Janela de Pit Stop (Undercut Predictor)
- Monitoramento da degradação de pneus (ritmo médio das últimas 5 voltas).
- Cálculo automático da **Janela de Box**: mostra em qual posição o piloto voltaria à pista caso fizesse um pit stop naquele momento (considerando perda de tempo de pit lane normal vs Safety Car / VSC).

### D. Engenheiro de Corrida IA & Tradutor de Rádio Ao Vivo
- **Transcrição e Tradução Automática de Rádios:** Quando um novo áudio aparece no endpoint `/team_radio` da OpenF1, o sistema baixa o `.mp3`, transcreve em milissegundos com **Faster-Whisper**, traduz para português com **Gemini** e exibe na tela (com opção de dublagem neural via **Edge-TTS**).
- **Engenheiro Virtual no Chat/Voz:** O usuário pode perguntar *"Quem está virando mais rápido de pneu duro?"* ou *"Se chover em 5 voltas, quem leva vantagem?"* e o agente responde analisando a tabela ao vivo.

---

## 4. Stack Tecnológica Recomendada

| Camada | Tecnologia | Função no Projeto | Custo |
| :--- | :--- | :--- | :--- |
| **Frontend** | React 19 + Vite + Tailwind CSS | Dashboard estilo Pit Wall em modo escuro de alto contraste | Grátis |
| **Gráficos & Mapa** | HTML5 Canvas + Recharts / Lightweight Charts | Traçado 2D da pista a 60fps e curvas de telemetria sem engasgos | Grátis |
| **Backend & Stream** | Python (FastAPI + WebSockets + AsyncIO) | Ingestão assíncrona da OpenF1/SignalR e broadcast local | Grátis |
| **Dados F1** | `OpenF1 API` + `FastF1` | Telemetria ao vivo, posições GPS, pneus, rádios e replay histórico | Grátis |
| **Áudio & Rádios** | `faster-whisper` + `edge-tts` | Transcrição dos rádios em inglês e narração do engenheiro em PT-BR | Grátis |
| **Inteligência** | Gemini 2.5 Flash API (`google-genai`) | Análise estratégica de corrida, tradução de gírias de F1 e chat | Grátis / Tier Free |

---

## 5. Plano de Execução (Fases de Viabilização)

### Fase 1: Motor de Dados & Simulador de Replay (Backend FastAPI)
1. Criar o servidor FastAPI com cliente assíncrono (`httpx`) conectado à **OpenF1 API** (`/sessions`, `/drivers`, `/position`, `/intervals`, `/car_data`, `/location`).
2. Implementar o **Simulador de Replay (Mock/Historical Streamer)**: permite escolher qualquer sessão passada da OpenF1/FastF1 e transmitir via WebSocket local (`ws://localhost:8000/ws/live`) com controle de velocidade (`1x`, `2x`, `5x`). Isso viabiliza testar o app a qualquer hora do dia.

### Fase 2: Dashboard PitWall & Leaderboard (Frontend React)
1. Construir a **Timing Tower (Torre de Classificação)** com atualização em tempo real: Posição, Piloto, Equipe, Gap, Intervalo, Pneu atual (ícone S/M/H/I/W + voltas de uso), Última Volta e Setores (`S1`, `S2`, `S3` com cores roxo/verde/amarelo).
2. Adicionar barra superior de status da pista (Bandeira Verde/Amarela/Vermelha, Safety Car, Temperatura da Pista/Ar, Umidade e Contagem de Voltas).

### Fase 3: Mapa do Circuito 2D & Gráficos de Telemetria
1. Criar o componente `TrackMapCanvas.tsx` que desenha o circuito usando os pontos `X, Y` da sessão e interpola suavemente o movimento dos 20 carros na pista.
2. Criar o painel `TelemetryComparison.tsx` para comparar Velocidade, Acelerador, Freio, Marcha e DRS entre dois pilotos selecionados.

### Fase 4: Rádios Traduzidos & Engenheiro de Corrida IA
1. Criar o pipeline automático para monitorar `/team_radio`, transcrever o áudio original com `faster-whisper` e traduzir o contexto técnico com **Gemini**.
2. Integrar o painel do **Engenheiro de Corrida IA** com alertas vocais opcionais em português (`edge-tts`) para eventos críticos (Safety Car, Pit Stop de líderes, volta mais rápida e chuva).

### Fase 8: DeepFilterNet 48kHz, FastF1 SignalR e Spatial Alignment
1. **DeepFilterNet (48kHz Full-Band)**: Processamento e supressão acústica e neural do ruído de motor V6 (<260Hz) e turbo hiss (>7.5kHz) antes do Whisper (`denoiser.py`).
2. **FastF1 SignalR Live Client**: Ingestão de telemetria ao vivo oficial direto de `livetiming.formula1.com/signalrcore` (`fastf1_signalr.py`) com descompressão zlib de `Position.z` e `CarData.z`.
3. **Spatial Telemetry Alignment**: Alinhamento métrico corner-by-corner por distância (metros) com marcadores de curva (`T1`, `T2`...), Delta Speed e Delta Time no uPlot.
