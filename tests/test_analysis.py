"""Phase-2-Abnahme: Anhang B muss als Findings erscheinen; Vollständigkeit DE/EN."""

from __future__ import annotations

from typing import Any

import pytest

from partitur.engine.analysis import analyze
from partitur.engine.frequency import mixed, normalize_mix
from partitur.engine.model import LayoutModel


@pytest.fixture(scope="module")
def report(model: LayoutModel) -> dict[str, Any]:
    kb = [
        {
            "char": c,
            "code_point": ord(c),
            "hits": 100,
            "misses": 5,
            "error_rate": 0.05,
            "ms": ms,
            "sessions": 10,
        }
        for c, ms in {
            " ": 291,
            "a": 240,
            "r": 192,
            "s": 199,
            "t": 170,
            "n": 140,
            "e": 150,
            "i": 179,
            "o": 183,
            "u": 87,
            "d": 94,
            "h": 95,
            "l": 104,
        }.items()
    ]
    return analyze(model, keybr_chars=kb)


def by_hyp(report: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {f["hypothesis"]: f for f in report["findings"] if f.get("hypothesis")}


def test_all_hypotheses_found(report: dict[str, Any]) -> None:
    assert set(by_hyp(report)) == {f"B{i}" for i in range(1, 11)}


def test_b1_l10_unreachable_as_info(report: dict[str, Any]) -> None:
    f = by_hyp(report)["B1"]
    assert f["layer"] == 10 and f["severity"] == "info" and f["constraint"] == "l10-dormant"


def test_b2_dead_quote(report: dict[str, Any]) -> None:
    f = by_hyp(report)["B2"]
    assert f["positions"] == [{"layer": 0, "row": 4, "col": 4}]
    en = f["evidence"]["sprachen"]["en"]
    assert en["pro_1000_zeichen"] > 0.5
    assert en["beispiele"]["'s"] == "ś"
    assert f["evidence"]["bester_literal_weg"] is not None


def test_b3_space_latency(report: dict[str, Any]) -> None:
    f = by_hyp(report)["B3"]
    assert f["category"] == "latency" and f["evidence"]["keybr"]["rang_langsamste"] == 1


def test_b4_hrm_tapdance(report: dict[str, Any]) -> None:
    f = by_hyp(report)["B4"]
    assert len(f["evidence"]["tasten"]) == 8
    assert {t["tapping_term"] for t in f["evidence"]["tasten"]} == {200, 250}
    assert (
        f["evidence"]["keybr_mittel_ms"]["hrm_tap_dance"]
        > f["evidence"]["keybr_mittel_ms"]["normale_buchstaben"]
    )


def test_b5_same_key_f8(report: dict[str, Any]) -> None:
    f = by_hyp(report)["B5"]
    assert f["layer"] == 6 and f["evidence"]["alternativen"] == ["U"]
    # systematisch: weitere Same-Key-Fälle werden ebenfalls gemeldet
    ids = {x["id"] for x in report["findings"]}
    assert "same-key-L8-6-4" in ids


def test_b6_special_chars(report: dict[str, Any]) -> None:
    f = by_hyp(report)["B6"]
    assert set(f["evidence"]) == set("€§°²³µ")
    assert all(v for v in f["evidence"].values())  # alle erreichbar
    assert "°" in f["message"]


def test_b7_b8_b9_b10(report: dict[str, Any]) -> None:
    h = by_hyp(report)
    assert h["B7"]["evidence"]["combo"]["used"] == 0
    dups = h["B8"]["evidence"]["zeichen"]
    assert {"q", "x", "~", ",", ".", "/"} <= set(dups)
    assert "KC_KP_ASTERISK" in h["B9"]["message"]
    assert h["B10"]["evidence"]["stillgelegt"] is True


def test_completeness_de_en(report: dict[str, Any]) -> None:
    c = report["completeness"]
    assert c["de"]["missing"] == 0 and c["en"]["missing"] == 0
    assert c["functions"]["missing"] == 0
    statuses = {i["char"]: i["status"] for i in c["de"]["items"]}
    assert statuses["°"] == "cumbersome"


def test_rules_pass(report: dict[str, Any]) -> None:
    assert {r["id"]: r["passed"] for r in report["rules"]} == {
        "no-inner-column-holds": True,
        "neio-arrows": True,
        "bilateral-access": True,
    }


def test_no_errors_for_current_layout(report: dict[str, Any]) -> None:
    assert report["summary"]["error"] == 0


def test_metrics(report: dict[str, Any]) -> None:
    m = report["metrics"]
    for pid in ("de", "en", "shell", "mix"):
        assert 1.0 < m[pid]["kosten_pro_zeichen"] < 3.0
        assert 0.3 < m[pid]["handwechselrate"] < 0.8
        assert abs(sum(m[pid]["fingerlast"].values()) - 1) < 1e-3
    assert m["shell"]["layer_zugriffe_pro_1000"] > m["en"]["layer_zugriffe_pro_1000"]


def test_mix_normalization() -> None:
    assert normalize_mix({"de": 2, "en": 1, "shell": 1}) == {"de": 0.5, "en": 0.25, "shell": 0.25}
    t = mixed({"de": 1, "en": 0, "shell": 0})
    assert t.chars.get("ä", 0) > 0.001
