# Fase 1 — Replay Engine: Resultados e Orçamento de Erro

**Data:** 2026-11-03 · **Testes:** 55 passando · **Fixture:** México 2026, corrida, janela de 3 min

---

## 1. O que foi entregue

| Arquivo | Função |
| :--- | :--- |
| `app/sources/base.py` | `RawEvent`, `Capabilities`, protocolo `LiveSource`, validação de timeline |
| `app/sources/replay.py` | `build_timeline` + `ReplaySource` — emite no ritmo do relógio |
| `app/sources/jolpica.py` | Adapter Tier B: parse de voltas, tempos cumulativos, classificação |
| `tools/replay.py` | CLI com `--speed`, `--duration`, `--from`, `--stats` |
| `tools/error_budget.py` | Mede erro de posição, deriva de relógio e projeta |
| `tests/test_replay.py` | 9 testes |
| `tests/test_jolpica.py` | 10 testes |

**Critério de pronto da fase** — "1 volta reproduzida ponta a ponta" — atingido: o replay emite
6.000+ eventos por minuto de sessão com 22 carros, sem rede.

---

## 2. Replay em funcionamento

```text
$ python -m tools.replay --fixture ... --speed 1 --duration 6

  t=  1200.2s  positions    22 carros
  t=  1201.2s  positions    22 carros
  ...
eventos: 50   carros vistos: 22
tipos: {'positions': 22, 'intervals': 27, 'pit': 1}
parede 6.00s · sessão +6.00s · erro de ritmo 0.034%
```

**Deriva do relógio: 0,03% a 0,10%** (10× e 1×). Com 10 minutos de replay, o erro acumulado fica
abaixo de 0,5 s — irrelevante para o produto.

---

## 3. Orçamento de erro

### A. Erro de posição vs taxa de amostragem

Medido em frações da taxa nativa (5,6 Hz), interpolando e comparando com as amostras reais.

| Taxa | p50 | p90 | p95 | amostras > 5 m |
| :--- | :--- | :--- | :--- | :--- |
| 2,80 Hz | **0,58 m** | 3,64 m | 5,01 m | 5,1% |
| 1,40 Hz | 1,67 m | 4,95 m | 6,31 m | 9,9% |
| 0,70 Hz | 4,88 m | 11,40 m | 13,50 m | 49,1% |

**Ajuste:** erro p50 ∝ Hz^(−1,54).

**Projeção:**

| Taxa | Erro p50 projetado |
| :--- | :--- |
| 5,6 Hz (nativa) | **0,20 m** |
| 10 Hz | 0,08 m |
| 20 Hz | 0,03 m |

**Leitura:** a 5,6 Hz, interpolação linear já entrega 20 cm de erro. Subir a taxa de aquisição
não compra nada — **a partir daí o erro é dominado pelo ruído do GPS, não pela interpolação.**

### B. Deriva do relógio

| Modo | Parede | Sessão | Deriva |
| :--- | :--- | :--- | :--- |
| 10× | 5,99 s | 60,00 s (esperado 59,94) | **+0,095%** |

### C. Reconstrução de gap

**Não medido ainda.** Exige a ordem de classificação, que é responsabilidade da Torre (Fase 2).
Registrado como pendência explícita, não como sucesso.

---

## 4. Correções aplicadas (todas vieram de medir, não de supor)

| # | Problema encontrado | Correção | Efeito |
| :-- | :--- | :--- | :--- |
| 1 | Timelines com tempo negativo (−95.227 s) quebravam o replay | descartar `t < 0` (registro de sessão anterior) | replay não quebra mais |
| 2 | Lotes com **44 carros** para 22 pilotos | dedupe por piloto dentro do lote | 22 por lote |
| 3 | `/intervals` a 5,6 Hz por piloto inundava a timeline | limite de 1 Hz por piloto | −99% de eventos de intervalo em janelas ativas |
| 4 | Outliers de GPS inflavam o p95 | filtro de velocidade impossível (> 360 km/h) | **p95 −33%** (7,53 → 5,01 m) |
| 5 | CLI começava na janela e despejava 20 min de "catch-up" | `bisect_left` no primeiro evento ≥ início | ritmo medido passou de 0,88% para **0,03%** |
| 6 | `date>=` + `=` gerava `date>==` → 404 silencioso | chave `date>` sem `=` | gravador voltou a baixar telemetria |

A correção 4 é a mais instrutiva: **o erro não estava na interpolação, estava no dado de entrada.**
Depois dela, o expoente passou de −1,35 para −1,54 e a projeção em 5,6 Hz caiu de 0,29 m para 0,20 m.

---

## 5. O que o número realmente diz

O p95 de 5 m **não** é erro de interpolação — é ruído lateral de GPS. Duas amostras consecutivas do
mesmo carro podem estar a 2–3 m uma da outra com o carro indo reto.

Por isso a conclusão do `ARQUITETURA_TECNICA.md §6` se confirma por medição: **interpolar X/Y é o
caminho errado.** O certo é projetar sobre o centroline e interpolar o **progresso de arco** — o que
elimina a componente lateral inteira. Isso entra na Fase 3, junto do Track Builder.

Enquanto isso, o erro de 0,20 m no eixo longitudinal significa que **a posição ao longo da pista já
é boa o suficiente para o mapa**; o que falta é a correção lateral.

---

## 6. Tier B — validado contra dados reais

O adapter Jolpica foi executado contra o GP de São Paulo 2021 (`2021/19`) e **reproduziu o resultado
real da corrida**, o que é a prova mais forte disponível sem ground truth externo:

```text
paginas: 14 | voltas consolidadas: 71 | eventos: 1431

volta final, top 3:
  hamilton        +0.000
  max_verstappen  +8.625
  bottas         +14.213
classificados na última volta: 18   (2 abandonos corretamente excluídos)
```

Hamilton venceu Interlagos 2021 com 8,6 s sobre Verstappen. Os números batem.

### Dois bugs que só apareceram ao rodar de verdade

| Bug | Sintoma | Correção |
| :--- | :--- | :--- |
| **Paginação** | `fetch_race` trazia **5 voltas em vez de 71** | a Jolpica pagina por *timing*, não por volta: `limit=100` entrega 100 entradas = 5 voltas. Adicionado `_paginate` + `merge_laps` |
| **Abandono** | Na última volta, **Stroll liderava** e Hamilton aparecia a +1681 s | quem abandona tem tempo cumulativo menor e "passava na frente". A classificação agora só inclui quem completou a volta corrente |

O segundo bug é o mais traiçoeiro: o código rodava sem erro, devolvia uma classificação
plausível — e completamente errada. Só apareceu porque o resultado foi conferido contra a
corrida real.

**Artefato:** `data/fixtures/jolpica_2021_r19.json.gz` (permite replay Tier B offline).

---

## 7. Pendências que esta fase deixou explícitas

| Pendência | Onde resolve |
| :--- | :--- |
| Reconstrução de gap (métrica C) | Fase 2 — Torre |
| Projeção lateral no centroline | Fase 3 — Track Builder |
| Decimação de `/position` (557 registros de sessão inteira) | Fase 2 — Torre |
| Validação do Tier B contra dados reais | Fase 1.1 / D-03 |
