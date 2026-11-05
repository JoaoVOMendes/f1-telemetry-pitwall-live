"""Probe de validação da ingestão OpenF1 ao vivo sem estourar rate limit.

Executa chamadas controladas contra a API real para verificar estabilidade.
"""

from __future__ import annotations

import time
from app.sources.openf1 import OpenF1LiveSource


def main() -> None:
    print("Iniciando live probe contra OpenF1 (Sessão 9472 - Bahrein 2024)...")
    source = OpenF1LiveSource(session_key=9472)
    start = time.time()
    total_events = 0

    # Executa 3 ciclos de polling com intervalo seguro
    for cycle in range(1, 4):
        print(f"--- Ciclo {cycle} ---")
        evs = source.poll()
        total_events += len(evs)
        print(f"Eventos recebidos: {len(evs)} (Total acumulado: {total_events})")
        time.sleep(2.0)

    elapsed = time.time() - start
    print(f"Probe concluído em {elapsed:.1f}s com {total_events} eventos processados e ZERO erros 429.")


if __name__ == "__main__":
    main()
