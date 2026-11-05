# F1 PitWall Live — Arquitetura Técnica e Soluções

**Versão:** 1.1 · **Data:** 2026-11-03 · **Status:** vigente
**Documento superior:** [`PLANO_E_DECISOES.md`](PLANO_E_DECISOES.md) · **Fontes:** [`VIABILIDADE_E_FIDELIDADE.md`](VIABILIDADE_E_FIDELIDADE.md)

> Documento de decisões: resolve, um por um, os riscos levantados na análise do `NOTES.md`.
> Regra: **nenhuma solução abaixo depende do SignalR**. Ele é opcional em todo o desenho.

---

## 0. Princípios que governam o resto

1. **Um relógio, um índice.** Todo componente lê `t_session`. Nenhum componente conhece "live" vs "replay".
2. **A fonte de dados é plugável.** `LiveSource` é um Protocol. OpenF1, SignalR e Replay implementam a mesma interface.
3. **Degradação explícita.** A UI sabe o que não tem e mostra isso, em vez de fingir.
4. **Nada bloqueia o broadcast.** Áudio, LLM e download vivem em workers separados.
5. **Dado bruto nunca é descartado silenciosamente.** Ring buffer quente + Parquet frio.

---

## 1. Contrato de dados (a fundação — Fase 0)

WebSocket em `ws://127.0.0.1:8000/ws`, protocolo JSON (com opção binária msgpack depois).
Todo evento carrega `t` = tempo de sessão em segundos (float).

### Servidor → Cliente

```ts
type ServerMsg =
  | { kind: "hello"; t: number; session: SessionMeta; roster: Driver[]; track: TrackMeta | null; fidelity: Fidelity; span: Span | null }
  | { kind: "clock"; t: number; rate: number; playing: boolean }
  | { kind: "positions"; t: number; cars: CarPos[] }          // ~10 Hz
  | { kind: "timing"; t: number; rows: TowerRow[] }            // ~3 Hz
  | { kind: "telemetry"; t: number; window: TelemetryWindow }  // sob demanda
  | { kind: "radio"; t: number; item: RadioItem }
  | { kind: "race_control"; t: number; event: RaceControlEvent }
  | { kind: "weather"; t: number; w: Weather }
  | { kind: "health"; sources: SourceHealth[] };

interface Span {
  start: number;
  end: number;
}

interface CarPos {
  n: number;      // driver_number
  x: number; y: number;  // coords brutas OpenF1
  p: number;      // progresso normalizado 0..1 no traçado  ← chave da suavização
  pit: 0 | 1;
  drs: 0 | 1 | 8 | 10 | 12 | 14;
  // NÃO enviamos velocidade/gear aqui. Isso vai no canal de telemetria.
}

interface TowerRow {
  n: number; code: string;
  pos: number | null;
  gap_leader: number | null;   // segundos, já parseado
  gap_ahead: number | null;
  lap: number;
  compound: "S" | "M" | "H" | "I" | "W" | null;
  tyre_age: number;
  last_lap: number | null;
  sectors: (number | null)[];   // [S1,S2,S3] da última volta fechada
  sector_state: ("best" | "personal" | "slower" | "running" | "none")[];
  in_pit: 0 | 1;
  status: "RUN" | "OUT" | "DNS" | "DSQ";
}

interface Fidelity {
  tier: "A" | "B";                         // ← A: OpenF1 (2023+) · B: Jolpica+GeoJSON
  sectors: "exact" | "derived" | "none";   // ← ver §5
  telemetry_hz: number;                    // 0 no Tier B
  radio: boolean;
  drs: boolean;
  tyre: boolean;
}
```

### Cliente → Servidor (comandos)

```ts
type ClientMsg =
  | { kind: "seek"; t: number }
  | { kind: "play" } | { kind: "pause" } | { kind: "rate"; x: number }
  | { kind: "sub_telemetry"; drivers: number[]; frm: number; to: number }
  | { kind: "ask"; text: string };
```

> `frm` e não `from`: o campo é desserializado por Pydantic, e `from` é palavra
> reservada em Python. A implementação em `contracts.py` é a fonte de verdade.

### Telemetria — resposta do canal sob demanda

