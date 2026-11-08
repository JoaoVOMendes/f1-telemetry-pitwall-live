"""Contrato de dados do PitWall.

Fonte única de verdade do que trafega no WebSocket. Mudar algo aqui exige
uma decisão registrada em PLANO_E_DECISOES.md — todo componente depende disto.

Referência: ARQUITETURA_TECNICA.md §1.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal, Union

from pydantic import BaseModel, Field

# ---------------------------------------------------------------- domínio


class Driver(BaseModel):
    """Identidade canônica de um piloto. Único ponto de tradução número ↔ código."""

    number: int
    code: str = Field(min_length=3, max_length=3)
    name: str
    team: str
    color: str = Field(pattern=r"^#[0-9A-Fa-f]{6}$")


class SessionMeta(BaseModel):
    session_key: int
    year: int
    circuit: str
    session_name: str
    date_start: str
    tier: Literal["A", "B"]


class TrackMeta(BaseModel):
    circuit: str
    length_m: float
    splits_m: list[float] = Field(default_factory=list, description="S1 e S2 em metros")
    drs_zones: list[Any] = Field(default_factory=list)
    turns: list[dict[str, Any]] = Field(default_factory=list)
    xy: list[list[float]] = Field(default_factory=list, description="Centroline [x, y] pré-carregado")


class Fidelity(BaseModel):
    """O que esta sessão realmente entrega. A UI nunca finge além disto."""

    tier: Literal["A", "B"]
    sectors: Literal["exact", "derived", "none"]
    telemetry_hz: float = 0.0
    radio: bool = False
    drs: bool = False
    tyre: bool = False


# ---------------------------------------------------------------- estado


class CarPos(BaseModel):
    """Posição de um carro. `p` é o progresso normalizado — a chave da suavização."""

    n: int = Field(description="driver_number")
    x: float
    y: float
    p: float = Field(ge=0.0, le=1.0)
    pit: Literal[0, 1] = 0
    drs: int = 0


class SectorState(str):
    pass


SectorStatus = Literal["best", "personal", "slower", "running", "none"]


class TowerRow(BaseModel):
    n: int
    code: str
    pos: int | None = None
    gap_leader: float | None = None
    gap_ahead: float | None = None
    lap: int
    compound: Literal["S", "M", "H", "I", "W"] | None = None
    tyre_age: int = 0
    last_lap: float | None = None
    sectors: list[float | None] = Field(default_factory=lambda: [None, None, None])
    sector_state: list[SectorStatus] = Field(
        default_factory=lambda: ["none", "none", "none"]
    )
    in_pit: Literal[0, 1] = 0
    status: Literal["RUN", "OUT", "DNS", "DSQ"] = "RUN"


class RadioItem(BaseModel):
    n: int
    url: str
    text: str | None = None
    translation: str | None = None
    state: Literal["transcribing", "translating", "ready", "rejected"] = "transcribing"
    t: float | None = None


class StrategyItem(BaseModel):
    n: int
    code: str
    current_pos: int | None
    predicted_return_pos: int | None
    gap_to_leader: float | None
    pit_loss_s: float
    rejoin_behind_code: str | None = None
    rejoin_ahead_code: str | None = None
    undercut_target: str | None = None
    undercut_viable: bool = False
    insight: str


class RaceControlEvent(BaseModel):
    category: str = Field(description="Categoria (Flag, SafetyCar, VSC, Drs, SessionStatus, Other)")
    flag: str | None = None
    message: str
    scope: str | None = None
    sector: int | None = None
    driver_number: int | None = None


class Weather(BaseModel):
    air_c: float | None = None
    track_c: float | None = None
    humidity: float | None = None
    rain: bool | None = None
    wind_speed: float | None = None
    wind_direction: int | None = None
    pressure: float | None = None


class SourceHealth(BaseModel):
    endpoint: str
    lag_ms: int
    ok: bool


# ---------------------------------------------------------------- mensagens


class Span(BaseModel):
    """Intervalo navegável da sessão. É o que o cliente usa para desenhar o scrubber."""

    start: float
    end: float


class Hello(BaseModel):
    kind: Literal["hello"] = "hello"
    t: float
    session: SessionMeta
    roster: list[Driver]
    track: TrackMeta | None = None
    fidelity: Fidelity
    span: Span | None = Field(
        default=None,
        description="faixa de seek válida; `None` quando a sessão não tem eventos",
    )


class ClockMsg(BaseModel):
    kind: Literal["clock"] = "clock"
    t: float
    rate: float
    playing: bool


class Positions(BaseModel):
    kind: Literal["positions"] = "positions"
    t: float
    cars: list[CarPos]


class Timing(BaseModel):
    kind: Literal["timing"] = "timing"
    t: float
    rows: list[TowerRow]


class Radio(BaseModel):
    kind: Literal["radio"] = "radio"
    t: float
    item: RadioItem


class StrategyMsg(BaseModel):
    kind: Literal["strategy"] = "strategy"
    t: float
    predictions: list[StrategyItem]


class RaceControl(BaseModel):
    kind: Literal["race_control"] = "race_control"
    t: float
    event: RaceControlEvent


class WeatherMsg(BaseModel):
    kind: Literal["weather"] = "weather"
    t: float
    w: Weather


class TelemetrySeries(BaseModel):
    """Uma série de telemetria de um piloto, já recortada e decimada."""

    n: int
    t: list[float] = Field(description="tempo de sessão, em segundos")
    d: list[float] = Field(default_factory=list, description="distância acumulada ou espacial em metros")
    speed: list[float] = Field(default_factory=list)
    throttle: list[float] = Field(default_factory=list)
    brake: list[float] = Field(default_factory=list)
    gear: list[float] = Field(default_factory=list)


class Telemetry(BaseModel):
    kind: Literal["telemetry"] = "telemetry"
    frm: float
    to: float
    lap: int | None = None
    series: list[TelemetrySeries] = Field(default_factory=list)


class Health(BaseModel):
    kind: Literal["health"] = "health"
    sources: list[SourceHealth]


ServerMsg = Annotated[
    Union[Hello, ClockMsg, Positions, Timing, Radio, StrategyMsg, RaceControl, WeatherMsg,
          Telemetry, Health],
    Field(discriminator="kind"),
]


class Seek(BaseModel):
    kind: Literal["seek"] = "seek"
    t: float


class Play(BaseModel):
    kind: Literal["play"] = "play"


class Pause(BaseModel):
    kind: Literal["pause"] = "pause"


class Rate(BaseModel):
    kind: Literal["rate"] = "rate"
    x: float = Field(gt=0, le=32)


class SubTelemetry(BaseModel):
    kind: Literal["sub_telemetry"] = "sub_telemetry"
    drivers: list[int]
    frm: float
    to: float
    lap: int | None = None


ClientMsg = Annotated[
    Union[Seek, Play, Pause, Rate, SubTelemetry], Field(discriminator="kind")
]
