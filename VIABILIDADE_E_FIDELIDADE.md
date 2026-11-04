# Viabilidade e Fidelidade — Como Manter Qualidade a Custo Zero

**Versão:** 1.1 · **Data:** 2026-11-03 · **Status:** validado com dados reais
**Documento superior:** [`PLANO_E_DECISOES.md`](PLANO_E_DECISOES.md)

> Este documento resolve os dois bloqueadores identificados no levantamento de ambiente:
> (1) o FastF1 passou a exigir assinatura F1TV em 2026; (2) não há GPU CUDA na máquina.
>
> Conclusão antecipada: **as duas perdas são recuperáveis sem custo**, desde que o projeto
> declare explicitamente o nível de fidelidade de cada sessão.

---

## 1. O princípio: cobertura ≠ fidelidade

O erro do plano original era prometer o mesmo conjunto de dados para qualquer corrida. Não existe.
O acerto é entregar **tudo para cada era**, com fidelidade declarada:

```text
                 ┌──────────────────────────────────────────────┐
  2023 → hoje    │  TIER A · OpenF1                             │
                 │  GPS real · setores · rádio · clima · pneus  │
                 ├──────────────────────────────────────────────┤
  1950 → 2022    │  TIER B · Jolpica + GeoJSON do circuito      │
                 │  gaps, voltas e pit reais · mapa derivado    │
                 └──────────────────────────────────────────────┘
```

O tier aparece no `hello` do WebSocket (`fidelity.tier`), ao lado do nome da sessão, e nunca é
escondido. Num pit wall, declarar a origem do dado é requisito, não desculpa.

---

## 2. Evidência: as fontes gratuitas funcionam (medido em 2026-11-03)

### 2.1 OpenF1 — Tier A

```text
cobertura ......... 619 sessões · 2023-02-23 → 2027-12-12 (inclui agenda futura)
temporada 2026 .... 131 sessões (em curso, última em 06/12/2026)
car_data .......... 33.653 amostras/piloto/corrida · 5,4 MB · 7,6 s  → ~5,6 Hz
location .......... 34.452 amostras/piloto/corrida
team_radio ........ 22 clipes, MP3 público em livetiming.formula1.com/static
laps .............. duration_sector_1/2/3 + segments_sector_1/2/3
```

Dois detalhes descobertos na prática e que entram direto no `openf1.py`:

- **`?limit=` não existe.** Qualquer endpoint com `limit` retorna **404**. Paginação é por `date>=` / `date<=`.
- **`session_key=latest` retorna 422.** Só aceita inteiro.

### 2.2 Jolpica — Tier B

```text
f1/2021/15/results.json ... 200 · 12,4 KB
f1/2021/15/laps.json ...... 200 · 1.025 entradas de volta
f1/2021/15/pitstops.json .. 200 · 3,0 KB
```

Cobre **toda a história** da F1. É o sucessor comunitário do Ergast (descontinuado).

### 2.3 bacinger/f1-circuits — geometria de todas as eras

```text
f1-circuits.geojson ... 113,4 KB · 40 circuitos · licença MIT
exemplo: Albert Park Circuit · 5278 m · aberto em 1953 · primeiro GP 1996
campos: id, Location, Name, opened, firstgp, length, altitude + geometria lat/lon
```

**Este arquivo elimina o risco E-04.** O traçado deixa de ser derivado de GPS ruidoso e passa a ser
geometria autoritativa, disponível para qualquer circuito de qualquer temporada.

---

## 3. Como o mapa funciona sem GPS (Tier B)

### 3.1 Conversão fração de volta → posição

Para cada piloto, em cada volta, o Jolpica fornece `lap_start` e `lap_duration`. Então:

```python
f = (t - lap_start) / lap_duration        # 0..1 dentro da volta
s = S(f)                                   # distância de arco (metros)
pos = centerline_at(s)                     # ponto do GeoJSON
```

### 3.2 O truque de qualidade: perfil de velocidade de referência

Se `S(f) = f * L` (velocidade constante), o carro parece um trilho de trenzinho — anda igual na
curva e na reta. Errado.

**Solução:** construir `S(f)` uma vez por circuito, a partir de **uma única sessão Tier A** no mesmo
circuito, e reutilizar para todas as eras.

