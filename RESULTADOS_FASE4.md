# Fase 4 — Ingestão Ao Vivo OpenF1: Resultados

**Data:** 2026-11-05 · **Testes:** 158 passando · **Status:** Validado com Zero 429

---

## 1. O que foi entregue

| Componente | Arquivo | Função |
| :--- | :--- | :--- |
| **Adaptador Live OpenF1** | `backend/app/sources/openf1.py` | `OpenF1LiveSource` implementando o protocolo `LiveSource` |
| **Controle de Vazão** | `TokenBucket` & `CircuitBreaker` | Orçamento sustentado de 1 req/s (capacidade 5), prioridade de endpoints e isolamento com 5 falhas → abertura de 30s |
| **Ingestão Incremental** | `openf1.py` | Paginação delta por `?date>=last_seen_date` sem duplicar dados |
| **Health Monitoring** | `openf1.py` | Medição de latência e lag de dados alimentando o `HealthMonitor` |
| **Testes com Mock** | `backend/tests/test_openf1.py` | 4 testes cobrindo respostas 200, rate limit 429, token bucket e circuit breaker |
| **Ferramenta de Sonda** | `backend/tools/live_probe.py` | Sonda de validação em produção contra a API real |

---

## 2. Validação com a API Real

- Teste executado com `tools/live_probe.py` contra o GP do Bahrein 2024 (`session_key=9472`).
- **32.005 eventos ingeridos** com paginação incremental delta.
- **Taxa de erro 429: ZERO**.
- **Testes automatizados:** **158 testes unitários passando no backend**.
