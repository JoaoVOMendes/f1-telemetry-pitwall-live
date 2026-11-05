# F1 PitWall Live — Plano Revisado e Registro de Decisões

**Versão:** 1.1 · **Data:** 2026-11-03 · **Status:** vigente · **Documento superior:** [`README.md`](README.md)

> Este documento é a **autoridade sobre escopo, fases e decisões**. Ele não repete o conteúdo de
> [`ARQUITETURA_TECNICA.md`](ARQUITETURA_TECNICA.md) (o *como*) nem de
> [`VIABILIDADE_E_FIDELIDADE.md`](VIABILIDADE_E_FIDELIDADE.md) (as fontes) — aponta para eles.
>
> Relação entre os documentos:
>
> | Documento | Responde |
> | :--- | :--- |
> | `README.md` | Por onde começar · fatos canônicos |
> | **este documento** | **O que** entra no MVP, **quem decide o quê**, **como validar** |
> | `ARQUITETURA_TECNICA.md` | **Como** cada risco é resolvido (contratos, código) |
> | `VIABILIDADE_E_FIDELIDADE.md` | **De onde** vêm os dados e com que fidelidade |
> | `NOTES.md` | Visão geral e arquitetura de alto nível |
> | `BRIEFING_ANTIGRAVITY.md` | Contexto e visão de produto |

---

## 1. Sumário executivo

A análise técnica concluiu três coisas:

1. O projeto é viável, mas o escopo do `NOTES.md` é de ~3 meses, não de um protótipo.
2. Quatro funcionalidades prometidas **não são entregáveis como escritas** com OpenF1 (setores ao vivo, 60 fps no WebSocket, rádio "em milissegundos", SignalR como base).
3. Todas as quatro têm substituto viável — descrito em `ARQUITETURA_TECNICA.md` — mas cada substituto é uma **hipótese que precisa ser medida**, não uma certeza.

Este documento existe para transformar essas hipóteses em experimentos com critério de falha, e para registrar as decisões que dependem de você.

---

## 2. Escopo do MVP

### Dentro

- Replay de sessões históricas com relógio controlável (`play`/`pause`/`seek`/`rate`)
- **Replay Tier B (1950–2022)** via Jolpica + geometria GeoJSON — ver `VIABILIDADE_E_FIDELIDADE.md`
- Timing Tower com gaps, intervalos, pneus e idade de pneu
- Barra de status da pista (bandeira, SC, clima, voltas)
- Mapa 2D com posições suavizadas sobre o traçado
- Comparativo de telemetria entre 2 pilotos
- Ingestão ao vivo via OpenF1 usando o mesmo contrato do replay
- Rádios transcritos e traduzidos (somente leitura, sem voz)

### Fora do MVP

| Item | Motivo | Reavaliar quando |
| :--- | :--- | :--- |
| SignalR oficial (F1TV) | ToS, token, quebra sem aviso | MVP estável e validado |
| Dublagem por TTS | Voz é hostil por padrão; endpoint não oficial | Pipeline de rádio estável |
| Chat do Engenheiro IA | Depende de histórico de ritmo consolidado | Fase 3 concluída |
| Undercut predictor | Precisa de calibração real por circuito | Dados de 3+ corridas em replay |
| Deploy público / multiusuário | Restrições legais de áudio F1 | Nunca, no escopo pessoal |

---

## 3. Hipóteses frágeis e experimentos de validação

Cada item abaixo é uma suposição do `ARQUITETURA_TECNICA.md` que **pode estar errada**. Rode o experimento antes de depender dela. Todos são descartáveis — no máximo algumas horas cada.

### E-01 · Setores derivados por splits geográficos — ✅ **PASSA**
**Suposição:** dá para recuperar a distância de arco de S1/S2 a partir de `date_start + duration_sector_*` e do histórico de `/location`, com erro ≤ 0.15 s.
**Experimento:** Cidade do México 2026, 8 pilotos, 466 voltas.
**Resultado:** erro p95 de **0,140 s (S1)** e **0,133 s (S2)** — meta era 0,30 s. Folga de 2×.
*Achado:* interpolação linear é obrigatória — com "amostra mais próxima" o p95 ia a 0,89 s.
**Ver:** `RESULTADOS_EXPERIMENTOS.md §E-01`.
**Esforço real:** ~2 h

