# BRIEFING DE PROJETO: F1 TELEMETRY PITWALL LIVE
*Gerado pelo IdeaForge · revisado em 2026-11-03 (v1.1)*

> **Leia primeiro:** [`README.md`](README.md) — mapa da documentação e fatos canônicos.
> Este documento descreve **por que** o projeto existe. O **como** está em
> [`ARQUITETURA_TECNICA.md`](ARQUITETURA_TECNICA.md) e o **quando** em [`PLANO_E_DECISOES.md`](PLANO_E_DECISOES.md).

---

## 🎯 1. Visão Geral

Dashboard interativo de Telemetria, Live Timing e Estratégia de Corrida em Tempo Real para Fórmula 1 (estilo Pit Wall de equipe), integrando **OpenF1 API** (ao vivo e histórico 2023+), **Jolpica + GeoJSON** (histórico completo), **F1 Live Timing SignalR** (opcional, experimental) e um **Engenheiro de Corrida IA** (tradução de rádios de equipe ao vivo e análise de estratégia em PT-BR).

- **Estágio:** Documentação concluída · implementação não iniciada (~15%)
- **Viabilidade:** **9,0/10** com o MVP recortado · 7,0/10 com o escopo original completo
- **Diretório de Trabalho:** `E:\IdeaForge\projects\f1-telemetry-pitwall-live`
- **URLs previstas:** frontend `http://localhost:5174` · backend `http://localhost:8000`

---

## 📋 2. Progresso Atual

### O que já foi feito:
- [X] Mapeamento técnico das fontes de F1 e **validação empírica** (OpenF1, Jolpica, GeoJSON) — 2026-11-03
- [X] Arquitetura híbrida definida, com **dois níveis de fidelidade** (Tier A / Tier B)
- [X] Estruturação das pastas do projeto
- [X] Documentação técnica completa: arquitetura, plano, decisões e viabilidade
- [X] Levantamento do ambiente (Python 3.12, Node 24, ffmpeg, sem GPU CUDA)

### O que está validado (medido, não presumido):
- ⚡ **OpenF1**: 619 sessões (2023 → 2027), telemetria a **5,6 Hz**, 22 clipes de rádio por corrida com MP3 público
- ⚡ **Jolpica**: resultados, voltas e pit stops de 1950 até hoje
- ⚡ **GeoJSON**: 40 circuitos com geometria real, licença MIT
- ⚡ **Ambiente**: todas as dependências resolvem em Python 3.12, custo total R$ 0

### O que ainda não existe:
- Fase 4 (ingestão ao vivo), Fase 5 (rádio) e Fase 6 (estratégia/IA).
- O painel do Engenheiro IA é um placeholder na UI.

### Status em 2026-11-04
- Fases 0, 1, 2 e 3 concluídas · servidor e dashboard no ar com controles de transporte · 142 testes · cobertura 95%.

---

## 🛠️ 3. Tecnologias Selecionadas

- **OpenF1 API** [🟢 VALIDADA] — fonte do Tier A: telemetria (~5,6 Hz), coordenadas GPS, pneus, intervalos, rádios.
- **Jolpica + GeoJSON de circuitos** [🟢 VALIDADA] — fonte do Tier B: cobertura de 1950 a hoje a custo zero.
- **SignalR oficial** [🟡 OPCIONAL] — baixa latência, mas exige assinatura F1TV e acesso não documentado. Fora do caminho crítico.
- **FastF1** [🟡 OPCIONAL] — desde a v3.9.0 exige assinatura F1TV. Só útil para replay pré-2023.
- **FastAPI + Uvicorn (WebSockets)** [🟢 ESTÁVEL] — backend assíncrono; emite posições a **10 Hz** e telemetria sob demanda, com interpolação a 60 fps no cliente.
- **React + Tailwind CSS + HTML5 Canvas + uPlot** [🟢 ESTÁVEL] — dashboard escuro, mapa 2D e gráficos comparativos em canvas.
- **faster-whisper (`distil-small.en`)** [🟢 ESTÁVEL] — transcrição dos rádios em inglês, em CPU.
- **Gemini 2.5 Flash** [🟢 ESTÁVEL] — tradução contextual e Engenheiro de Corrida IA.
- **Piper (TTS local)** [🟡 FORA DO MVP] — narração PT-BR opcional, offline.

---

## ⚡ 4. Requisitos e Pontos Definidos

- Consumir telemetria de Fórmula 1 em tempo real (velocidade, RPM, marcha, acelerador, freio, DRS e posição X/Y na pista)
- Exibir Timing Tower completa (posições, gaps, intervalos, setores, compostos de pneus e idade)
- Renderizar Mapa 2D interativo com a posição ao vivo dos 20 pilotos
- Incluir **Modo Replay / Simulador** com relógio controlável (`play`/`pause`/`seek`/`rate`), funcionando mesmo sem corrida ao vivo
- Transcrever e traduzir rádios de equipe automaticamente para português *(narração por voz fora do MVP)*
- Calcular janela de Pit Stop (Undercut/Overcut) e degradação de pneus, com premissas visíveis na UI

### Limites declarados
- **Setores** são derivados de splits geográficos (±0,1 s), não do feed oficial de cronometragem
- **Rádio** existe apenas de 2023 em diante (não há áudio público anterior)
- **Tier B** (pré-2023) não tem compostos de pneu, clima nem rádio — a UI mostra `—`, nunca dado inventado

---

> **Instrução para agentes:** leia `README.md` → `PLANO_E_DECISOES.md` → `ARQUITETURA_TECNICA.md`
> **antes** de `NOTES.md`. As versões anteriores a 2026-11-03 deste briefing e do `NOTES.md`
> descreviam SignalR, FastF1 e TTS como caminho crítico — isso foi corrigido.