```ts
interface TelemetrySeries {
  n: number;              // driver_number
  t: number[];            // segundos de sessão, decimado para ≤ 400 pontos
  speed: number[]; throttle: number[]; brake: number[]; gear: number[];
}

interface Telemetry {
  kind: "telemetry";
  frm: number; to: number;
  series: TelemetrySeries[];   // vazio se o piloto não tem dados na janela
}
```

**Por que sob demanda:** os 22 carros a 5,6 Hz dariam ~400 KB/s. Uma janela de 90 s
para 2 pilotos é ~8 KB — e é exatamente o que o gráfico precisa.

### Endpoints HTTP

| Rota | Devolve |
| :--- | :--- |
| `GET /health` | estado do runner + `sources` (lag por fonte) + `clients` |
| `GET /track` | centroline em metros (`xy`), `length_m`, `splits_m` — 404 se não houver traçado |
| `WS /ws` | o contrato acima; envia `hello` + snapshot + clock ao conectar |


**Por que isso resolve:** com `fidelity` no `hello`, a Fase 2 sabe na largada se deve pintar setores ou mostrar "—". Sem isso, a UI quebra silenciosamente em sessão 2021.

---

## 2. Session Clock (a peça ausente)

Uma classe, duas implementações, um índice.

```python
class Clock(Protocol):
    def now(self) -> float: ...        # segundos de sessão
    def playing(self) -> bool: ...
    def rate(self) -> float: ...

class LiveClock:
    """t = wall_clock - session_start + offset_de_correcao"""
    def now(self) -> float:
        return (time.time() - self.t0) + self.offset

class ReplayClock:
    """t avança com rate; seek rearranja t0."""
    def now(self) -> float:
        if not self._playing:
            return self._t
        return self._t + (time.monotonic() - self._t0) * self._rate
```

### Índice temporal (lookup O(log n))

```python
class TimeSeries:
    """arrays numpy ordenados por tempo — busca binária, zero pandas no hot path."""
    __slots__ = ("t", "v")
    def at(self, t: float):               # último valor <= t
        i = int(np.searchsorted(self.t, t, side="right")) - 1
        return None if i < 0 else self.v[i]
    def between(self, a: float, b: float):
        i, j = np.searchsorted(self.t, [a, b])
        return self.t[i:j], self.v[i:j]
```

**Regra de ouro:** o loop de broadcast nunca faz `SELECT`, nunca faz I/O, nunca faz `await` de rede. Ele só lê arrays em memória e faz `send`. É o que garante 10 Hz estáveis.

---

## 3. Camada de dados: quente + frio

| Camada | Onde | Retenção | Uso |
| :--- | :--- | :--- | :--- |
| **Quente** | `deque` de numpy arrays em RAM | últimos 10 min | broadcast, gráficos ao vivo |
| **Frio** | Parquet por `session_key/endpoint` | sessão inteira | replay, análise pós-corrida, IA |
| **Derivado** | `tracks/*.json`, `roster.json` | permanente, versionado no repo | mapa, splits, cores |

Um dia de GP ≈ 20 carros × **5,6 Hz** × 2 h ≈ **673k amostras** de `car_data` (~108 MB em JSON, ~10 MB em Parquet com dicionário de colunas). **Não é problema** se você decidir isso agora, e é um desastre se decidir depois.

```python
# gravação incremental, sem travar o loop
async def persist_worker(q: asyncio.Queue):
    buf = []
    while True:
        buf.append(await q.get())
        if len(buf) >= 5000:
            df = pd.DataFrame(buf)
            df.to_parquet(path, partition_cols=["session_key", "endpoint"])
            buf.clear()
```

---

## 4. Rate limit da OpenF1 → "Single-flight Aggregated Poller"

**Problema:** 20 pilotos × 4 endpoints × 5,6 Hz = **~450 req/s**. Inviável.

> ⚠️ **Medido em 2026-11-03 (E-02): o limite real é 3 req/s por IP, global — não 10.**
> Sustentado, só **1 req/s** passa sem 429; 2 req/s produz 25% de erro. Cooldown ≈ 2 s.
> Isso rebaixa a meta de live para **0,5 Hz por endpoint crítico** (D-17) e tira `car_data`
> do modo ao vivo. As frequências da tabela abaixo valem para **replay e backfill**, não para live.
> Ver `RESULTADOS_EXPERIMENTOS.md §E-02`.

**Solução:** um poller por endpoint, **sem filtro de piloto**, com orçamento adaptativo.

