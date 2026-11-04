# Resultados dos Experimentos — E-01, E-02, E-03

**Data:** 2026-11-03 · **Ambiente:** Ryzen 5 5600GT (6C/12T), 27,9 GB RAM, sem GPU · Python 3.12.16
**Sessão usada:** Cidade do México 2026, corrida (`session_key=11404`)

---

## Veredito

| ID | Hipótese | Resultado | Impacto |
| :-- | :--- | :--- | :--- |
| **E-01** | Setores derivados com erro p95 ≤ 0,30 s | ✅ **PASSA** — p95 de **0,14 s** | Fase 2 liberada |
| **E-02** | ~10 req/s cabem no rate limit | ❌ **FALHA** — limite real é **3 req/s** | Arquitetura de ingestão precisa mudar |
| **E-03** | Rádio em ≤ 4 s (p95 ≤ 7 s) | ⚠️ **PARCIAL** — p50 3,2 s, p95 8,2 s; qualidade fraca | Pipeline precisa de 2ª passada |

---

## E-01 · Setores derivados — PASSA

**Método.** Para cada volta de 8 pilotos (466 voltas no total), calculou-se o instante exato do split
(`date_start + duration_sector_1`) e projetou-se a posição **interpolada** do carro sobre um centroline
comum. Se o split é um ponto fixo da pista, o arco resultante deve ser idêntico em todas as voltas.

Não é preciso *ground truth*: a dispersão entre 466 voltas é a própria medida de erro.

**Resultado.**

| Split | Arco médio | Desvio robusto (MAD) | Vel. local | Erro p50 | **Erro p95** | Erro p99 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| S1 | 18.785 un | 5,6 m | 265 km/h | 0,051 s | **0,140 s** | 0,186 s |
| S2 | 33.505 un | 5,9 m | 370 km/h | 0,039 s | **0,133 s** | 0,188 s |

Meta era p95 ≤ 0,30 s. **Folga de 2×.**

**Achado crítico: interpolação não é otimização, é requisito.**
A primeira versão usava "amostra mais próxima" (a 3,8 Hz, uma amostra a cada 260 ms):

| Método | Erro p95 S1 | Erro p95 S2 |
| :--- | :--- | :--- |
| Amostra mais próxima | 0,290 s | 0,892 s |
| **Interpolação linear** | **0,140 s** | **0,133 s** |

Ou seja: **6,7× melhor** em S2. Sem interpolar, o E-01 teria reprovado por um artefato de implementação,
não por física.

**Corroboração independente:** o traçado medido deu 4.212 m. O circuito real tem 4.304 m (−2,1%,
compatível com a linha de corrida cortar as zebras). Confirma que a unidade é 1/10 de metro.

**Consequência.** `fidelity.sectors = "derived"` com erro ~0,14 s é suficiente para pintar roxo/verde.
A Fase 2 não depende de feed oficial.

---

## E-02 · Rate limit — FALHA

**O limite real, informado pela própria API:**

```json
{"detail":"Rate limit exceeded. Max 3 requests/second.","error":"Too Many Requests"}
```

**Não são 10 req/s. São 3.** O plano previa ~10 — três vezes acima do teto.

**Comportamento medido:**

| Teste | Resultado |
| :--- | :--- |
| Rajada sem pausa | 429 na **4ª requisição** |
| Cooldown após 429 | **~2 s** |
| Sustentado a 1,0 req/s (20 s) | 20/20 OK · **0% de 429** |
| Sustentado a 2,0 req/s (20 s) | 25% de 429 |
| Sustentado a 2,5 req/s (20 s) | 40% de 429 |
| Ciclando 6 endpoints diferentes a 2,0 req/s | 84% de 429 |

**O limite é por IP e global**, não por endpoint — trocar de endpoint não ajuda.
Latência típica: **p50 ≈ 230 ms**.

**Orçamento realista: 1 req/s sustentado**, com margem. Não 10.

### O que isso quebra

Com 1 req/s distribuído entre 9 endpoints, cada um é consultado a cada **9 segundos**.
O mapa a 10 Hz e a telemetria a 3 Hz — premissas do `ARQUITETURA_TECNICA.md §4` — **não são
alcançáveis por polling**.

### O que continua funcionando

