"""Phase 3: typing data, corpus, combos, proposals/simulation, bundle."""

from __future__ import annotations

import copy
import json
import shutil
from pathlib import Path
from typing import Any

import pytest

from partitur.engine.analysis import analyze
from partitur.engine.corpus import import_corpus, parse_shell_history
from partitur.engine.keybr import Filter, KeybrStore, build_cache
from partitur.engine.model import LayoutModel, build_model
from partitur.engine.profiles import load_host, load_keyboard
from partitur.engine.proposals import (
    Proposal,
    ProposalError,
    load_proposal,
    load_state,
    set_status,
    simulate,
    validate,
)
from partitur.engine.reach import build_graph
from partitur.engine.summary import build_summary
from partitur.engine.typing import heatmap, key_map, td_effect, trends, weaknesses
from partitur.engine.vil import parse_vil

from .conftest import FIXTURES, VIL

# --------------------------------------------------------------------------- Typing data


@pytest.fixture()
def store(tmp_path: Path) -> KeybrStore:
    src = tmp_path / "typing-data.json"
    shutil.copy(FIXTURES / "keybr_small.json", src)
    build_cache(src, tmp_path / "keybr.sqlite")
    return KeybrStore(tmp_path / "keybr.sqlite")


def test_key_map_types(model: LayoutModel) -> None:
    km = key_map(model)
    assert km["a"].type == "td_hrm" and km["a"].finger == "pinky"
    assert km["q"].type == "td_layer"
    assert km[" "].type == "td_layer" and km[" "].finger == "thumb"
    assert km["g"].type == "normal"
    assert km["1"].layer == 3 and km["1"].type == "layer_key"
    assert km["A"].row == km["a"].row


def test_heatmap_and_trends(store: KeybrStore, model: LayoutModel) -> None:
    h = heatmap(store, model, Filter())
    keys = {k["char"]: k for k in h["keys"]}
    assert keys[" "]["hits"] == 34 and keys["a"]["type"] == "td_hrm"
    t = trends(store, model, Filter(), ["a"], "month")
    assert len(t["overall"]) == 5  # 5 sessions in 5 months
    assert t["filtered"]["chars"]["a"]


def test_td_effect_with_small_data(store: KeybrStore, model: LayoutModel) -> None:
    r = td_effect(store, model, Filter(), Filter(layout="en-colemak-dh-wide"))
    assert r["space"]["type"] == "td_layer"
    assert isinstance(r["conclusion"], list)
    w = weaknesses(store, model, Filter())
    assert {k["char"] for k in w["keys"]} <= {" ", "a", "u", "q", "1"}


# --------------------------------------------------------------------------- Corpus


def test_shell_history_formats() -> None:
    fish = "- cmd: git status\n  when: 1700000000\n- cmd: echo 'a\\nb'\n  when: 1700000001\n"
    assert parse_shell_history(fish) == ["git status\n", "echo 'a\nb'\n"]
    zsh = ": 1700000000:0;ls -la\n: 1700000001:0;cd ~\n"
    assert parse_shell_history(zsh) == ["ls -la\n", "cd ~\n"]
    bash = "#1700000000\nls\nmake test\n"
    assert parse_shell_history(bash) == ["ls\n", "make test\n"]


def test_corpus_stores_only_counts(tmp_path: Path) -> None:
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    (corpus / "note.txt").write_text("Secret sentence about „Partitur“.\n", encoding="utf-8")
    (corpus / "shell_history").write_text("- cmd: export TOKEN=abc123\n", encoding="utf-8")
    res = import_corpus(corpus, tmp_path / "cache")
    assert res["texts"] == 1 and res["shell_commands"] == 1
    raw = (tmp_path / "cache" / "corpus_own.json").read_text(encoding="utf-8")
    data = json.loads(raw)
    assert "Secret" not in raw and "TOKEN=abc123" not in raw
    assert data["chars"]['"'] == 2  # typographic quotes normalized
    assert all(len(b) == 2 for b in data["bigrams"])


# --------------------------------------------------------------------------- Combos


def _model_with(patch: dict[str, Any]) -> LayoutModel:
    data = json.loads(VIL.read_text())
    for key, (idx, value) in patch.items():
        data[key][idx] = value
    return build_model(parse_vil(data), load_host("us-intl"), load_keyboard())


def test_combo_layer_access_and_output() -> None:
    m = _model_with({"combo": (0, ["KC_C", "KC_D", "KC_NO", "KC_NO", "MO(10)"])})
    g = build_graph(m)
    assert [p.label for p in g.access[10]] == ["Combo C+D"]
    w = g.best("k:KC_COPY")
    assert w is not None and len(w.access.held_positions) == 2
    m2 = _model_with({"combo": (1, ["KC_C", "KC_D", "KC_NO", "KC_NO", "KC_ESCAPE"])})
    ways = build_graph(m2).ways["k:KC_ESCAPE"]
    combo = [w for w in ways if w.kind == "combo"]
    assert combo and combo[0].steps() == ["press together Combo C+D (L0, left)"]
    assert {(k["row"], k["col"]) for k in combo[0].keys()}  # noqa: SIM118 == {(2, 2), (2, 3)}