```python
ENDPOINTS = {
    # endpoint        Hz alvo  prioridade  filtro incremental
    "intervals":     (2.0,    0),          "date>=",
    "position":      (2.0,    0),          "date>=",
    "race_control":  (0.5,    0),          "date>=",
    "laps":          (0.5,    1),          "date>=",
    "stints":        (0.2,    1),          "date>=",
    "pit":           (0.2,    1),          "date>=",
    "weather":       (0.1,    2),          "date>=",
    "car_data":      (3.0,    3),          "date>=",
    "location":      (3.0,    3),          "date>=",
}
```

> **Polling ≠ taxa do dado.** A OpenF1 devolve *todas* as amostras desde o último `date` visto.
> Pollar `car_data` a 3 Hz não descarta nada de um fluxo de 5,6 Hz — cada resposta traz o lote
> acumulado. A frequência da tabela acima é a de **busca**, não a de dados.

Regras de implementação:

1. **`date>=` incremental.** Cada endpoint guarda `last_seen_date`; a próxima request pede só o delta. Isso corta 95% do tráfego depois do primeiro fetch.
2. **Dedupe por `date`.** A OpenF1 devolve o mesmo ponto duas vezes na fronteira da janela. Use `dict`/`set` por `(driver_number, date)`.
3. **Token bucket único** (ex.: 3 req/s, alvo 60% de uso). Quando o bucket aperta, **derrube da prioridade mais alta para a mais baixa** — `car_data` cai para 1 Hz antes de `intervals` cair para 1.8 Hz. Timing é mais importante que telemetria fina.
4. **Backoff dedicado no 429.** `Retry-After` quando existir; senão exponencial 1→2→4→8s com jitter. Nunca retry imediato (piora o banramento).
5. **Circuit breaker por endpoint.** 5 falhas → abre por 30 s → testa 1 request. Estado vai pro `health` do WS.
6. **Backfill na reconexão.** Se `intervals` ficou 40 s fora, refaça o delta com `date>=` do último ponto conhecido — o dado não se perde, é histórico.

**Resultado:** ~10 req/s no total, dentro do limite, com `car_data` degradando graciosamente.

---

## 5. Setores ao vivo sem feed oficial → **splits geográficos calibrados**

O problema do §3.1 da análise: `/laps` só entrega `duration_sector_*` **depois** da volta fechar. Mas você tem `/location` a **5,6 Hz**. Setor é só **um ponto fixo no espaço**. Então dá para reconstruir.

### 5.1 Calibração (uma vez por circuito, offline)

Setores da F1 são pontos fixos do traçado. Para descobrir a *distância de arco* de cada split:

```python
# 1. para uma volta fechada, você tem lap_start_date + durations dos setores
t_s1 = lap_start + lap["duration_sector_1"]
t_s2 = t_s1 + lap["duration_sector_2"]

# 2. converta os instantes em progresso de arco, usando o histórico de /location
s1_dist = progress_at(t_s1)   # distância acumulada no traçado naquele instante
s2_dist = progress_at(t_s2)
```

Repita para 20 voltas × 5 pilotos, pegue a **mediana** de `s1_dist` e `s2_dist` (robusto a outliers de GPS). Grave em `tracks/{circuit}.json`:

```json
{
  "circuit_short_name": "Interlagos",
  "centerline": [[x, y], ...],
  "cumdist": [0.0, 12.3, ...],
  "splits": [412.7, 1893.2],
  "drs_zones": [[2210.0, 2580.0], [3701.0, 4012.0]],
  "pit_lane": { "entry": 4180.0, "exit": 340.0 },
  "ref_lap_time": 72.486
}
```

### 5.2 Em tempo real

```python
def sector_state(prog_m: float, splits: list[float], L: float) -> int:
    if prog_m < splits[0]:  return 0
    if prog_m < splits[1]:  return 1
    return 2

# detecção de fechamento de setor:
# quando o índice muda de k para k+1, o setor k fechou em t_cross.
# interpole t_cross entre as duas amostras de location para precisão sub-sample.
```

### 5.3 Fidelidade resultante

| Fonte | `fidelity.sectors` | Precisão do setor |
| :--- | :--- | :--- |
| SignalR (oficial) | `exact` | ±0.001 s |
| OpenF1 + splits calibrados | `derived` | **±0.05–0.15 s** *(medido: p95 = 0,14 s)* |
| OpenF1 sem calibração | `none` | só volta fechada |