```python
def build_speed_profile(session, driver, circuit):
    """Deriva S(f): distância acumulada como função da fração de tempo de volta."""
    samples = []                                   # (f, s) por volta limpa
    for lap in clean_laps(session, driver):
        for t, s_m in progress_series(lap):
            f = (t - lap.start) / lap.duration
            samples.append((f, s_m))
    # S(f) = mediana de s para cada bin de f, depois forçada a ser monotônica
    S = median_by_bin(samples, bins=200)
    return isotonic_cummax(S)                      # garante monotonicidade
```

O resultado é uma curva que desacelera no Mergulho e acelera na Reta Oposta — porque foi medida
ali. Fica em `tracks/{circuit}.json` junto com a geometria, versionada no repo.

Vale para 1994, 2008 ou 2019. A pista é a mesma; o perfil é o mesmo.

### 3.3 Calibração GeoJSON ↔ OpenF1 (Tier A)

O GeoJSON está em lat/lon; a OpenF1 usa um plano local rotacionado. Ajuste por **Procrustes**
(rotação + escala + translação, mínimos quadrados) entre a polilinha do GeoJSON e o centroline
observado na OpenF1:

```python
def fit_transform(geo_pts: np.ndarray, of1_pts: np.ndarray) -> np.ndarray:
    """Retorna matriz 2x3 (rotação+escala+translação) que leva lat/lon -> X/Y OpenF1."""
    A, B = center(geo_pts), center(of1_pts)
    U, _, Vt = np.linalg.svd(A.T @ B)
    R = U @ Vt
    scale = np.trace(np.diag(_)) / (A**2).sum() * len(A)
    return scale * R, B.mean(0) - scale * (A.mean(0) @ R)
```

Uma vez por circuito, guardado no JSON. Depois disso, os dois sistemas convivem e o mapa Tier A
usa o GeoJSON como base — mais bonito e mais estável que o traçado bruto de GPS.

---

## 4. Qualidade do Whisper sem GPU

Seis alavancas, nenhuma exige hardware:

| Técnica | Ganho | Custo |
| :--- | :--- | :--- |
| **`distil-small.en`** no lugar de `small` | ~2× mais rápido, WER equivalente em inglês | zero |
| **Duas passadas**: `small` exibe, `medium` corrige em background | latência baixa **e** texto bom | +1 worker |
| **Biasing** com nomes de pilotos e equipes no prompt | grande queda de erro em nomes próprios | zero |
| **`condition_on_previous_text=False`** + VAD | elimina loops de alucinação | zero |
| **`whisper.cpp` com Vulkan** na Radeon integrada | 2–3× (AMD suportado; não é CUDA) | ~1 dia |
| **Cache por hash do áudio** | rádio repetido = 0 ms | zero |

Com as três primeiras: **1,5–2,5 s por rádio** com qualidade igual ou superior ao plano original.
A meta `p95 < 7 s` deixa de ser apertada.

### Implementação das duas passadas

```python
async def transcribe_two_pass(path: Path) -> AsyncIterator[str]:
    fast = await run_whisper(path, model="distil-small.en")   # emite em ~1,2 s
    yield fast.text                                            # UI já mostra
    refined = await run_whisper(path, model="medium")          # ~6 s, background
    if refined.text != fast.text:
        yield refined.text                                     # UI atualiza com badge "revisado"
```

A UI marca o texto corrigido. O usuário vê algo imediatamente **e** termina com a melhor versão.

---

## 5. Blindagem: arquivar enquanto é grátis

O risco maior não é hoje — é o acesso fechar. Foi exatamente o que aconteceu com o FastF1 em 2026
(v3.9.0 passou a exigir F1TV). A OpenF1 pode ser a próxima.

**Mitigação:** acervo local em Parquet.

```text
1 corrida Tier A completa ...  108 MB JSON  →  ~10 MB Parquet
5 GPs por temporada .........  ~50 MB/ano
10 temporadas ...............  ~500 MB
```

Com 401 GB livres em `E:`, o custo é irrelevante. O `tools/archive.py` baixa e converte sessões
escolhidas; o replay lê do arquivo local **antes** de tentar a rede.

