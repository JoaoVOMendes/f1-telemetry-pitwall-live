# Esboço do Projeto — Interface e Estrutura de Arquivos

**Versão:** 1.0 · **Data:** 2026-11-03 · **Status:** proposta visual (sem código)

> ![Esboço da interface](assets/esboco_ui.png)
>
> Render acima: layout alvo 1600×900. Traçado do circuito é **esquemático** — a geometria real
> virá do GeoJSON na Fase 3.

---

## 1. Grade da tela

A tela é um CSS Grid de 3 colunas × 2 linhas, com barra superior fixa.

```text
┌──────────────────────────────────────────────────────────────────────┐
│ TOP BAR · 62 px — bandeira · GP · volta · clima · tier · relógio     │
├────────────┬───────────────────────────────────────┬─────────────────┤
│ TIMING     │ MAPA 2D                               │ ENGENHEIRO IA   │
│ TOWER      │                                       │                 │
│ 284 px     │ flex (≈ 988 px)                       │ 268 px          │
│            │                                       │                 │
│ 1fr altura │                                       │                 │
├────────────┴───────────────────────────────────────┴─────────────────┤
│ TELEMETRIA COMPARATIVA · 212 px                                      │
└──────────────────────────────────────────────────────────────────────┘
```

```css
.grid {
  display: grid;
  grid-template-columns: 284px 1fr 268px;
  grid-template-rows: 62px 1fr 212px;
  grid-template-areas:
    "top   top   top"
    "tower  map  eng"
    "tel   tel   tel";
  gap: 12px;
  padding: 12px;
  height: 100vh;
}
```

**Resolução mínima:** 1440×900. Abaixo de 1280 px de largura, a coluna do Engenheiro colapsa em
gaveta e a telemetria vira aba.

---

## 2. Anatomia dos painéis

| Painel | Conteúdo | Atualização | Origem do dado |
| :--- | :--- | :--- | :--- |
| **Top bar** | Bandeira/SC, nome do GP, volta, ar/pista/umidade, tier + fonte, relógio de replay | 1 Hz | `/race_control`, `/weather`, `clock` |
| **Timing Tower** | 20 pilotos: pos, código, equipe, gap, composto, idade, setores | 3 Hz | `/intervals`, `/position`, `/stints`, `/laps` |
| **Mapa 2D** | Traçado, 20 carros, DRS, pit lane, setores | 10 Hz interpolado | `/location`, `tracks/*.json` |
| **Engenheiro IA** | Feed de rádios traduzidos + sugestão de estratégia | por evento | `/team_radio` → Whisper → Gemini |
| **Telemetria** | 3 gráficos: velocidade, acelerador/freio, marcha | sob demanda | `sub_telemetry` |

---

## 3. Estados que a interface precisa suportar

O esboço mostra o caminho feliz. Estes são os estados que costumam ser esquecidos:

| Estado | Como aparece |
| :--- | :--- |
| **Sem conexão** | Faixa amarela no topo: "reconectando…"; dados congelam com opacidade 60% |
| **Tier B (pré-2023)** | Badge `TIER B` âmbar; pneus, rádio e clima mostram `—` com tooltip do motivo |
| **Setor não calibrado** | Coluna S1/S2/S3 vira "—" e o mapa perde as marcas de setor |
| **Rádio transcrevendo** | Card em estado `transcrevendo → traduzindo → pronto` (nunca "instantâneo") |
| **Replay pausado** | Relógio pisca; mapa e gráficos congelam sem perder estado |
| **Sessão vazia** | Ilustração + seletor de sessão, sem painéis vazios |
| **Fonte degradada** | Top bar troca `lag 340 ms` por `lag 8.2 s` em âmbar/vermelho |

---

## 4. Tokens de design

```css
--bg:        #0B0E14;   /* fundo */
--panel:     #121722;   /* cartões */
--panel-2:   #161C28;   /* linhas alternadas, subcartões */
--border:    #222B3A;
--text:      #E6EDF3;
--muted:     #8B98A9;
--dim:       #5B677A;

--green:     #2ECC71;   /* líder, pista livre, melhor setor */
--purple:    #B967FF;   /* volta mais rápida (roxo F1) */
--yellow:    #FFD166;   /* composto médio, atenção */
--red:       #FF4D4D;   /* composto soft, perigo */
--cyan:      #27F4D2;   /* tier, dados técnicos */

--font-ui:   "Segoe UI", system-ui, sans-serif;
--font-num:  "Consolas", ui-monospace, monospace;  /* números sempre tabulares */
```

Regra tipográfica: **todo número usa fonte monoespaçada e `font-variant-numeric: tabular-nums`** —
sem isso, os dígitos "dançam" a cada atualização e o painel parece quebrado.

---

## 5. Árvore de componentes

```text
App
├── TopBar
│   ├── TrackStatus        (bandeira, SC, VSC)
│   ├── SessionHeader      (GP, volta)
│   ├── WeatherStrip       (ar, pista, umidade)
│   ├── SourceBadge        (tier, lag, fonte)
│   └── ClockControls      (play, pause, seek, rate)
├── TimingTower
│   ├── TowerHeader        (colunas, ordenação)
│   ├── TowerRow × 20      (pos, code, gap, TyreBadge, SectorBar)
│   └── TowerFooter        (volta mais rápida)
├── TrackMap
│   ├── TrackCanvas        (traçado, DRS, pit lane)
│   ├── CarDot × 20        (cor da equipe, DRS, pit)
│   ├── SectorMarkers
│   └── MapLegend
├── EngineerPanel
│   ├── RadioFeed
│   │   └── RadioCard      (estado: transcrevendo | traduzindo | pronto)
│   └── StrategyHint       (sugestão + premissas + confiança)
└── TelemetryCompare
    ├── DriverPicker       (2 pilotos)
    ├── UplotChart × 3     (velocidade, pedais, marcha)
    └── DeltaTrace         (delta acumulado por curva)
```

