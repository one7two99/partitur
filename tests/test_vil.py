from __future__ import annotations

import json
from pathlib import Path

import pytest

from partitur.engine.vil import VilError, dump_vil, load_vil, parse_vil

from .conftest import VIL


def test_shape_and_counts() -> None:
    v = load_vil(VIL)
    assert (v.num_layers, v.rows, v.cols) == (16, 8, 5)
    assert len(v.tap_dances) == 64 and len(v.macros) == 32
    assert len(v.combos) == 32 and len(v.key_overrides) == 32
    assert v.layout[0][3][2] == -1  # Daumenzeile hat nur 2 Tasten


def test_round_trip_byte_identical() -> None:
    text = VIL.read_text(encoding="utf-8")
    v = parse_vil(json.loads(text))
    assert dump_vil(v.raw) == text


def test_round_trip_semantic() -> None:
    v = load_vil(VIL)
    v2 = parse_vil(json.loads(dump_vil(v.raw)))
    assert v2.raw == v.raw
    assert v2.tap_dances == v.tap_dances


def test_unknown_fields_tolerated() -> None:
    data = json.loads(VIL.read_text())
    data["future_feature"] = {"x": 1}
    v = parse_vil(data)
    assert "future_feature" in json.loads(dump_vil(v.raw))


def test_missing_required_field() -> None:
    data = json.loads(VIL.read_text())
    del data["tap_dance"]
    with pytest.raises(VilError, match="tap_dance"):
        parse_vil(data)


def test_bad_tap_dance_entry() -> None:
    data = json.loads(VIL.read_text())
    data["tap_dance"][3] = ["KC_A"]
    with pytest.raises(VilError, match=r"tap_dance\[3\]"):
        parse_vil(data)


def test_bad_json(tmp_path: Path) -> None:
    p = tmp_path / "x.vil"
    p.write_text("{nope")
    with pytest.raises(VilError, match="kein gültiges JSON"):
        load_vil(p)