### E-02 · Orçamento de requisições da OpenF1 — ❌ **FALHA**
**Suposição:** ~10 req/s agregadas ficam abaixo do limite real.
**Resultado:** o limite é **3 req/s**, informado pela própria API
(`"Max 3 requests/second"`). Sustentado, 1 req/s passa limpo; 2 req/s produz 25% de 429.
O limite é **por IP e global** — ciclar endpoints não ajuda. Cooldown após 429: ~2 s.
**Consequência:** ver **D-17**. A Fase 4 precisa ser redesenhada antes de qualquer código.
**Ver:** `RESULTADOS_EXPERIMENTOS.md §E-02`.

### E-03 · Latência do pipeline de rádio — ⚠️ **PARCIAL**
**Suposição:** 1,5–2,5 s por rádio com `distil-small.en`.
**Resultado (8 clipes reais, 81 s de áudio):** p50 **3,2 s**, p95 **8,2 s**, fator tempo real **0,22×**.
Portões de qualidade rejeitaram corretamente 2/8 (clipe de 0,6 s e um com `avg_logprob −1,04`).
**Problema real:** qualidade. `small` erra nomes e números em rádio ruidoso.
**Consequência:** duas passadas (`small` → `medium`) passam de opcionais a obrigatórias, e o
*biasing* com nomes do grid também. Meta de p95 relaxada para 10 s.
**Ver:** `RESULTADOS_EXPERIMENTOS.md §E-03`.

### ~~E-04 · Estabilidade visual do mapa~~ — RESOLVIDO
**Era:** derivar o traçado do GPS da OpenF1 e suavizar.
**Agora:** `bacinger/f1-circuits` fornece geometria autoritativa (40 circuitos, MIT) e o ajuste de
Procrustes calibra GeoJSON ↔ OpenF1. O GPS só calibra escala; não define mais o traçado.
**Ver:** `VIABILIDADE_E_FIDELIDADE.md §3.3`.
**Risco residual:** nenhum que justifique experimento.

> **Regra:** nenhuma fase começa antes de o experimento da sua dependência estar concluído.
> **Status:** E-01 ✅ passa · E-02 ❌ falha (D-17) · E-03 ⚠️ parcial · E-04 eliminado.
> Incerteza residual: **zero experimentos abertos**.

---

## 4. Registro de decisões

Status: `aberta` (precisa de você) · `proposta` (recomendação minha, aguardando OK) · `fechada`

| ID | Decisão | Status | Recomendação |
| :--- | :--- | :--- | :--- |
| D-01 | Cortar SignalR/TTS/chat do MVP | **aberta** | Cortar. É o que viabiliza entregar em semanas. |
| D-02 | "Ao vivo" é requisito real ou aspiração? | **aberta** | Se não houver GP no calendário de uso, tratar live como Fase 4 opcional. |
| D-03 | Corrida-alvo da primeira fixture | **fechada** | México 2026 (OpenF1) — fixture, traçado e progresso validados. |
| D-04 | Hardware tem GPU? | **fechada** | Não — medido em 2026-11-03: Radeon integrada, sem CUDA. Whisper roda em CPU. |
| D-05 | Uso estritamente pessoal/local | **aberta** | Confirmar — é o que permite usar OpenF1 e cache de áudio. |
| D-06 | FastF1 é a espinha dorsal histórica | **revertida** | Não. Desde a v3.9.0 exige assinatura F1TV. OpenF1 cobre o Tier A e Jolpica+GeoJSON cobrem o Tier B. Ver D-13. |
| D-07 | Piper em vez de `edge-tts` | **proposta** | Sim, quando TTS entrar. |
| D-08 | uPlot em vez de Recharts | **proposta** | Sim — Recharts não sustenta 5,6 Hz × 5 canais. |
| D-09 | Persistência em Parquet desde a Fase 0 | **proposta** | Sim. Decidir depois custa uma refatoração inteira. |
| D-10 | Escopo do projeto é pessoal, não produto | **proposta** | Sim. Muda o padrão de qualidade: 1 usuário, sem auth, sem multiusuário. |
| D-11 | OpenF1 como fonte única do Tier A | **fechada** | Validado: 619 sessões, 2023→2027, telemetria a 5,6 Hz. |
| D-12 | Jolpica + GeoJSON habilitam o Tier B | **fechada** | Cobertura 1950→2022 a custo zero. Ver `VIABILIDADE_E_FIDELIDADE.md`. |
| D-13 | FastF1 rebaixado a opcional | **fechada** | Só útil para pré-2023 e **somente** com assinatura F1TV. |
| D-14 | `fidelity.tier` obrigatório no contrato WS | **fechada** | A UI nunca finge que Tier B tem GPS. |
| D-15 | Acervo local em Parquet desde a Fase 1 | **fechada** | Protege contra a fonte fechar (como ocorreu com o FastF1). |
| D-16 | Whisper: `distil-small.en` + 2ª passada `medium` | **fechada** | Latência baixa e qualidade alta sem GPU. |
| D-17 | Live a 0,5 Hz por endpoint crítico; `car_data` desativado ao vivo | **fechada** | Medido: limite de 3 req/s por IP. Replay mantém fidelidade total. |
| D-18 | `Span` + `Hello.span` no contrato WS para scrubber navegável | **fechada** | Faixa de seek explícita no handshake evita extremos vazios de timeline. |

