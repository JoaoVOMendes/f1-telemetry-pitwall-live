# BRIEFING DE PROJETO: F1 TELEMETRY PITWALL LIVE
*Gerado automaticamente pelo IdeaForge para desenvolvimento no Antigravity*

---

## 🎯 1. Visão Geral
Dashboard interativo de Telemetria, Live Timing e Estratégia de Corrida em Tempo Real para Fórmula 1 (estilo Pit Wall de equipe), integrando OpenF1 API, F1 Live Timing SignalR, FastF1 (modo replay histórico 24/7) e Engenheiro de Corrida com IA (tradução de rádios de equipe ao vivo e análise de estratégia em PT-BR).

- **Estágio:** Pronto para Produção / Testes Reais (95%)
- **Viabilidade Calculada:** 9.5/10
- **Diretório de Trabalho no disco E:** `E:\IdeaForge\projects\f1-telemetry-pitwall-live`
- **URL da Interface:** http://localhost:5174

---

## 📋 2. Progresso Atual
### O que já foi feito:
- [X] Engine de Replay determinístico e simulação de relógio (play, pause, seek, 0.5x a 10x)
- [X] Timing Tower em tempo real com intervalos (gap líder/à frente), compostos (S/M/H/I/W), voltas e setores S1/S2/S3
- [X] Mapa 2D do traçado do circuito gerado por geometria real (Spa, México, etc.) com interpolação de posições
- [X] Indicador ativo de DRS no Mapa 2D (halo verde e tag DRS quando o piloto aciona a asa móvel)
- [X] Telemetria Head-to-Head comparativa ultra-rápida (uPlot) com seletor de pilotos interativo e gráfico de Delta de Velocidade (A - B)
- [X] Seleção de pilotos por clique direto na torre de cronometragem com badges de equipe e botão VS Swap
- [X] Catálogo de Sessões dinâmico com download e cache de dados de telemetria da OpenF1
- [X] Pipeline de Rádio de Equipe com transcrição Whisper, tradução técnica contextual em PT-BR e voz neural TTS
- [X] Cache persistente em SQLite para transcrições e áudios com política de retenção LRU e TTL (7 dias) para economia de disco
- [X] Widget dinâmico de clima e condições de pista na TopBar (pista seca/molhada, temperatura pista/ar, umidade, vento e pressão)
- [X] Ticker oficial de pista com status da prova (Bandeira Verde, Amarela, Vermelha, Safety Car, VSC) e janela suspensa com histórico completo de determinações da FIA
- [X] Scripts de inicialização rápida em 1 clique (INICIAR_TUDO.bat, 1_INICIAR_BACKEND.bat, 2_INICIAR_FRONTEND.bat)

### O que está funcionando:
- ⚡ Suporte a conexão WebSocket ao vivo direta com streaming da F1 oficial (SignalR / OpenF1 Live Stream)
- ⚡ Modelos adicionais de VoiceStudio / TTS personalizado de pilotos específicos

---

## 🛠️ 3. Tecnologias Selecionadas
- **OpenF1 API & FastF1** [🟢 ESTÁVEL]: Ingestão gratuita de telemetria ao vivo (~3.7Hz), GPS na pista, pneus, rádios e replay histórico.
- **FastAPI + WebSockets** [🟢 ESTÁVEL]: Motor assíncrono em Python para streaming em tempo real e simulador de replay de corridas passadas.
- **React + Tailwind CSS + Canvas 2D** [🟢 ESTÁVEL]: Dashboard estilo Pit Wall com Timing Tower, Mapa 2D da pista a 60fps e gráficos Head-to-Head.
- **Faster-Whisper + Gemini + Edge-TTS** [🟢 ESTÁVEL]: Transcrição automática dos rádios de equipe em inglês, tradução técnica e voz do Engenheiro IA em PT-BR.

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
> **"vamos ver o que falta"**

---
> **Instrução para o Agente Antigravity:** Abra o projeto em `E:\IdeaForge\projects\f1-telemetry-pitwall-live`. Dê prioridade imediata aos comentários e instruções do usuário descritos na seção 5 acima.
