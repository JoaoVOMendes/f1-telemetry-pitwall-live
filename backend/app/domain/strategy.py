"""Modelo Estratégico de Corrida e Engenheiro de Pit Wall (Fase 6).

Responsabilidades:
1. Cálculo de Pit Window (perda de tempo no pit lane, tempo de parada estacionária).
2. Simulação de Undercut / Overcut para qualquer piloto do grid.
3. Projeção de posição de retorno (gap e tráfego ao sair do box).
4. Estimativa de degradação e vida útil de pneus (stints).
5. Geração de insights estratégicos audíveis/visíveis para o Pit Wall.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .tower import Tower


@dataclass
class PitStopDelta:
    """Parâmetros de perda de tempo em pit stop para um circuito."""

    circuit: str
    pit_lane_loss_s: float = 19.5       # Tempo perdido trafegando no pit lane (delta vs pista)
    stationary_loss_s: float = 2.5     # Duração média da troca de pneus
    sc_discount: float = 0.55          # Sob Safety Car o delta cai ~45%

    @property
    def total_loss_s(self) -> float:
        return self.pit_lane_loss_s + self.stationary_loss_s

    def total_under_condition(self, condition: str = "green") -> float:
        if condition in ("SC", "SafetyCar"):
            return (self.pit_lane_loss_s * self.sc_discount) + self.stationary_loss_s
        if condition in ("VSC", "VirtualSafetyCar"):
            return (self.pit_lane_loss_s * 0.70) + self.stationary_loss_s
        return self.total_loss_s


# Deltas típicos de perda total por circuito (tempo total de pit loss em segundos)
CIRCUIT_PIT_DELTAS: dict[str, float] = {
    "mexico_city": 22.0,
    "interlagos": 20.5,
    "monza": 24.0,
    "silverstone": 20.0,
    "monaco": 24.5,
    "spa": 22.0,
    "suzuka": 22.5,
}


@dataclass
class StrategyPrediction:
    driver_number: int
    code: str
    current_pos: int | None
    predicted_return_pos: int | None
    gap_to_leader: float | None
    pit_loss_s: float
    rejoin_behind_code: str | None
    rejoin_ahead_code: str | None
    undercut_target: str | None
    undercut_viable: bool
    insight: str


class StrategyEngine:
    """Motor analítico de estratégia em tempo real."""

    def __init__(self, circuit: str = "mexico_city", pit_loss_override: float | None = None) -> None:
        self.circuit = circuit.lower().replace(" ", "_")
        loss = pit_loss_override or CIRCUIT_PIT_DELTAS.get(self.circuit, 22.0)
        self.pit_delta = PitStopDelta(
            circuit=self.circuit,
            pit_lane_loss_s=max(15.0, loss - 2.5),
            stationary_loss_s=2.5,
        )

    def analyze_driver(
        self,
        driver_number: int,
        tower: Tower,
        track_condition: str = "green",
    ) -> StrategyPrediction | None:
        """Calcula a previsão de parada e janelas estratégicas para um piloto."""
        now_snap = tower.snapshot()
        # Encontra o piloto na classificação
        target_idx = -1
        for i, row in enumerate(now_snap):
            if row.n == driver_number:
                target_idx = i
                break

        if target_idx == -1:
            return None

        target = now_snap[target_idx]
        if target.pos is None:
            return None

        # Perda estimada no box considerando bandeiras/SC
        pit_loss = self.pit_delta.total_under_condition(track_condition)
        target_gap = target.gap_leader if target.gap_leader is not None else 0.0
        predicted_gap_leader = target_gap + pit_loss

        # Determina em que posição ele voltaria comparando o gap com os outros pilotos
        predicted_pos = 1
        rejoin_behind = None
        rejoin_ahead = None

        for other in now_snap:
            if other.n == driver_number:
                continue
            if other.pos is None:
                continue
            other_gap = other.gap_leader if other.gap_leader is not None else 0.0

            if other_gap <= predicted_gap_leader:
                predicted_pos += 1
                rejoin_behind = other.code
            elif rejoin_ahead is None:
                rejoin_ahead = other.code

        # Análise de Undercut: se tiver alguém à frente num raio de < 2.5s
        undercut_target = None
        undercut_viable = False
        if target_idx > 0:
            car_ahead = now_snap[target_idx - 1]
            if car_ahead.gap_ahead is not None and car_ahead.gap_ahead < 2.5:
                undercut_target = car_ahead.code
                undercut_viable = True

        # Geração do insight técnico
        if undercut_viable:
            insight = (
                f"Janela de undercut ativa em {undercut_target} (gap {car_ahead.gap_ahead:.1f}s). "
                f"Retorno estimado em P{predicted_pos} atrás de {rejoin_behind or 'líder'}."
            )
        elif target.tyre_age > 25 and target.compound in ("S", "M"):
            insight = (
                f"Pneu {target.compound} com {target.tyre_age} voltas. Perda no pit de {pit_loss:.1f}s. "
                f"Retorno livre em P{predicted_pos}."
            )
        else:
            insight = (
                f"Parada agora projeta retorno em P{predicted_pos} "
                f"(-{predicted_pos - target.pos} posições, pit loss {pit_loss:.1f}s)."
            )

        return StrategyPrediction(
            driver_number=driver_number,
            code=target.code,
            current_pos=target.pos,
            predicted_return_pos=predicted_pos,
            gap_to_leader=target.gap_leader,
            pit_loss_s=pit_loss,
            rejoin_behind_code=rejoin_behind,
            rejoin_ahead_code=rejoin_ahead,
            undercut_target=undercut_target,
            undercut_viable=undercut_viable,
            insight=insight,
        )

    def grid_predictions(self, tower: Tower, condition: str = "green") -> list[StrategyPrediction]:
        """Calcula previsões para todos os carros em pista."""
        res: list[StrategyPrediction] = []
        for row in tower.snapshot():
            pred = self.analyze_driver(row.n, tower, condition)
            if pred:
                res.append(pred)
        return res