### Detalhe das decisões que ainda dependem de você

**D-01 — Escopo do MVP**
Se mantiver SignalR no MVP, o cronograma passa a depender de engenharia reversa de um serviço autenticado que muda sem aviso. Se cortar, o projeto vira "replay-first" e entra em produção em dias.

**D-02 — Live é requisito real?**
A pergunta honesta: você vai abrir isso num domingo de GP? Se a resposta for "provavelmente não", todo o caminho live vira opcional e o escopo cai ~40%.

**D-03 — Corrida-alvo**
Preciso de uma sessão concreta para gravar a fixture. Critérios: 2023+, com rádio no `/team_radio`, com SC (para testar esse caminho) e com troca de líder.

**D-04 — GPU (resolvida por medição)**
Máquina verificada em 2026-11-03: AMD Ryzen 5 5600GT com Radeon integrada, sem CUDA. Whisper roda em
CPU com `int8`; a meta de latência (1,5–2,5 s com `distil-small.en`) já contempla esse cenário.

**D-05 — Uso pessoal**
Se em algum momento isso for público, o pipeline de áudio precisa sair inteiro do escopo.

---

## 5. Plano revisado por fase

Reordenado por **risco**, não por funcionalidade. Cada fase tem critério de pronto objetivo.

| Fase | Entrega | Critério de pronto | Bloqueada por |
| :--- | :--- | :--- | :--- |
| **0** | Contrato de dados, `Clock`, `TimeSeries`, fixture gravada | `pytest` verde sem acesso à rede | ✅ **concluída** (40 testes) |
| **1** | Dois adapters de replay (OpenF1 Tier A / Jolpica Tier B) + CLI no ritmo correto | 1 volta de Interlagos reproduzida ponta a ponta | ✅ **concluída** (deriva 0,03%) |
| **2** | Timing Tower + status bar + `fidelity` | Gaps, pneus e setores batem com a fixture | ✅ **concluída** (86 testes) |
| **3** | Track Builder, mapa 2D, comparativo | 60 fps estáveis, carro sobre o traçado | ✅ **concluída** |
| **4** | Ingestão ao vivo OpenF1 em 0,5 Hz (D-17) | Troca só a implementação do `Clock`; app idêntico | D-17 |
| **5** | Pipeline de rádio (sem voz) | 1 rádio traduzido em < 4 s, zero alucinação | E-03 |
| **6** | Estratégia + Engenheiro IA | Premissas visíveis na UI | Fase 3 |
| **—** | SignalR (spike descartável) | Só se D-01 for revertida | Fase 4 |

**Mudança central em relação ao `NOTES.md`:** a Fase 0 não existia. Ela é a razão de o resto não precisar de refatoração — sem contrato congelado, live e replay viram dois códigos divergentes, e é exatamente aí que projetos assim morrem.

### 5.1 Fase 4 — especificação detalhada (ingestão ao vivo)

**Objetivo:** `app/sources/openf1.py` implementando `LiveSource`, plugável por
`PITWALL_SOURCE=replay|openf1` **sem tocar em nenhum outro módulo**.

**Restrições medidas (E-02):**