---

## 6. Estrutura de arquivos

Estado real do repositório em 2026-11-04. `✅` = implementado · `·` = pendente.

```text
f1-telemetry-pitwall-live/
├── README.md · PLANO_E_DECISOES.md · ARQUITETURA_TECNICA.md
├── VIABILIDADE_E_FIDELIDADE.md · RESULTADOS_*.md · ESBOCO_PROJETO.md
├── NOTES.md · BRIEFING_ANTIGRAVITY.md
├── .github/workflows/ci.yml                             ✅
├── assets/  (esboco_ui.png · dashboard.png)             ✅
│
├── backend/
│   ├── pyproject.toml                                   ✅
│   ├── app/
│   │   ├── main.py           FastAPI · /ws · /track · /health   ✅
│   │   ├── runner.py         fixture → clock → torre → mensagens ✅
│   │   ├── contracts.py      ServerMsg / ClientMsg              ✅
│   │   ├── clock.py          LiveClock · ReplayClock            ✅
│   │   ├── index.py          TimeSeries · FrameIndex            ✅
│   │   ├── fixture.py        leitura de .json.gz                ✅
│   │   ├── health.py         lag por fonte                      ✅
│   │   ├── logging.py        logger único                       ✅
│   │   ├── storage.py        hot ring + Parquet                  ·
│   │   ├── sources/
│   │   │   ├── base.py       LiveSource · RawEvent              ✅
│   │   │   ├── replay.py     fixture → timeline                 ✅
│   │   │   ├── jolpica.py    Tier B · paginação                 ✅
│   │   │   ├── openf1.py     poller 1 req/s                      ·
│   │   │   └── signalr.py    experimental                        ·
│   │   ├── domain/
│   │   │   ├── roster.py     Driver · cores                     ✅
│   │   │   ├── tower.py      gaps · pneus · setores · OUT       ✅
│   │   │   ├── track.py      centroline · projeção · splits     ✅
│   │   │   └── strategy.py   undercut                            ·
│   │   └── radio/
│   │       ├── worker.py     fila                                ·
│   │       ├── transcribe.py portões de qualidade                ·
│   │       └── translate.py  glossário                           ·
│   ├── tools/
│   │   ├── record.py         grava fixtures                     ✅
│   │   ├── inspect.py        inspeção rápida                    ✅
│   │   ├── replay.py         CLI de replay                      ✅
│   │   ├── tower.py          CLI da torre                       ✅
│   │   ├── error_budget.py   orçamento de erro                  ✅
│   │   ├── build_track.py    constrói tracks/*.json             ✅
│   │   ├── track_check.py    valida geometria                   ✅
│   │   └── archive.py        acervo em Parquet                   ·
│   └── tests/                13 arquivos · 142 testes           ✅
│
├── frontend/
│   ├── package.json · vite.config.ts · tsconfig.json · index.html      ✅
│   └── src/
│       ├── main.tsx · App.tsx                                   ✅
│       ├── styles.css         tokens + grade de 3 painéis       ✅
│       ├── types.ts           espelho do contrato               ✅
│       ├── ws/useSession.ts   WebSocket + reconexão             ✅
│       ├── lib/
│       │   └── format.ts      formatação pura e matemática      ✅
│       └── components/
│           ├── TopBar.tsx                                       ✅
│           ├── Transport.tsx    play/pause/seek/rate             ✅
│           ├── TimingTower.tsx                                  ✅
│           ├── TrackMap.tsx                                     ✅
│           ├── Chart.tsx        wrapper uPlot                   ✅
│           └── TelemetryCompare.tsx                             ✅
│
└── data/
    ├── fixtures/*.json.gz     2 sessões gravadas                ✅
    └── tracks/mexico_city.json 4.243 m · 1.200 pontos           ✅
```


---

## 7. Ordem de construção da interface

A interface não deve ser construída de fora para dentro. A ordem que evita retrabalho:

1. **`useSessionClock` + store** — sem relógio, todo componente vira estado local duplicado.
2. **`TimingTower`** — é o painel mais simples e valida o contrato de dados inteiro.
3. **`TrackMap`** — valida o progresso de arco e o `tracks/*.json`.
4. **`TelemetryCompare`** — valida o canal sob demanda.
5. **`TopBar`** — por último, porque agrega tudo.

---

## 8. O que este esboço **não** define

- **Identidade visual final** — cores de equipe reais, tipografia de marca, logo.
- **Layout real do circuito** — o traçado acima é ilustrativo; o definitivo vem do GeoJSON.
- **Responsividade abaixo de 1280 px** — o projeto é desktop-first por decisão (D-10).
- **Telas secundárias** — seletor de sessão, comparação histórica, configurações.

Tudo isso é decisão de Fase 3, depois que o dado real estiver fluindo.
