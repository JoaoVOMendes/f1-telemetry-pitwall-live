# Fase 3 — Traçado e Progresso: Resultados

**Data:** 2026-11-04 · **Testes:** 107 passando · **Traçado:** México 2026

---

## 1. Entrega

| Arquivo | Função |
| :--- | :--- |
| `app/domain/track.py` | Centroline, projeção `(x,y) → arco`, splits, DRS, JSON |
| `tools/build_track.py` | Constrói `data/tracks/<circuito>.json` a partir da fixture |
| `tools/track_check.py` | Valida o traçado medindo resíduo, monotonicidade e splits |
| `data/tracks/mexico_city.json` | 4.243 m · 1.200 pontos · 40 KB |
| `tests/test_track.py` | 14 testes |

> **Atualização 2026-11-04:** o mapa no navegador e o comparativo de telemetria foram entregues
> depois deste documento — ver [`RESULTADOS_UI_E_SERVIDOR.md`](RESULTADOS_UI_E_SERVIDOR.md). A fase está concluída.

**Parcial por escopo:** o backend da fase está fechado; o mapa no navegador (frontend) ainda não.

---

## 2. O que o traçado entrega

```text
circuito ....... Mexico City
comprimento .... 4.243 m  (real: 4.304 m — −1,4%, a linha de corrida corta as zebras)
pontos ......... 1.200
splits ......... S1 1.894 m · S2 3.365 m  (mediana de 16 voltas)
DRS ............ 0 zonas — campo `drs` vem nulo na fonte
```

No WebSocket:

```text
hello    : track = Mexico City | 4243 m | splits [1894, 3365]
positions: t=1208.0  22 carros  p[:6] = [0.626, 0.712, 0.502, 0.307, 0.495, 0.471]
```

O `p` que estava fixo em `0.0` agora é o progresso real no traçado.

---

## 3. Validação medida

| Métrica | Resultado | Critério |
| :--- | :--- | :--- |
| Resíduo lateral — piloto de referência | p50 **0,05 m** · p95 **0,30 m** | ≤ 2 m ✅ |
| Resíduo lateral — demais pilotos | p50 **0,07 m** · p95 **0,40 m** | ≤ 12 m ✅ |
| Monotonicidade do `p` | **0 violações** em 6.844 amostras | ≤ 1% ✅ |
| Splits vs progresso projetado | p50 2,2 m (S1) / 3,2 m (S2) | — |
| Progresso entre amostras | 0,532 → 0,536 → 0,541… | suave ✅ |

**A monotonicidade é o número que importa:** zero violações significa que o carro nunca
"volta para trás" no mapa. É o bug clássico de projeção ingênua, e aqui não acontece.

---

## 4. Uma correção importante de entendimento

A Fase 1 concluiu que os 5 m de p95 eram **ruído lateral de GPS**. Medição de hoje mostra que
estava errado: o resíduo lateral real é de **0,4 m** — os carros passam praticamente sobre o
mesmo traçado.

Os 5 m eram erro **longitudinal** (de tempo): a posição interpolada entre duas amostras de
5,6 Hz fica alguns metros à frente ou atrás na pista, não ao lado.

Isso muda a conclusão prática: o problema nunca foi ruído lateral, era granularidade temporal.
E o mapa, portanto, tende a ficar visualmente correto desde a primeira versão.

---

## 5. Três correções que a execução exigiu

| Problema | Causa | Correção |
| :--- | :--- | :--- |
| "volta de referência sem dados de posição" | a volta mais rápida da sessão estava **fora da janela** de 3 min da fixture | selecionar a mais rápida **dentro** da janela |
| `TypeError` somando setores | voltas com `duration_sector_2 = None` | filtrar voltas incompletas |
| Resíduo caía de 3,35 m para 1,67 m só mudando 600→1.200 pontos | a métrica media a **discretização do próprio centroline** | usar distância ponto-a-segmento, não ponto-a-vértice |

O terceiro é o mais instrutivo: a primeira versão da métrica media o artefato, não o fenômeno.
Depois de corrigida, o resíduo real apareceu (0,4 m) e a dependência do número de pontos sumiu.

---

## 6. Pendências da fase

| Item | Motivo |
| :--- | :--- |
| Zonas de DRS | campo `drs` nulo na OpenF1 para esta sessão — precisa de outra fonte ou de sessão onde venha populado |
| Traçado por GeoJSON | hoje o centroline vem do GPS de uma volta; o GeoJSON entra como geometria autoritativa quando o circuito não tiver sessão Tier A |
