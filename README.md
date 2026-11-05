# F1 Telemetry PitWall Live

Dashboard de telemetria, live timing e estratégia de corrida de Fórmula 1 — estilo pit wall de equipe.
Funciona **ao vivo** (dias de GP) e em **replay** (qualquer sessão de 1950 até hoje).

**Versão da documentação:** 1.2 · **Atualizado em:** 2026-11-04 · **Estado:** fases 0–3 concluídas, dashboard rodando com controles de transporte

---

## Mapa da documentação

Leia nesta ordem. Em caso de conflito, o documento de cima vence.

| # | Documento | Responde | Status |
| :-- | :--- | :--- | :--- |
| 0 | **[`AGENTS.md`](AGENTS.md)** | Regras para agentes, como rodar, próxima tarefa | ✅ vigente |
| 1 | **`README.md`** (este) | Por onde começar, fatos canônicos | ✅ vigente |
| 2 | [`PLANO_E_DECISOES.md`](PLANO_E_DECISOES.md) | O que entra no MVP, fases, decisões, experimentos | ✅ vigente |
| 3 | [`ARQUITETURA_TECNICA.md`](ARQUITETURA_TECNICA.md) | Como cada risco é resolvido — contratos, código | ✅ vigente |
| 4 | [`VIABILIDADE_E_FIDELIDADE.md`](VIABILIDADE_E_FIDELIDADE.md) | Fontes gratuitas, dois níveis de fidelidade | ✅ vigente |
| 5 | [`RESULTADOS_EXPERIMENTOS.md`](RESULTADOS_EXPERIMENTOS.md) | O que foi medido, o que passou e o que falhou | ✅ vigente |
| 6 | [`RESULTADOS_FASE1.md`](RESULTADOS_FASE1.md) | Replay engine e orçamento de erro medido | ✅ vigente |
| 7 | [`RESULTADOS_FASE2.md`](RESULTADOS_FASE2.md) | Timing Tower e consistência de gaps | ✅ vigente |
| 8 | [`RESULTADOS_FASE3.md`](RESULTADOS_FASE3.md) | Traçado, progresso e validação geométrica | ✅ vigente |
| 9 | [`RESULTADOS_UI_E_SERVIDOR.md`](RESULTADOS_UI_E_SERVIDOR.md) | Frontend, servidor, CI e saúde das fontes | ✅ vigente |
| 10 | [`ESBOCO_PROJETO.md`](ESBOCO_PROJETO.md) | Layout da tela, componentes e esqueleto de arquivos | ✅ vigente |
| 11 | [`NOTES.md`](NOTES.md) | Visão geral e arquitetura de alto nível | ✅ vigente |
| 12 | [`BRIEFING_ANTIGRAVITY.md`](BRIEFING_ANTIGRAVITY.md) | Origem do projeto, visão de produto | 📄 contexto |

> **Atenção:** as versões de `NOTES.md` e `BRIEFING_ANTIGRAVITY.md` anteriores a 2026-11-03
> descreviam SignalR, FastF1 e TTS como caminho crítico. Foram corrigidas na v1.1.

---

## Estado atual

```text
Documentação   ████████████████████ 100%
Decisões       ████████████████░░░░  80%   3 abertas (aguardam você — PLANO §7)
Fase 0         ████████████████████ 100%   contrato + clock + fixture
Fase 1         ████████████████████ 100%   replay engine + 2 adapters + erro medido
Fase 2         ████████████████████ 100%   Timing Tower + OUT + métrica C
Servidor       ████████████████████ 100%   FastAPI + /ws + /health (app rodando)
Frontend       ██████████████████░░  90%   tower · mapa · telemetria (React)
Fase 3         ████████████████████ 100%   traçado · mapa · comparativo de telemetria
Código         ████████████████░░░░  80%
Dados          ████████░░░░░░░░░░░░  40%   2 fixtures reais (OpenF1 México + Jolpica 2021)
Testes         ████████████████████ 100%   142 passando, sem rede
──────────────────────────────────────────
PROJETO        ███████████████░░░░░  ~75%
```