±0.1 s é suficiente para pintar roxo/verde. O que **não** dá para fazer é usar isso para decidir volta mais rápida oficial — e a UI não deve.

A mesma técnica gera de graça: **zonas de DRS** (a partir de `car_data.drs >= 10`), **pit lane** (a partir de `/pit` + location). Um script, três features.

---

## 6. Render 60 fps sem jitter → **projeção no centerline**

**Problema duplo:** (a) 5,6 Hz de dado é pouco para 60 fps; (b) GPS de F1 tem ruído de ~1–3 m, então as bolinhas "tremem" mesmo com interpolação linear.

**Solução em duas partes:**

### 6.1 Interpolação por arco, não por reta

Nunca interpole X/Y entre dois pontos (a corda corta a curva). Interpole **`p` (progresso de arco)** e recupere X/Y do centerline:

```ts
function render(nowT: number) {
  for (const car of cars) {
    const a = prevSample(car), b = nextSample(car);
    const k = clamp01((nowT - a.t) / (b.t - a.t));
    const p = lerpAngle(a.p, b.p, k);            // cuidado com wrap 1→0
    const [x, y] = centerlineAt(p);              // carro SEMPRE sobre a pista
    drawCar(car, x, y);
  }
  requestAnimationFrame(render);
}
```

Isso resolve os dois problemas de uma vez: o carro nunca sai do traçado, e o ruído de GPS é eliminado porque `p` é uma grandeza suavizada (aplique um filtro de Kalman 1D ou EMA sobre `p` a 10 Hz).

### 6.2 Dois canais separados

| Canal | Taxa | Conteúdo |
| :--- | :--- | :--- |
| `positions` | 10 Hz | `[n, x, y, p, pit, drs]` — payload minúsculo |
| `telemetry` | **sob demanda** | janela de 2 voltas, só dos 2 pilotos selecionados |

**Nunca** transmita telemetria dos 20 carros continuamente. O gráfico comparativo pede `sub_telemetry` e recebe uma janela; ao dar `seek`, pede outra. É a diferença entre 4 KB/s e 400 KB/s.

Bônus: se quiser, serialize `positions` como `Float32Array` binário — 20 carros × 6 floats = 480 bytes/frame. A 10 Hz dá **4.8 KB/s**.

---

## 7. Gráficos → uPlot + LTTB

Recharts está fora. `uPlot` desenha em canvas, faz 100k pontos sem suar, e tem API de `setData` incremental.

```ts
const u = new uPlot(opts, data, el);
// a cada novo pacote de telemetria:
u.setData([times, speedVER, speedNOR], false);  // false = sem rescale completo
```

Para janelas longas, **decimação LTTB** (Largest-Triangle-Three-Buckets) no servidor: 2000 pontos por canal, preservando picos de velocidade/frenagem. 100× menos banda, visualmente idêntico.

---

## 8. Rádio → pipeline com fila, VAD e portões de qualidade

### 8.1 Arquitetura

```
[poller /team_radio 2s] → dedupe por URL
        ↓ asyncio.Queue
[worker: download mp3] → [ffmpeg: 16k mono wav] → [VAD silero]
        ↓
[faster-whisper small/int8, language="en", beam=1]
        ↓ portão de qualidade (ver 8.3)
[hash do áudio] → cache SQLite? → se miss:
        ↓
[Gemini Flash: tradução com glossário F1]
        ↓
[WS: radio event] → [UI: card]
```

### 8.2 Orçamento de latência realista

| Etapa | CPU (int8/small) | GPU (float16/medium) |
| :--- | :--- | :--- |
| download mp3 | 200 ms | 200 ms |
| ffmpeg + VAD | 150 ms | 150 ms |
| transcrição | 1200–2500 ms | 300–600 ms |
| Gemini Flash | 700–1100 ms | 700–1100 ms |
| **total** | **~2.5–4 s** | **~1.5–2 s** |

Está bom para rádio de equipe. O importante é não prometer "instantâneo" na UI: mostre o card com estado `transcrevendo → traduzindo → pronto`.

### 8.3 Portões anti-alucinação (obrigatórios)

```python
ACCEPT = lambda seg: (
    0.8 <= seg.duration <= 30.0
    and seg.no_speech_prob < 0.55
    and seg.avg_logprob > -1.0
    and seg.compression_ratio < 2.4          # texto repetitivo = alucinação
    and not is_repetition(seg.text)          # n-gramas repetidos
    and len(seg.text.split()) >= 3
)
```

