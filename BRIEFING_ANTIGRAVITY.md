# BRIEFING DE PROJETO: F1 TELEMETRY PITWALL LIVE
*Gerado automaticamente pelo IdeaForge para desenvolvimento no Antigravity*

---

## 🎯 1. Visão Geral
Dashboard interativo de Telemetria, Live Timing e Estratégia de Corrida em Tempo Real para Fórmula 1 (estilo Pit Wall de equipe), integrando OpenF1 API, F1 Live Timing SignalR, FastF1 (modo replay histórico 24/7) e Engenheiro de Corrida com IA (tradução de rádios de equipe ao vivo e análise de estratégia em PT-BR).

- **Estágio:** Fase 8 em Desenvolvimento
- **Viabilidade Calculada:** 10/10
- **Diretório de Trabalho no disco E:** `E:\IdeaForge\projects\f1-telemetry-pitwall-live`
- **URL da Interface:** http://localhost:5174

---

## 📋 2. Progresso Atual
### O que já foi feito:
- [X] Engine de Replay determinístico e simulação de relógio (play, pause, seek, 0.5x a 10x)
- [X] Timing Tower em tempo real com intervalos (gap líder/à frente), compostos (S/M/H/I/W), voltas e setores S1/S2/S3
- [X] Mapa 2D do traçado do circuito gerado por geometria real com interpolação suave
- [X] Indicador ativo de DRS no Mapa 2D (halo verde pulsante e tag DRS quando ativado)
- [X] Telemetria Head-to-Head comparativa ultra-rápida (uPlot) com seletor de pilotos e gráfico de Delta de Velocidade (A - B)
- [X] Seleção de pilotos por clique direto na torre de cronometragem com badges de equipe e botão VS Swap
- [X] Catálogo de Sessões dinâmico com download e cache de dados de telemetria da OpenF1
- [X] Pipeline de Rádio de Equipe com transcrição Faster-Whisper, tradução técnica contextual em PT-BR e voz neural TTS
- [X] Cache persistente em SQLite para transcrições e áudios com política de retenção LRU e TTL (7 dias)
- [X] Widget dinâmico de clima e condições de pista na TopBar (pista seca/molhada, temperatura pista/ar, umidade, vento e pressão)
- [X] Ticker oficial de pista com status da prova (Bandeira Verde, Amarela, Vermelha, Safety Car, VSC) e histórico FIA
- [X] Scripts de inicialização rápida em 1 clique (INICIAR_TUDO.bat, 1_INICIAR_BACKEND.bat, 2_INICIAR_FRONTEND.bat)
- [X] Conexão e ingestão ao vivo direta com streaming da OpenF1 (LiveRunner com TokenBucket & CircuitBreaker)
- [X] Mapa 2D com Dead Reckoning a 60 FPS (movimentação contínua e sem travamento entre ticks de rede)
- [X] Acervo expandido com 10 circuitos oficiais calibrados (Interlagos, Mônaco, Spa, Monza, Silverstone, Suzuka, Spielberg, Sakhir, México, Yas Marina)
- [X] Gerador autônomo de geometrias 2D de circuitos (build_tracks.py)
- [X] Widget estratégico de Janela de Pit Stop (perda no pit lane ajustada para Pista Livre, SC e VSC)
- [X] Calculadora preditiva de retorno de tráfego e detector ativo de Undercuts
- [X] Reprodução Dual de Áudio de Rádio de Equipe (Original em inglês direto do CDN da F1 e dublagem PT-BR)
- [X] Auto-Play inteligente de rádio de equipe (Off, Original ou PT-BR em tempo real)
- [X] Cache em memória com TTL na consulta de sessões remotas (/sessions)
- [X] Suíte de testes de estresse com 20 clientes concorrentes e 162 testes automatizados aprovados

### O que está funcionando:
- ⚡ DeepFilterNet: Pré-processamento e filtragem de ruído V6 dos rádios
- ⚡ FastF1 SignalR Client: Ingestão de telemetria ao vivo oficial
- ⚡ Spatial Telemetry Alignment: Alinhamento métrico corner-by-corner

---

## 🛠️ 3. Tecnologias Selecionadas
- **OpenF1 API & FastF1** [🟢 ESTÁVEL]: Ingestão gratuita de telemetria ao vivo (~3.7Hz), GPS na pista, pneus, rádios e replay histórico.
- **FastAPI + WebSockets** [🟢 ESTÁVEL]: Motor assíncrono em Python para streaming em tempo real e simulador de replay de corridas passadas.
- **React + Tailwind CSS + Canvas 2D** [🟢 ESTÁVEL]: Dashboard estilo Pit Wall com Timing Tower, Mapa 2D da pista a 60fps e gráficos Head-to-Head.
- **Faster-Whisper + Gemini + Edge-TTS** [🟢 ESTÁVEL]: Transcrição automática dos rádios de equipe em inglês, tradução técnica e voz do Engenheiro IA em PT-BR.
- **DeepFilterNet (Full-Band Speech Enhancement)** [🟢 ESTÁVEL]: Supressão acústica e neural de ruído de motor V6 nos rádios antes do Whisper (48kHz).
- **FastF1 SignalR Streamer & Spatial Alignment** [🟢 ESTÁVEL]: Conexão nativa ao SignalR oficial da F1 e alinhamento corner-by-corner métrico no uPlot.

---

## ⚡ 4. Requisitos e Pontos Definidos
- Consumir telemetria de Fórmula 1 em tempo real (velocidade, RPM, marcha, acelerador, freio, DRS e posição X/Y na pista) via OpenF1 API
- Exibir Timing Tower completa (posições, gaps, intervalos, setores roxo/verde/amarelo, compostos de pneus e voltas de uso)
- Renderizar Mapa 2D interativo do circuito com movimentação em tempo real dos 20 carros
- Modo Replay / Simulador Histórico com FastF1 + OpenF1 para assistir e testar com qualquer GP passado a qualquer hora
- Rádios de equipe (/team_radio) transcritos, traduzidos e dublados em português automaticamente (Whisper + Gemini + Edge-TTS)
- Calculadora estratégica de Pit Stop (Undercut/Overcut) e alertas do Engenheiro de Corrida IA

---

## 💬 5. Comentários & Instruções do Usuário para esta Sessão:
> **"Implementar as 3 novas frentes no F1 PitWall Live:
1. DeepFilterNet: Supressão neural de ruído Full-Band (48kHz) para filtrar ruído de motor V6 e estático do rádio antes do Faster-Whisper.
2. FastF1 SignalR: Cliente nativo SignalR (fastf1/livetiming/client.py) para o feed ao vivo oficial da F1.
3. Spatial Telemetry Alignment: Alinhamento métrico corner-by-corner por distância (metros) para comparação Head-to-Head precisa."**

---
> **Instrução para o Agente Antigravity:** Abra o projeto em `E:\IdeaForge\projects\f1-telemetry-pitwall-live`. Dê prioridade imediata aos comentários e instruções do usuário descritos na seção 5 acima.