- **Replay**: sem restrição. Lê Parquet local. Fase 1 intacta.
- **Ao vivo degradado**: dá para manter `position` e `intervals` a ~0,5 Hz (atualização a cada 2 s)
  sacrificando telemetria fina. Torre de tempo fica utilizável; mapa fica em "saltos" de 2 s.
- **Telemetria ao vivo**: inviável por polling. Só por SignalR (que exige F1TV) ou não.

### Decisão que sai daqui

> **D-17 — Ingestão ao vivo aceita atualização de 2 s (0,5 Hz por endpoint crítico),
> com `car_data` desativado ao vivo.** O modo replay entrega a fidelidade total.
> SignalR passa a ser a única via para live em alta taxa — e continua opcional.

---

## E-03 · Rádio — PARCIAL

**Método.** 8 clipes reais de `/team_radio` (81 s de áudio no total), convertidos para 16 kHz mono,
transcritos com `faster-whisper` `small`, `int8`, CPU, `vad_filter=True`, `beam_size=1`.

**Latência:**

| Métrica | Meta | Medido | Veredito |
| :--- | :--- | :--- | :--- |
| Fator tempo real (mediana) | — | **0,22×** (4,5× mais rápido que o áudio) | ✅ |
| p50 ponta a ponta | ≤ 4 s | **3,2 s** | ✅ |
| p95 ponta a ponta | ≤ 7 s | **8,2 s** | ❌ |
| Portões de qualidade aprovados | ≥ 90% | **6/8 (75%)** | ⚠️ |

O p95 estourou por **um** clipe (6,5 s de áudio que levou 8,1 s). Os outros 7 ficaram entre 2,3 e 3,4 s.

**Os portões funcionaram.** O clipe de 0,6 s devolveu texto vazio e foi corretamente rejeitado;
o clipe problemático caiu por `avg_logprob = −1,04`. Zero alucinação passou.

**Qualidade — o ponto fraco real.** Em rádio de F1 (comprimido, ruidoso, com efeitos), o modelo `small`
produz texto compreensível mas **erra nomes e números**:

```text
"Okay, Leclerc's been giving a five second penalty. I mean Hamilton's already five seconds behind him."
"And Shah's got the 5 second penalty."          ← deveria ser outro piloto
"Stuart's a basic candidate Charles, this win." ← alucinação parcial
```

Para um pit wall, **nome errado é pior que nenhum texto**.

**Consequências.**

1. A meta `p95 < 7 s` precisa virar `p95 < 10 s` — ou aceitar o outlier.
2. `small` sozinho não é suficiente. As duas passadas (D-16) deixam de ser luxo: `small` exibe,
   `medium` corrige.
3. **Biasing com nomes de pilotos e números do grid** sobe de "recomendado" para **obrigatório**.
4. O portão precisa de uma regra nova: se um nome próprio não estiver no grid da sessão, marcar como
   suspeito — não exibir sem ressalva.

---

## Efeito no plano

| Item | Antes | Depois |
| :--- | :--- | :--- |
| Fase 2 (setores) | bloqueada por E-01 | ✅ **liberada** |
| Fase 4 (live) | "10 req/s" | ❌ **redesenhar** para 1 req/s; D-17 |
| Fase 5 (rádio) | "p95 < 7 s" | ⚠️ ajustar meta + 2ª passada obrigatória |
| Arquitetura §4 | 9 endpoints, 10 req/s | reescrever o orçamento |
| Experimentos abertos | 3 | **0** — incerteza eliminada |

O risco que importava — "os setores derivados funcionam?" — foi respondido que sim, com margem.
O risco que ninguém tinha medido — "quanto a OpenF1 realmente permite" — reprovou e obriga a
redesenhar a ingestão ao vivo, **antes** de escrever o código.

É exatamente para isso que os experimentos existiam.

---

## Artefatos

```text
E:\IdeaForge\_lab\
├── e01_sectors.py / e01b_sectors.py   setores (2 versões: amostra vs interpolação)
├── e02*.py                            rate limit (5 variações até isolar o limite)
├── e03_whisper.py                     rádio
├── e01_result.json / e02_result.json / e03_result.json
└── audio/                             8 clipes baixados + WAVs
```