Se falhar: **descarte silencioso** (não mostre transcrição ruim — pior que nada).
Se o Gemini falhar: mostre o inglês original com badge e siga.

### 8.4 Glossário no prompt (gírias de F1 quebram tradução genérica)

```
undercut, overcut, dirty air, slipstream, box box, graining, blistering,
marbles, cliff, DRS train, tow, out lap, in lap, deg, primes, options,
plank, porpoising, marbles off line, lift and coast
```

Sem glossário, "box box" vira "caixa caixa" e o projeto perde a graça.

### 8.5 TTS — não use `edge-tts` no caminho crítico

`edge-tts` é endpoint não oficial de um serviço da Microsoft: sem SLA, com rate limit e risco de bloqueio. Se quiser voz:

- **Piper** (local, ONNX, ~50 ms/frase, offline, determinístico) — recomendado.
- **Kokoro** (melhor qualidade, ~300 ms em CPU) — se quiser naturalidade.
- `edge-tts` só como opção experimental atrás de flag.

E voz é **opt-in por padrão desligado**. Um pit wall que fala sozinho às 15h de domingo é hostil.

---

## 9. Matriz de capacidades por fonte

```python
CAPS = {
    # (fonte, ano_de, ano_até): capacidades
    ("openf1",  2023, 2026): dict(tier="A", telemetry=True,  location=True,  radio=True,  sectors="derived", weather=True),
    ("jolpica", 1950, 2022): dict(tier="B", telemetry=False, location=False, radio=False, sectors="none",    weather=False),
    ("fastf1",  2018, 2026): dict(tier="A", telemetry=True,  location=True,  radio=False, sectors="exact",   weather=True),  # exige F1TV
    ("signalr", 2018, 2026): dict(tier="A", telemetry=True,  location=True,  radio=True,  sectors="exact",   weather=True),  # só com F1TV
}
```

`hello.fidelity` é computado daqui. A UI desabilita rádio em sessão pré-2023, mostra "setores: derivados" como tooltip, e não mente.

---

## 10. Identidade de piloto → `roster.json` único

```python
@dataclass(frozen=True)
class Driver:
    number: int
    code: str          # "VER"
    name: str          # "Max Verstappen"
    team: str          # "Red Bull Racing"
    color: str         # "#3671C6"  ← cor da equipe, hex
```

Carregado **uma vez** no início da sessão via `/drivers` + tabela estática de cores. Toda a UI consome `roster[number]`. Zero `if driver == 1` no código.

FastF1 devolve `DriverNumber` como string e às vezes sem cor → o mesmo `Driver` é montado por um adapter. Ponto único de divergência.

---

## 11. Track Builder (script offline, roda 1× por circuito)

Problema do §3.8: o traçado não pode ser gerado em runtime — e derivá-lo de GPS ruidoso era frágil.

**Decisão (v1.1):** a geometria vem do **`bacinger/f1-circuits`** (40 circuitos, GeoJSON, MIT), que é autoritativa e cobre todas as eras. O GPS da OpenF1 serve apenas para **calibrar** o sistema de coordenadas e extrair o perfil de velocidade.

```bash
python -m tools.build_track --circuit interlagos --calibrate-session 9839
```

Passos:
1. Carregue a polilinha do circuito no GeoJSON.
2. Projete lat/lon para o plano local (equirretangular em torno do centroide).
3. **Calibre** com Procrustes: ajuste rotação + escala + translação entre o GeoJSON e o centroline observado na OpenF1 (`VIABILIDADE_E_FIDELIDADE.md §3.3`).
4. Extraia o **perfil de velocidade de referência** `S(f)` de uma volta limpa (`§3.2` do mesmo documento).
5. **Calibre os splits** de S1/S2 (§5.1 deste documento).
6. Gere `drs_zones` e `pit_lane` a partir de `car_data.drs` e `/pit`.
7. Grave `tracks/{circuit}.json` (≈ 25 KB) **commitado no repo**.

Circuitos sem sessão Tier A (pré-2023 e pistas desativadas) usam apenas a geometria GeoJSON e um perfil genérico — o Tier B continua funcionando.

Regra: o app **nunca** busca traçado na rede. Se o arquivo não existe, o mapa mostra um erro claro com o comando a rodar — não tenta adivinhar.

