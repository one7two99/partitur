"""Phase 4: Export, Round-Trip, Versionierung, Changelog."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import pytest

from partitur.engine.export import (
    ExportError,
    build_export,
    classify,
    parse_version,
    vil_diff,
    write_export,
)
from partitur.engine.model import LayoutModel, build_model
from partitur.engine.profiles import load_host, load_keyboard
from partitur.engine.proposals import Proposal
from partitur.engine.vil import dump_vil, load_vil, parse_vil

from .conftest import VIL

BASE = {
    "category": "completeness",
    "rationale": "r",
    "expected_effect": "e",
    "risk": "x",
    "changes": [],
}
P_DEGREE = Proposal(
    {
        **BASE,
        "id": "P-001",
        "title": "° on L1",
        "changes": [{"layer": 1, "row": 4, "col": 3, "from": "KC_NO", "to": "RSA(KC_SCOLON)"}],
    }
)
P_QUOTE = Proposal(
    {
        **BASE,
        "id": "P-002",
        "title": "' as literal",
        "tap_dance_changes": [
            {"index": 47, "value": ["RALT(KC_QUOTE)", "MO(11)", "KC_NO", "KC_NO", 500]}
        ],
    }
)
P_TERM = Proposal(
    {
        **BASE,
        "id": "P-003",
        "title": "Pinky-Term",
        "tap_dance_changes": [{"index": 0, "value": ["KC_A", "KC_LGUI", "KC_NO", "KC_NO", 230]}],
    }
)


@pytest.fixture()
def named_model(tmp_path: Path) -> LayoutModel:
    """Fixture under the real file name (version in the name)."""
    p = tmp_path / "Cadence-FerrisSweep_v1_12_3.vil"
    shutil.copy(VIL, p)
    return build_model(load_vil(p), load_host("us-intl"), load_keyboard())


def test_round_trip_parse_serialize_identical() -> None:
    text = VIL.read_text(encoding="utf-8")
    assert dump_vil(parse_vil(json.loads(text)).raw) == text  # byte-identical
    assert vil_diff(json.loads(text), parse_vil(json.loads(text)).raw) == []  # semantic


def test_export_changes_only_target_fields(named_model: LayoutModel, tmp_path: Path) -> None:
    res = build_export(named_model, [P_QUOTE, P_DEGREE])
    out = json.loads(res.vil_text)
    orig = named_model.vil.raw
    assert list(out) == list(orig)  # field order
    for key in orig:
        if key not in ("layout", "tap_dance"):
            assert out[key] == orig[key], key  # uid, settings, macro, combo … unchanged
    assert out["uid"] == orig["uid"]
    assert res.diff == [
        {
            "area": "layout",
            "layer": 1,
            "row": 4,
            "col": 3,
            "before": "KC_NO",
            "after": "RSA(KC_SCOLON)",
        },
        {
            "area": "tap_dance",
            "index": 47,
            "before": ["KC_QUOTE", "MO(11)", "KC_NO", "KC_NO", 500],
            "after": ["RALT(KC_QUOTE)", "MO(11)", "KC_NO", "KC_NO", 500],
        },
    ]
    # Serialization in vial-gui format: round trip byte-identical
    assert dump_vil(json.loads(res.vil_text)) == res.vil_text
    files = write_export(res, tmp_path / "export")
    assert [f.name for f in files] == ["Cadence-FerrisSweep_v2_0_0.vil", "CHANGELOG-v2.0.0.md"]
    with pytest.raises(ExportError, match="already exists"):
        write_export(res, tmp_path / "export")


def test_version_rules(named_model: LayoutModel) -> None:
    def level(*props: Proposal) -> str:
        return build_export(named_model, list(props)).level

    assert level(P_DEGREE) == "minor"  # empty position newly assigned
    assert level(P_TERM) == "patch"  # tapping term only
    assert level(P_QUOTE) == "major"  # base layer changes
    assert level(P_DEGREE, P_TERM) == "minor"
    assert build_export(named_model, [P_DEGREE], level="patch").version_new == "1.12.4"
    assert (
        parse_version("Cadence-FerrisSweep_v1_12_3.vil").bump("major").filename
        == "Cadence-FerrisSweep_v2_0_0.vil"
    )


def test_classify_thumb_is_major(named_model: LayoutModel) -> None:
    diff: list[dict[str, Any]] = [
        {"area": "layout", "layer": 0, "row": 3, "col": 1, "before": "TD(10)", "after": "KC_TAB"}
    ]
    lv, reasons = classify(named_model, diff)
    assert lv == "major" and "thumb key" in reasons[0]


def test_changelog_format(named_model: LayoutModel) -> None:
    md = build_export(named_model, [P_DEGREE, P_QUOTE]).changelog
    assert md.startswith("## [2.0.0] — ")
    assert "### Added — ° on L1 (P-001)" in md
    assert "### Changed — ' as literal (P-002)" in md
    assert "| L1 Y-pos | `KC_NO` (empty) | `RSA(KC_SCOLON)` (°) |" in md
    assert "`KC_QUOTE` (', dead key)" in md
    assert "### Version rationale" in md


def test_export_errors(named_model: LayoutModel) -> None:
    with pytest.raises(ExportError, match="No accepted"):
        build_export(named_model, [])
    bad = Proposal(
        {
            **BASE,
            "id": "P-009",
            "title": "wrong",
            "changes": [{"layer": 1, "row": 4, "col": 3, "from": "KC_A", "to": "KC_B"}],
        }
    )
    with pytest.raises(ExportError, match="expected KC_A"):
        build_export(named_model, [bad])
    # Conflict of two proposals on the same position
    other = Proposal(
        {
            **BASE,
            "id": "P-010",
            "title": "also L1[4,3]",
            "changes": [{"layer": 1, "row": 4, "col": 3, "from": "KC_NO", "to": "KC_DEGREE_X"}],
        }
    )
    with pytest.raises(ExportError):
        build_export(named_model, [P_DEGREE, other])


def test_export_requires_version_in_name(model: LayoutModel) -> None:
    # The fixture is called cadence_v1_12_3.vil – a version with underscores is recognized
    assert build_export(model, [P_DEGREE]).version_new == "1.13.0"
