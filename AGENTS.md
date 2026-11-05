# AGENTS.md — F1 PitWall Live

Instruções para qualquer agente (Antigravity, DSH, humano novo). Carregado automaticamente
do repositório. Leia antes de agir.

---

## O que é este projeto

Dashboard de telemetria de Fórmula 1. Um backend Python/FastAPI transforma uma sessão
(gravada ou ao vivo) em um contrato de mensagens servido por WebSocket; um frontend React
desenha Timing Tower, mapa 2D e telemetria comparativa.

Replay de fixture funciona hoje. Ingestão **ao vivo** é a Fase 4.

---

## Hierarquia de documentos

Em conflito, **o de cima vence**.

| # | Documento | Responde |
| :-- | :--- | :--- |
| 1 | `AGENTS.md` (este) | como trabalhar |
| 2 | `README.md` | índice, fatos canônicos, estado |
| 3 | `PLANO_E_DECISOES.md` | escopo, fases, decisões, experimentos |
| 4 | `ARQUITETURA_TECNICA.md` | contrato, algoritmos, endpoints |
| 5 | `VIABILIDADE_E_FIDELIDADE.md` | fontes, tiers, custo |
| 6 | `ESBOCO_PROJETO.md` | UI, componentes, árvore de arquivos |
| 7 | `RESULTADOS_FASE*.md` | o que cada fase entregou e mediu |
| 8 | `NOTES.md` · `BRIEFING_ANTIGRAVITY.md` | contexto histórico — **podem estar defasados** |

---

## Regras de ouro

1. **Nunca declare algo pronto sem executar.** Rode o comando e cole a saída.
2. **Antes de mudar qualquer coisa**, `cd backend && pytest` deve estar verde (142 testes).
3. **Teste para toda função pública nova.** O CI falha abaixo de 90% de cobertura.
4. **`contracts.py` é a fonte de verdade do protocolo.** Mudança de contrato exige uma
   decisão nova registrada em `PLANO_E_DECISOES.md` (D-18, D-19…).
5. **Fidelidade declarada é lei.** Tier B (pré-2023) não tem GPS, pneu nem rádio — a UI
   mostra `—`, nunca um valor inventado.
6. **Nada de dado inventado.** Ausente é `None` no contrato e `—` na tela.
7. **Não mexa em documento alheio à tarefa.** Se a tarefa muda um número (testes, %),
   atualize `README.md` e o `PLANO` no mesmo commit.

---

## Como rodar

```bash
# backend (Python 3.12 — NÃO use o 3.14 do PATH)
cd backend
python -m venv ../.venv                    # se ainda não existir
../.venv/Scripts/python -m pip install -r requirements.txt   # Windows
../.venv/Scripts/python -m pytest

# subir o servidor
../.venv/Scripts/python -m uvicorn app.main:app --port 8000

# frontend
cd frontend && npm install && npm run dev   # http://localhost:5174
```

Windows usa `../.venv/Scripts/python`; Linux/macOS usa `../.venv/bin/python`.

---

## Mapa do código

```text
backend/app/
  main.py        FastAPI · /ws · /track · /health
  runner.py      fixture → clock → torre → mensagens do contrato
  contracts.py   ServerMsg / ClientMsg (Pydantic) — FONTE DE VERDADE
  clock.py       LiveClock · ReplayClock
  index.py       TimeSeries · FrameIndex (busca binária)
  fixture.py     leitura de .json.gz
  health.py      lag por fonte
  logging.py     logger único
  sources/       base · replay · jolpica  (openf1 na Fase 4)
  domain/        roster · tower · track
frontend/src/
  ws/useSession.ts   WebSocket + reconexão + estado
  lib/format.ts      formatação e matemática pura de UI
  components/        TopBar · Transport · TimingTower · TrackMap · Chart · TelemetryCompare
```

---

## Estado atual (2026-11-04)

- Fases 0, 1, 2 e 3 concluídas · servidor e dashboard no ar com controles de transporte · **142 testes** · 95% cobertura.
- Fixtures: México 2026 (OpenF1) e São Paulo 2021 (Jolpica).
- Traçado: `data/tracks/mexico_city.json` (4.243 m, 1.200 pontos).

## Próxima tarefa

**Fase 4 — ingestão ao vivo.** Especificação detalhada em `PLANO_E_DECISOES.md §5.1`.

Resumo: `backend/app/sources/openf1.py`, poller a **1 req/s** (limite medido: 3 req/s),
atualização de **0,5 Hz** por endpoint crítico, `car_data` desativado ao vivo (D-17),
retry com backoff em 429 **e** 404 (os dois acontecem), circuit breaker por endpoint.
