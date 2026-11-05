# BRIEFING DE PROJETO: F1 TELEMETRY PITWALL LIVE
*Gerado automaticamente pelo IdeaForge para desenvolvimento no Antigravity*

---

## 🎯 1. Visão Geral
Dashboard interativo de Telemetria, Live Timing e Estratégia de Corrida em Tempo Real para Fórmula 1 (estilo Pit Wall de equipe), integrando OpenF1 API, F1 Live Timing SignalR, FastF1 (modo replay histórico 24/7) e Engenheiro de Corrida com IA (tradução de rádios de equipe ao vivo e análise de estratégia em PT-BR).

- **Estágio:** Planejado / Arquitetura Pronta (10%)
- **Viabilidade Calculada:** 9.5/10
- **Diretório de Trabalho no disco E:** `E:\IdeaForge\projects\f1-telemetry-pitwall-live`
- **URL da Interface:** http://localhost:5174

---

## 📋 2. Progresso Atual
### O que já foi feito:
- [X] Mapeamento técnico e validação das APIs de F1 em tempo real (OpenF1 REST API, F1 SignalR Live Stream e FastF1)
- [X] Arquitetura de sistema híbrido definida (Modo Ao Vivo para dias de GP + Modo Replay Simulado para testes 24/7 com corridas passadas)
- [X] Estruturação completa do projeto, notas de engenharia e briefing no IdeaForge

### O que está funcionando:
- ⚡ Especificação dos endpoints OpenF1 (/car_data, /location, /intervals, /stints, /team_radio, /race_control) e arquitetura WebSocket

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
> **"olhar a pasta para ver o que foi feito e fazer resumo para dar continuidade"**

---
> **Instrução para o Agente Antigravity:** Abra o projeto em `E:\IdeaForge\projects\f1-telemetry-pitwall-live`. Dê prioridade imediata aos comentários e instruções do usuário descritos na seção 5 acima.