def test_combo_same_finger_far_apart_rejected() -> None:
    # W (ring, top) and X (ring, bottom) – same finger, not adjacent
    m = _model_with({"combo": (0, ["TD(11)", "TD(15)", "KC_NO", "KC_NO", "KC_ESCAPE"])})
    assert all(w.kind != "combo" for w in build_graph(m).ways.get("k:KC_ESCAPE", []))


# --------------------------------------------------------------------------- Proposals

BASE = {
    "id": "P-900",
    "title": "Test proposal Esc",
    "category": "ergonomics",
    "rationale": "Test",
    "expected_effect": "Test",
    "risk": "none",
}


def test_validate_errors() -> None:
    assert validate({"id": "X"})  # many errors
    errs = validate(
        {**BASE, "changes": [{"layer": 0, "row": 9, "col": 0, "from": "a", "to": "b"}], "foo": 1}
    )
    assert any("matrix" in e for e in errs) and any("foo" in e for e in errs)
    assert validate({**BASE, "changes": []}) == []


def test_simulate_combo_proposal(model: LayoutModel) -> None:
    p = Proposal(
        {
            **BASE,
            "changes": [],
            "combo_changes": [{"index": 0, "value": ["KC_C", "KC_D", "KC_NO", "KC_NO", "MO(10)"]}],
        }
    )
    sim = simulate(model, p)
    assert sim["valid"]
    gone = {f["id"] for f in sim["findings"]["removed"]}
    assert "unreachable-L10" in gone


def test_simulate_detects_conflicts_and_locked(model: LayoutModel) -> None:
    p = Proposal(
        {
            **BASE,
            "changes": [
                {"layer": 0, "row": 3, "col": 0, "from": "TD(21)", "to": "KC_SPACE"},  # locked
                {"layer": 0, "row": 0, "col": 3, "from": "KC_X", "to": "KC_P"},  # wrong from
            ],
        }
    )
    sim = simulate(model, p)
    assert not sim["valid"]
    assert any("expected KC_X" in x for x in sim["problems"])
    assert any("thumbs" in x for x in sim["constraint_violations"])


def test_simulate_rule_violation(model: LayoutModel) -> None:
    # G (inner column) with a layer hold violates the locked rule
    p = Proposal(
        {**BASE, "changes": [{"layer": 0, "row": 1, "col": 4, "from": "KC_G", "to": "LT1(KC_G)"}]}
    )
    sim = simulate(model, p)
    assert not sim["valid"]
    assert any("no-inner-column-holds" in x for x in sim["constraint_violations"])


def test_status_roundtrip(tmp_path: Path) -> None:
    (tmp_path / "P-900.json").write_text(json.dumps({**BASE, "changes": []}))
    assert load_proposal(tmp_path / "P-900.json").id == "P-900"
    set_status(tmp_path, "P-900", "accepted")
    state = load_state(tmp_path)["P-900"]
    assert state["status"] == "accepted" and "changed_at" in state
    with pytest.raises(ProposalError):
        set_status(tmp_path, "P-900", "maybe")


def test_status_legacy_german_values(tmp_path: Path) -> None:
    """Older state.json files use German status values and the key "geaendert"."""
    (tmp_path / "state.json").write_text(
        json.dumps(
            {
                "P-001": {"status": "angenommen", "geaendert": "2026-11-29T15:27:28+00:00"},
                "P-002": {"status": "neu", "geaendert": "2026-11-29T15:27:12+00:00"},
                "P-003": {"status": "abgelehnt", "geaendert": "2026-11-29T15:28:00+00:00"},
            }
        )
    )
    state = load_state(tmp_path)
    assert {k: v["status"] for k, v in state.items()} == {
        "P-001": "accepted",
        "P-002": "new",
        "P-003": "rejected",
    }
    assert state["P-001"] == {"status": "accepted", "changed_at": "2026-11-29T15:27:28+00:00"}
    # legacy input values are accepted, the file is rewritten in English
    set_status(tmp_path, "P-002", "abgelehnt")
    raw = json.loads((tmp_path / "state.json").read_text())
    assert raw["P-002"]["status"] == "rejected"
    assert all("geaendert" not in e and "changed_at" in e for e in raw.values())
    assert raw["P-001"]["status"] == "accepted"


def test_simulate_does_not_touch_original(model: LayoutModel) -> None:
    before = copy.deepcopy(model.vil.raw)
    simulate(
        model,
        Proposal(
            {
                **BASE,
                "changes": [
                    {"layer": 1, "row": 4, "col": 3, "from": "KC_NO", "to": "RSA(KC_SCOLON)"}
                ],
            }
        ),
    )
    assert model.vil.raw == before


# --------------------------------------------------------------------------- Bundle


def test_summary_md(model: LayoutModel) -> None:
    rep = analyze(model)
    md = build_summary(model, rep, None, [])
    for part in (
        "## Constraints and rules",
        "## Layers",
        "## Tap dances",
        "## Macros",
        "## Free resources",
        "## Findings",
        "## Completeness",
        "## Metrics",
        "## For proposals",
        "🔒 `thumbs`",
        "[B2]",
    ):
        assert part in md, part
    assert len(md) < 40_000