---

## 12. SignalR → adapter isolado, nunca no caminho crítico

```python
class LiveSource(Protocol):
    async def start(self, session_key: int) -> None: ...
    async def events(self) -> AsyncIterator[RawEvent]: ...
    @property
    def capabilities(self) -> Capabilities: ...

class OpenF1Source(LiveSource): ...     # Tier A — live e histórico 2023+
class JolpicaSource(LiveSource): ...     # Tier B — histórico 1950–2022
class ReplaySource(LiveSource): ...      # replay local (Parquet / fixture)
class SignalRSource(LiveSource): ...     # experimental, opt-in
```

Regras:
- Selecionado por `SOURCE=openf1|replay|signalr` no `.env`.
- `SignalRSource` é **spike de 1 dia**, isolado, com circuit breaker: se cair, cai para OpenF1 e emite `health` vermelho.
- Zero código de UI conhece o SignalR.
- Documente explicitamente: login de assinante F1TV, ToS, e "pode parar de funcionar sem aviso".

---

## 13. Testes → replay determinístico

O maior ativo do projeto é poder rodar a mesma sessão 500 vezes e comparar.

```python
# tests/fixtures/interlagos_2024_r.json.gz  — respostas HTTP gravadas
# gravador:
python -m tools.record --session-key 9159 --out fixtures/interlagos_2024_r.json.gz

# teste:
def test_tower_gap_at_lap_30():
    clock = FakeClock()
    app = replay("fixtures/interlagos_2024_r.json.gz", clock)
    clock.seek(t=1830)
    rows = app.tower.snapshot()
    assert rows[0].code == "VER"
    assert abs(rows[1].gap_ahead - 2.431) < 0.01
```

Testes obrigatórios:
- Parser de gap: `"+1.234"`, `"+1 LAP"`, `"1:02.334"`, `null`, `""`.
- Idade de pneu: stint com troca, com SC, com abandono.
- Janela de pit: cenário sintético com perda de 20 s.
- Splits: progresso calculado bate com split calibrado ±0.15 s.
- Portões do Whisper: feed com silêncio → zero eventos.

---

## 14. Observabilidade mínima

Um endpoint `/health` e um painel de 4 números no rodapé do app:

| Métrica | Alerta |
| :--- | :--- |
| `lag_ms` por endpoint (agora − último `date`) | > 5000 ms fica amarelo, > 15000 vermelho |
| `queue_depth` do pipeline de rádio | > 10 itens = worker travado |
| `ws_drops` | > 0 no último minuto |
| `req_bucket_usage` | > 0.9 = prestes a tomar 429 |

Sem isso, um GP "travado" é indistinguível de um GP com bandeira vermelha.

---

## 15. Legal — decisão consciente

- Uso **local e pessoal**. Não publicar.
- Não redistribuir áudio de rádio nem transcrições.
- Cache de áudio em disco local, fora de qualquer servidor público.
- OpenF1 é comunitário e não oficial — crédito visível na UI.
- F1TV/SignalR só com a própria conta de assinante, e ciente de que viola os ToS.

Isso não é pessimismo: é o que permite o projeto existir sem virar um problema.

---

## 16. Estrutura de repositório

```text
f1-telemetry-pitwall-live/
├── backend/
│   ├── app/
│   │   ├── main.py                # FastAPI, /ws
│   │   ├── clock.py               # LiveClock, ReplayClock  ← §2
│   │   ├── contracts.py           # Pydantic: ServerMsg/ClientMsg  ← §1
│   │   ├── index.py               # TimeSeries               ← §2
│   │   ├── sources/
│   │   │   ├── base.py            # LiveSource Protocol       ← §12
│   │   │   ├── openf1.py          # poller + rate budget      ← §4
│   │   │   ├── replay.py
│   │   │   └── signalr.py         # experimental
│   │   ├── domain/
│   │   │   ├── roster.py          # Driver                   ← §10
│   │   │   ├── tower.py           # gaps, pneus, setores      ← §5
│   │   │   ├── strategy.py        # undercut                 ← §17
│   │   │   └── track.py           # centerline, progress      ← §11
│   │   ├── radio/
│   │   │   ├── worker.py          # fila                      ← §8
│   │   │   ├── transcribe.py      # portões de qualidade
│   │   │   └── translate.py       # glossário
│   │   ├── storage.py             # hot ring / Parquet        ← §3
│   │   └── health.py
│   ├── tools/
│   │   ├── build_track.py         # ← §11
│   │   └── record.py              # ← §13
│   └── tests/
├── frontend/
│   └── src/
│       ├── ws/client.ts           # reconexão + backpressure
│       ├── clock/useSessionClock.ts
│       ├── components/TrackMapCanvas.tsx   # ← §6
│       ├── components/TelemetryCompare.tsx # uPlot ← §7
│       └── components/TimingTower.tsx
├── data/tracks/*.json             # ← §11, versionado
├── data/roster/*.json             # ← §10
└── docs/ARQUITETURA_TECNICA.md    # este arquivo
```

