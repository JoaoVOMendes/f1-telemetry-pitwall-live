from __future__ import annotations

import pytest
from pydantic import TypeAdapter, ValidationError

from app.contracts import (
    CarPos,
    ClientMsg,
    Driver,
    Fidelity,
    Hello,
    Positions,
    ServerMsg,
    Span,
    TowerRow,
)

SERVER = TypeAdapter(ServerMsg)
CLIENT = TypeAdapter(ClientMsg)


def test_driver_code_must_be_three_chars():
    Driver(number=1, code="VER", name="Max Verstappen", team="Red Bull", color="#3671C6")
    with pytest.raises(ValidationError):
        Driver(number=1, code="V", name="x", team="y", color="#3671C6")


def test_driver_color_must_be_hex():
    with pytest.raises(ValidationError):
        Driver(number=1, code="VER", name="x", team="y", color="red")


def test_carpos_rejects_progress_out_of_range():
    CarPos(n=1, x=0, y=0, p=0.5)
    with pytest.raises(ValidationError):
        CarPos(n=1, x=0, y=0, p=1.4)


def test_towerrow_defaults():
    r = TowerRow(n=16, code="LEC", lap=12)
    assert r.sectors == [None, None, None]
    assert r.sector_state == ["none", "none", "none"]
    assert r.status == "RUN"
    assert r.in_pit == 0


def test_positions_roundtrip():
    msg = Positions(t=12.5, cars=[CarPos(n=1, x=10.0, y=20.0, p=0.31, drs=12)])
    raw = msg.model_dump_json()
    parsed = SERVER.validate_json(raw)
    assert isinstance(parsed, Positions)
    assert parsed.cars[0].drs == 12


def test_discriminator_dispatch():
    hello = Hello(
        t=0.0,
        session={"session_key": 1, "year": 2026, "circuit": "Interlagos",
                 "session_name": "Race", "date_start": "2026-11-01T20:00:00+00:00",
                 "tier": "A"},
        roster=[],
        fidelity=Fidelity(tier="A", sectors="derived", telemetry_hz=5.6, radio=True),
    )
    parsed = SERVER.validate_json(hello.model_dump_json())
    assert parsed.kind == "hello"
    assert parsed.fidelity.tier == "A"


def test_client_commands_dispatch():
    assert CLIENT.validate_json('{"kind":"play"}').kind == "play"
    assert CLIENT.validate_json('{"kind":"seek","t":600}').t == 600.0
    with pytest.raises(ValidationError):
        CLIENT.validate_json('{"kind":"rate","x":0}')


def test_hello_span_is_optional():
    """`span` é aditivo: fixture sem eventos continua válida com `None`."""
    hello = Hello(
        t=0.0,
        session={"session_key": 1, "year": 2026, "circuit": "Interlagos",
                 "session_name": "Race", "date_start": "2026-11-01T20:00:00+00:00",
                 "tier": "A"},
        roster=[],
        fidelity=Fidelity(tier="A", sectors="derived"),
    )
    assert hello.span is None
    hello.span = Span(start=1200.0, end=1380.0)
    parsed = SERVER.validate_json(hello.model_dump_json())
    assert parsed.span.start == 1200.0
    assert parsed.span.end == 1380.0


def test_fidelity_rejects_unknown_tier():
    with pytest.raises(ValidationError):
        Fidelity(tier="C", sectors="none")
