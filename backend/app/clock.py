"""Session Clock — a peça que unifica live e replay.

Todo componente lê `clock.now()` e não sabe (nem precisa saber) se está
assistindo a um GP ao vivo ou a uma corrida de 2019.

Referência: ARQUITETURA_TECNICA.md §2.
"""

from __future__ import annotations

import time
from typing import Callable, Protocol, runtime_checkable


@runtime_checkable
class Clock(Protocol):
    """Tempo de sessão, em segundos."""

    def now(self) -> float: ...

    @property
    def playing(self) -> bool: ...

    @property
    def rate(self) -> float: ...

    def play(self) -> None: ...
    def pause(self) -> None: ...
    def seek(self, t: float) -> None: ...
    def set_rate(self, r: float) -> None: ...


class LiveClock:
    """t = (relógio_de_parede − início_da_sessão) + offset.

    `offset` corrige o atraso do feed: quando o primeiro pacote chega, tudo
    que veio antes dele é "passado" e precisa ser refletido no relógio.
    """

    def __init__(
        self,
        session_start: float | None = None,
        offset: float = 0.0,
        wall: Callable[[], float] = time.time,
    ) -> None:
        self._wall = wall
        self._start = session_start if session_start is not None else wall()
        self._offset = offset

    def now(self) -> float:
        return (self._wall() - self._start) + self._offset

    def resync(self, session_t: float) -> None:
        """Reancora o relógio no tempo de sessão informado pelo feed."""
        self._offset = session_t - (self._wall() - self._start)

    @property
    def playing(self) -> bool:
        return True

    @property
    def rate(self) -> float:
        return 1.0

    def play(self) -> None:
        """Feed ao vivo já corre com o relógio de parede (no-op)."""
        pass

    def pause(self) -> None:
        """Feed ao vivo não pode ser pausado pelo cliente (no-op)."""
        pass

    def seek(self, t: float) -> None:
        """Feed ao vivo não suporta recuo temporal direto (no-op)."""
        pass

    def set_rate(self, r: float) -> None:
        """Velocidade em tempo real é fixa em 1.0x (no-op)."""
        pass


class ReplayClock:
    """Relógio controlável: play/pause/seek/rate.

    Ancorado em `monotonic` para não ser afetado por ajuste de horário do SO.
    """

    def __init__(
        self,
        start: float = 0.0,
        rate: float = 1.0,
        mono: Callable[[], float] = time.monotonic,
    ) -> None:
        self._mono = mono
        self._t = float(start)
        self._rate = float(rate)
        self._playing = False
        self._anchor: float | None = None

    # -- leitura ---------------------------------------------------
    def now(self) -> float:
        if self._playing and self._anchor is not None:
            return self._t + (self._mono() - self._anchor) * self._rate
        return self._t

    @property
    def playing(self) -> bool:
        return self._playing

    @property
    def rate(self) -> float:
        return self._rate

    # -- controle --------------------------------------------------
    def play(self) -> None:
        if not self._playing:
            self._anchor = self._mono()
            self._playing = True

    def pause(self) -> None:
        if self._playing:
            self._t = self.now()
            self._playing = False
            self._anchor = None

    def seek(self, t: float) -> None:
        self._t = max(0.0, float(t))
        if self._playing:
            self._anchor = self._mono()

    def set_rate(self, r: float) -> None:
        if r <= 0:
            raise ValueError("rate deve ser > 0")
        if self._playing:
            self._t = self.now()
            self._anchor = self._mono()
        self._rate = float(r)

    def advance(self, dt: float) -> None:
        """Avança manualmente — útil em testes determinísticos."""
        self._t += float(dt)
        if self._playing:
            self._anchor = self._mono()