Depois disso, o projeto deixa de ser "depende da OpenF1 estar de pé" e passa a ser "tem acervo
próprio, com a rede como bônus".

---

## 6. O que cada tier entrega

| Recurso | Tier A (2023+) | Tier B (1950–2022) |
| :--- | :--- | :--- |
| Posições, gaps, intervalos | ✅ GPS real | ✅ exato (dados oficiais) |
| Ritmo e tempos de volta | ✅ | ✅ |
| Mapa 2D | ✅ GPS + GeoJSON | ✅ derivado + perfil de referência |
| Compostos e idade de pneu | ✅ | ❌ Jolpica não tem |
| Setores | ✅ (pós-volta) / derivado | ❌ |
| Rádio traduzido | ✅ | ❌ não existe áudio público |
| Clima | ✅ | ❌ |
| Pit stops | ✅ | ✅ (duração oficial) |
| Race control | ✅ | ⚠️ parcial (bandeiras por resultado) |

Campos ausentes aparecem como `—` com tooltip do motivo. **Nunca** como dado inventado.

---

## 7. Custo total

| Item | Plano original | Agora |
| :--- | :--- | :--- |
| Replay histórico | FastF1 + assinatura F1TV | **R$ 0** — OpenF1 (A) + Jolpica (B) |
| Traçado dos circuitos | derivado de GPS | **R$ 0** — GeoJSON MIT |
| Transcrição | GPU | **R$ 0** — distil + duas passadas |
| Tradução | Gemini free tier | **R$ 0** |
| TTS | `edge-tts` instável | **R$ 0** — Piper local |
| **Total** | assinatura + GPU | **R$ 0** |

Único custo real: **+6 h de desenvolvimento** (adapter Tier B + perfil de referência + calibração).

---

## 8. Impacto no plano

| Item | Antes | Depois |
| :--- | :--- | :--- |
| `TrackBuilder` | deriva traçado do GPS | importa GeoJSON + calibra com Procrustes |
| Replay | 1 adapter (FastF1) | **2 adapters**: `OpenF1Replay` (A) / `JolpicaReplay` (B) |
| Risco E-04 | traçado impreciso | **eliminado** — geometria autoritativa |
| Cobertura | 2023+ | **1950+** |
| FastF1 | espinha dorsal | **opcional**, só para pré-2023 com assinatura |
| Esforço extra | — | +6 h |

### Efeito nos experimentos

| ID | Antes | Agora |
| :--- | :--- | :--- |
| E-01 setores derivados | bloqueia Fase 2 | **mantido** — ainda necessário no Tier A |
| E-02 rate limit | bloqueia Fase 4 | **mantido** — e já parcialmente respondido (§2.1) |
| E-03 latência do rádio | bloqueia Fase 5 | **facilitado** — meta `p95 < 7 s` folgada |
| E-04 estabilidade do mapa | bloqueia Fase 3 | **eliminado** — GeoJSON resolve a geometria |

Restam **3 riscos**, todos medidos em horas e nenhum capaz de inviabilizar o projeto.

---

## 9. Decisões decorrentes

| ID | Decisão | Status |
| :--- | :--- | :--- |
| D-11 | OpenF1 é a fonte única do Tier A | fechada |
| D-12 | Jolpica + GeoJSON habilitam o Tier B (1950–2022) | fechada |
| D-13 | FastF1 rebaixado a opcional (só pré-2023 com F1TV) | fechada |
| D-14 | `fidelity.tier` obrigatório no contrato do WebSocket | fechada |
| D-15 | Acervo local em Parquet desde a Fase 1 | fechada |
| D-16 | Whisper: `distil-small.en` + segunda passada `medium` | fechada |

---

## 10. Riscos que permanecem

| Risco | Mitigação |
| :--- | :--- |
| OpenF1 perder acesso (como o FastF1) | Acervo local em Parquet (§5) |
| Jolpica mudar schema | Validação Pydantic na borda + teste de contrato com fixture |
| `whisper.cpp` Vulkan não performar na APU | Fallback imediato para `distil-small.en` em CPU |
| Perfil `S(f)` impreciso em circuito muito alterado | Versionar por `circuit + ano` quando houver mudança de layout |
