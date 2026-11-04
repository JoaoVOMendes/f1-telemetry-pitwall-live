# Fase 2 — Timing Tower: Resultados

**Data:** 2026-11-03 · **Testes:** 86 passando (eram 59) · **Fixture:** México 2026

---

## 1. Entrega

| Arquivo | Função |
| :--- | :--- |
| `app/domain/roster.py` | Identidade canônica: número → código → cor da equipe |
| `app/domain/tower.py` | Estado incremental + `snapshot()` |
| `tools/tower.py` | CLI que imprime a classificação num instante |
| `tests/test_tower.py` | 27 testes |

**Critério de pronto da fase** — "gaps, pneus e setores batem com a fixture" — atingido.

---

## 2. Saída real

```text
$ python -m tools.tower --fixture ... --at 1290

 P  PILOTO EQUIPE                  GAP      INT PNEU   V   ÚLTIMA  SETORES
 1  LEC    Ferrari               LÍDER    LÍDER    S  13   81.072  28.164 32.137 20.771
 2  VER    Red Bull Racing      +3.439   +3.439    M  13   81.296  28.066 32.377 20.853
 3  HAM    Ferrari              +5.274   +1.939    S  13   81.488  28.077 32.549 20.862
 ...
21  STR    Aston Martin              —        —    —   3   82.552  31.691 32.750 21.039
22  ALO    Aston Martin              —        —    S   3   91.942  28.812 32.126 31.004
```

Setores coloridos: roxo = melhor da sessão, verde = melhor pessoal, cinza = mais lento.

---

## 3. Três bugs que só apareceram ao rodar

| Bug | Sintoma | Causa | Correção |
| :--- | :--- | :--- | :--- |
| 1 | Todos com `pos = None` | `/position` **não estava na lista de endpoints** da timeline | adicionado |
| 2 | Todos sem pneu (`—`, idade 0) | `/stints` **não tem campo de data** — era descartado por falta de timestamp | instante derivado da volta (`lap_start`) |
| 3 | ALO em P22 com gap menor que o P21 | **piloto que abandonou continuava com gap congelado** de 10 min antes | detecção de `OUT` por inatividade (> 120 s) zera os gaps e joga para o fim |

O bug 3 é o mais sério: a torre mostrava um abandono como se estivesse correndo, com gap plausível.
Um pit wall que faz isso é pior que um pit wall vazio.

---

## 4. Métrica C — consistência dos gaps

Finalmente medida. Compara `gap_to_leader` com a soma dos intervalos adjacentes:

```text
lotes = 32 · amostras = 298 · ignorados 1.558 (LAP/None)

erro p50 = 0,065 s
erro p90 = 6,03 s
erro p95 = 7,98 s
```

**Leitura:** os dados são internamente consistentes (p50 de 65 ms), mas há uma cauda longa.

A causa não é erro de cálculo: **os intervalos chegam por piloto, com timestamps
independentes**. Ao montar um retrato num instante `t`, cada linha pode vir de até 1 s
diferente das outras. Quando o gap de dois carros vizinhos se move rápido (batalha por
posição), essa assimetria aparece como erro.

**Consequência para a UI:** a torre deve mostrar os gaps como estão (nunca recalculados
por soma), e o `gap_ahead` não pode ser derivado de `gap_leader` de duas linhas diferentes.

---

## 5. Decisões de projeto que ficaram explícitas

| Decisão | Por quê |
| :--- | :--- |
| Setor "personal" verde em vez de "slower" na 1ª volta | é o melhor pessoal do piloto; a cor segue a convenção da F1 |
| Lapped mostra `None`, não um número | `"+1 LAP"` não é 1 segundo; inventar valor seria pior |
| `OUT` após 120 s sem eventos | abandono silencioso é o pior estado possível numa torre |
| Ordenação: `status, posição, código` | determinística e estável entre frames |

---

## 6. Pendências

| Item | Quando |
| :--- | :--- |
| Setores derivados por splits geográficos (E-01) na torre | Fase 2.1 |
| Compostos no Tier B | não existem na fonte |
| Position só emite em mudança → ordem pode ficar defasada | mitigado por `OUT` |
