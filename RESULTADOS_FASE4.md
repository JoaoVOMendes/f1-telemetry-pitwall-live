# Fase 4 — Frontend, Servidor e Engenharia: Resultados

**Data:** 2026-11-04 · **Testes:** 138 passando · **Dashboard completo no navegador**

---

## 1. O que existe agora

![Dashboard](assets/dashboard.png)

```text
┌───────────────────────────────────────────────────────────────┐
│ CONECTADO · Mexico City 2026 · TEMPO 00:21:21 · 1× · PLAY     │
├──────────────────┬────────────────────────────┬───────────────┤
│ TIMING TOWER     │ MAPA 2D                    │ ENGENHEIRO IA │
│ 22 pilotos       │ 22 carros sobre o traçado  │ (Fase 5)      │
│ gap · pneu · setor│ 4.243 m · 1.200 pontos    │               │
└──────────────────┴────────────────────────────┴───────────────┘
```

A torre mostra `LEC` líder, `VER` +3,249, compostos com idade e setores coloridos.
O mapa desenha os 22 carros na posição interpolada por arco.

---

## 2. Entregue

### Frontend (`frontend/` — 9 arquivos, ~620 linhas)

| Arquivo | Papel |
| :--- | :--- |
| `src/ws/useSession.ts` | WebSocket com reconexão exponencial + estado |
| `src/components/TopBar.tsx` | Sessão, relógio, velocidade, tier |
| `src/components/TimingTower.tsx` | 22 linhas com gap, pneu, setores, última volta |
| `src/components/TrackMap.tsx` | Canvas: traçado, splits, carros, pit |
| `src/App.tsx` / `main.tsx` / `styles.css` | Grade de 3 painéis e tokens |

Stack: React 19 + Vite 7 + Tailwind 4 + TypeScript estrito.

### Backend

| Arquivo | Papel |
| :--- | :--- |
| `app/health.py` | Lag por fonte, degradação, `SourceHealth` |
| `app/logging.py` | Logger único, formato compacto |
| `app/main.py` | `/track`, `/health` com fontes, snapshot no connect |
| `app/runner.py` | `snapshot_messages()` e `_last_positions` |

### Engenharia

| Item | Estado |
| :--- | :--- |
| `.github/workflows/ci.yml` | pytest + cobertura mínima 90% + compileall |
| `.gitattributes` | LF normalizado |
| `.gitignore` | venv, node_modules, dist, caches, segredos |
| `tests/test_health.py` | 7 testes |

---

## 3. Verificação real (não presumida)

| Checagem | Como | Resultado |
| :--- | :--- | :--- |
| Build do frontend | `npm run build` (tsc + vite) | ✅ 33 módulos, 232 KB |
| Servidor | `uvicorn` + `GET /health` | ✅ 22 pilotos, t=1212 |
| Ponte `/track` | via proxy do Vite | ✅ 1.200 pontos |
| WebSocket pelo proxy | cliente Python | ✅ hello, positions, timing |
| Renderização | Edge headless, 1600×900 | ✅ screenshot acima |

---

## 4. Três problemas que a verificação expôs

| # | Problema | Causa | Correção |
| :-- | :--- | :--- | :--- |
| 1 | Torre vazia por ~0,5 s ao abrir | o cliente só recebia `hello`; o primeiro `timing` vinha no próximo tick | servidor agora envia **snapshot + clock no connect** |
| 2 | `PLAY/PAUSE` mostrava PAUSE com o replay rodando | `playing` só vinha em resposta a comando do cliente | clock inicial enviado no handshake |
| 3 | `node_modules` entrou no commit | `.gitignore` não cobria | removido do índice, 75 arquivos rastreados |

O primeiro é o mais relevante para o produto: **um dashboard que abre vazio parece quebrado**, mesmo que os dados cheguem meio segundo depois.

---

## 5. O que falta na fase

| Item | Status |
| :--- | :--- |
| `TelemetryCompare` (gráficos uPlot) | ✅ entregue — canal `sub_telemetry` + 3 gráficos |
| `EngineerPanel` | ❌ placeholder — depende da Fase 5 |
| Controles de seek/rate na UI | ❌ backend pronto, falta botão |
| Responsividade < 1280 px | ❌ decisão: desktop-first |

### Canal `sub_telemetry` (adicionado depois)

| Peça | Detalhe |
| :--- | :--- |
| `contracts.Telemetry` / `TelemetrySeries` | novo membro do `ServerMsg` |
| `Runner.telemetry_window()` | índice de `car_data` por piloto + decimação para ≤ 400 pontos |
| `main.py` | comando `sub_telemetry` responde **só ao cliente que pediu** |
| `GET /track` | centroline em metros (1.200 pontos) para o cliente desenhar |
| `Chart.tsx` / `TelemetryCompare.tsx` | uPlot com 3 gráficos e reamostragem da 2ª série |

> O campo do comando chama-se `frm` (não `from`, que é palavra reservada em Python).
> O contrato em `ARQUITETURA_TECNICA.md` reflete isso.

---

## 6. Como rodar

```bash
# terminal 1 — backend
cd backend && ..\.venv\Scripts\python -m uvicorn app.main:app --port 8000

# terminal 2 — frontend
cd frontend && npm run dev

# abrir http://localhost:5174
```