Próximo passo: **Fase 4** — Ingestão ao vivo (OpenF1 em 0,5 Hz, especificada em `PLANO_E_DECISOES.md §5.1`).

---

## Fatos canônicos

Números medidos em 2026-11-03. Se algum documento divergir desta tabela, esta tabela está certa.

| Fato | Valor |
| :--- | :--- |
| Cobertura Tier A (OpenF1) | 2023-02-23 → 2027-12-12 · **619 sessões** |
| Telemetria medida | **5,6 Hz** (33.653 amostras/piloto/corrida) |
| Cobertura Tier B (Jolpica) | 1950 → hoje |
| Circuitos com geometria | **40** (`bacinger/f1-circuits`, MIT) |
| FastF1 | **opcional** — exige assinatura F1TV desde a v3.9.0 |
| Latência de rádio (CPU) | 1,5–2,5 s (`distil-small.en`) · 2,5–4 s (`small`) |
| Taxa do WebSocket | **10 Hz** posição · telemetria sob demanda |
| Fases | **0 a 6** + spike de SignalR |
| Fixtures | **2** — OpenF1 México 2026 · Jolpica São Paulo 2021 |
| Traçados | **1** — Mexico City, 4.243 m, 1.200 pontos |
| Experimentos | **E-01 ✅** (0,14 s) · **E-02 ❌** (3 req/s) · **E-03 ⚠️** (p50 3,2 s) · E-04 resolvido |
| Decisões registradas | **D-01 a D-18** (10 fechadas · 4 propostas · 1 revertida · 3 abertas) |
| Rate limit da OpenF1 | **3 req/s por IP** · orçamento seguro **1 req/s** · cooldown ~2 s |
| Custo do projeto | **R$ 0** |

---

## Stack

| Camada | Tecnologia |
| :--- | :--- |
| Frontend | React + Vite + Tailwind CSS · Canvas · **uPlot** |
| Backend | Python 3.12 · FastAPI · Uvicorn · WebSocket |
| Dados Tier A | **OpenF1 API** (tempo real e histórico 2023+) |
| Dados Tier B | **Jolpica** (Ergast) + **GeoJSON** de circuitos |
| Áudio | `faster-whisper` (CPU) · Gemini 2.5 Flash |
| Voz (fora do MVP) | Piper (local) |

Ambiente verificado: Python 3.12.16, Node 24.12, ffmpeg, 27,9 GB RAM, 401 GB livres em `E:`.
Sem GPU CUDA — Whisper roda em CPU com `int8`.

---

## Como começar

O código existe e roda. Sem rede, sem GPU.

```bash
# 1. ambiente (Python 3.12 — não use o 3.14 do PATH)
python -m venv .venv
.venv\Scripts\python -m pip install -r backend\requirements.txt

# 2. testes
cd backend && ..\.venv\Scripts\python -m pytest

# 3. inspecionar a fixture gravada
..\.venv\Scripts\python -m tools.inspect --fixture ..\data\fixtures\mexico2026_r_20m.json.gz --at 1240

# 4. subir o servidor
..\.venv\Scripts\python -m uvicorn app.main:app --port 8000
#    http://127.0.0.1:8000/health  ·  ws://127.0.0.1:8000/ws

# 5. gravar outra janela (usa ~1 req/s, respeitando o limite de 3/s)
..\.venv\Scripts\python -m tools.record --session-key 11404 --minutes 3 --offset-min 40 --out ..\data\fixtures\outra.json.gz
```

Saída esperada do passo 3: 22 pilotos, tier A, setores `derived`, 22 carros com coordenadas.

---

## Convenções

- **Idioma:** documentação e UI em PT-BR; código, variáveis e commits em inglês.
- **Fidelidade declarada:** toda sessão carrega `fidelity.tier` (A ou B). A UI nunca finge que o Tier B tem GPS.
- **Uso pessoal e local.** Sem deploy público, sem redistribuição de áudio de rádio.
- **Nenhuma fase começa** antes de o experimento da sua dependência estar concluído (PLANO §3).