---

## 17. Undercut predictor — heurística honesta

O erro clássico é vender número exato. Faça premissa explícita na UI.

```python
def pit_window(driver, lap, session) -> dict:
    base_loss   = circuit.pit_loss_s          # ex.: 21.0 s
    sc_factor   = 0.52 if session.sc else 1.0 # SC/VSC quase metade
    loss        = base_loss * sc_factor
    deg         = driver.tyre_degradation_s_per_lap   # últimos 5 stint
    new_tyre    = 0.55                               # ganho por volta com pneu novo
    crossover   = loss / max(deg - new_tyre, 0.05)    # voltas até pagar o pit
    return {
        "lose_position_to": predicted_rejoin_gap(driver, loss),
        "undercut_gain_s":  session.rivals[0].deg * 2 - loss,
        "crossover_laps": crossover,
        "confidence": "low" if driver.stint_laps < 5 else "medium",
        "assumptions": [f"pit_loss={loss:.1f}s", f"deg={deg:.3f}s/lap"],
    }
```

A UI **mostra as premissas**. Um pit wall que diz "faça o pit agora" sem mostrar a conta é um pit wall em que ninguém confia.

---

## 18. Mapa desafio → solução

| # | Desafio (análise) | Solução | Onde |
| :--- | :--- | :--- | :--- |
| 3.1 | Setores ao vivo indisponíveis | Splits geográficos calibrados, `±0.1 s` | §5 |
| 3.2 | Rate limit inviável | Poller único agregado + `date>=` + budget adaptativo | §4 |
| 3.3 | 60fps no WS | 2 canais (10 Hz posição / telemetria sob demanda) + rAF | §6 |
| 3.4 | Whisper lento/alucina | Fila + VAD + 6 portões de qualidade + cache | §8 |
| 3.5 | Cobertura histórica | Matriz de capacidades → `fidelity` no `hello` | §9 |
| 3.6 | SignalR frágil | Protocol `LiveSource`, opt-in, circuit breaker | §12 |
| 3.7 | Recharts engasga | uPlot + decimação LTTB | §7 |
| 3.8 | Traçado em runtime | Track Builder offline sobre GeoJSON (MIT) + Procrustes | §11 |
| 3.9 | Identidade de piloto | `roster.json` único + adapter | §10 |
| 4 | Sem relógio de sessão | `Clock` + `TimeSeries` com busca binária | §2 |
| — | Sem persistência | Hot ring + Parquet | §3 |
| — | Sem testes | Gravador de fixtures + replay determinístico | §13 |
| — | Sem observabilidade | `/health` + 4 métricas | §14 |
| — | Riscos legais | Local-only, sem redistribuição | §15 |
| — | Undercut enganoso | Premissas visíveis + confiança | §17 |

---

## 19. Ordem de execução (revisada)

| Fase | Entrega | Critério de "pronto" |
| :--- | :--- | :--- |
| **0** | `contracts.py`, `clock.py`, `index.py`, fixture gravada | `pytest` verde sem rede |
| **1** | `ReplaySource` + CLI que emite no ritmo correto | roda 1 volta de Interlagos e termina |
| **2** | `TimingTower` + status bar + `hello.fidelity` | gaps e pneus corretos vs fixture |
| **3** | `build_track.py` + `TrackMapCanvas` + `TelemetryCompare` | 60 fps estáveis, carro não sai da pista |
| **4** | `OpenF1Source` ao vivo | troca só o clock; app idêntico |
| **5** | Pipeline de rádio | 1 rádio traduzido em < 4 s, zero alucinação |
| **6** | `strategy.py` + chat IA | premissas visíveis |
| — | SignalR | spike, descartável |