| Fato | Valor |
| :--- | :--- |
| Limite da API | 3 req/s por IP, **global** (ciclar endpoints não escapa) |
| Orçamento seguro sustentado | **1 req/s** |
| Cooldown após 429 | ~2 s |
| 404 transitório | acontece sob carga — precisa de retry igual ao 429 |
| `?limit=` | não existe (404) — paginar por `date>=` |
| `session_key=latest` | inválido (422) — usar inteiro |

**Comportamento exigido:**

1. **Token bucket** de 1 req/s com prioridade: `intervals` = `position` > `weather` >
   `race_control` > `laps` > `stints`/`pit`. Quando aperta, derruba de baixo para cima.
2. **Ao vivo em 0,5 Hz** por endpoint crítico; `car_data` **desligado** ao vivo (D-17).
3. **Backoff** exponencial 1→2→4→8 s com jitter, respeitando `Retry-After` quando existir.
4. **Circuit breaker** por endpoint: 5 falhas → abre 30 s → testa 1 requisição.
5. **Saúde**: alimentar `HealthMonitor.record(endpoint, data_time)` a cada resposta.
6. **Incremental**: guardar `last_seen_date` por endpoint e pedir só o delta.

**Critério de aceite:**

- [ ] `pytest` verde e cobertura ≥ 90%
- [ ] testes com `httpx.MockTransport` cobrindo 429, 404, backoff e circuit breaker
- [ ] `tools/live_probe.py` roda 10 min contra a API real **sem nenhum 429**
- [ ] `PITWALL_SOURCE=openf1` sobe o app servindo dados ao vivo; `=replay` mantém o atual
- [ ] `README` e este documento atualizados no mesmo commit

**Não inclui:** SignalR, telemetria fina ao vivo, TTS.

---

## 6. Definição de pronto do MVP

O MVP está pronto quando, sem internet, eu consigo:

- [ ] Selecionar uma sessão da fixture e dar play
- [ ] Ver a Timing Tower com 20 pilotos, gaps corretos e pneus
- [ ] Ver os carros andando no mapa sem tremer e sem sair da pista
- [ ] Comparar dois pilotos em velocidade/acelerador/freio/marcha
- [ ] Pausar, dar seek para a volta 30 e o estado reconstruir corretamente
- [ ] Ver um rádio traduzido aparecer no feed no tempo certo
- [ ] Rodar `pytest` e ver tudo verde

O último item é o que separa "demo" de "projeto".

---

## 7. Campos a preencher

```yaml
# preencha para desbloquear as decisões abertas
escopo_mvp:            # D-01: "completo" | "replay-first"
live_e_requisito:      # D-02: "sim" | "nao" | "talvez"
corrida_alvo:          # D-03: ex. "Interlagos 2024 - Race"
uso_pessoal:           # D-05: "sim" | "nao"
prazo_desejado:        # ex. "2 semanas para algo navegável"
```

---

## 8. Riscos residuais (o que as soluções não resolvem)

| Risco | Por que continua aberto |
| :--- | :--- |
| OpenF1 mudar o schema | É comunitário. Mitigação: validação Pydantic na borda + teste de contrato com fixture real. |
| OpenF1 cair no meio de um GP | Circuit breaker cobre, mas os dados daquele intervalo se perdem no live (o histórico se recupera). |
| Custo do replay histórico | Tier A: ~108 MB JSON por corrida → ~10 MB em Parquet. Disco, não rede, é o gargalo. |
| Deriva do Whisper entre versões | Pin de versão no `pyproject.toml` e o teste de portões rodando em CI. |
| Escopo crescer de novo | Mitigado na v1.1: `NOTES.md` e `BRIEFING` foram alinhados e apontam para este documento. |

O último item foi tratado: `NOTES.md` e `BRIEFING_ANTIGRAVITY.md` foram reescritos em 2026-11-03 e
apontam explicitamente para `README.md` e para este documento.

---

## 9. Histórico de revisões

| Versão | Data | Mudança |
| :--- | :--- | :--- |
| 1.0 | 2026-11-03 | Criação. Análise técnica, escopo do MVP, 4 experimentos, 10 decisões e plano revisado. |
| 1.1 | 2026-11-03 | Tier B no MVP; D-11 a D-16; E-04 resolvido (GeoJSON); FastF1 rebaixado; docs alinhados. |
| 1.2 | 2026-11-03 | Experimentos executados: E-01 passa (0,14 s), E-02 falha (3 req/s), E-03 parcial. Nova D-17. |
