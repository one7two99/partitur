"""Generation graph: ways, costs, impossibilities, unreachable layers."""

from __future__ import annotations

import copy
import json

import pytest

from partitur.engine.model import LayoutModel, build_model
from partitur.engine.profiles import load_host, load_keyboard
from partitur.engine.reach import Graph, build_graph, char_target, shortcut_target
from partitur.engine.vil import parse_vil

from .conftest import VIL

WANTED = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789äöüÄÖÜß€§°²³µ´éè")


@pytest.fixture(scope="module")
def graph(model: LayoutModel) -> Graph:
    return build_graph(model, WANTED)


def test_layer_access(graph: Graph) -> None:
    labels = {layer: [p.label for p in ps] for layer, ps in graph.access.items()}
    assert labels[1] == ["Tab"]
    assert labels[4] == ["Space"]
    assert "Space Tap-Hold" in labels[5]
    assert set(labels[6]) == {"F", "U"}
    assert set(labels[11]) == {"Q", "'"}
    assert 10 not in graph.access  # L10 has no access


def test_plain_letter_and_shift(graph: Graph) -> None:
    a = graph.char("a")
    assert a is not None and a.held_count == 0 and a.final.layer == 0
    big = graph.char("A")
    assert big is not None and [m.logical for m in big.mods] == ["shift"]
    # Shift comes from the opposite hand (N) because A is on the left
    assert big.mods[0].label == "N"


def test_umlauts_and_altgr(graph: Graph) -> None:
    for c in "äöüß€":
        w = graph.char(c)
        assert w is not None and w.final.layer == 1, c
    para = graph.char("§")
    assert para is not None
    assert {m.logical for m in para.mods} == {"shift"}  # L1 ß (RALT+S) + Shift
    mu = graph.char("µ")
    assert mu is not None and {m.logical for m in mu.mods} == {"altgr"}


def test_dead_key_and_compose(graph: Graph) -> None:
    tilde = graph.char("~")
    assert tilde is not None and "dead_key" in tilde.flags
    acute = graph.char("é")
    assert acute is not None and acute.kind == "compose"
    assert graph.char("´") is not None  # dead key ' twice


def test_no_way_uses_held_key_or_finger(graph: Graph) -> None:
    kb = graph.model.keyboard
    for ways in graph.ways.values():
        for w in ways:
            held = [(t.row, t.col) for t in w.access.held] + [(m.row, m.col) for m in w.mods]
            final = (w.final.row, w.final.col)
            assert final not in held
            fingers = [(kb.key_at(*p).hand, kb.key_at(*p).finger) for p in held]  # type: ignore[union-attr]
            fk = kb.key_at(*final)
            assert fk is not None and (fk.hand, fk.finger) not in fingers
            assert len(set(fingers)) == len(fingers)


def test_same_key_impossible_f8(graph: Graph) -> None:
    f8 = graph.best("k:KC_F8")
    assert f8 is not None
    assert [t.label for t in f8.access.triggers] == ["U"]
    assert all(t.label != "F" for w in graph.ways["k:KC_F8"] for t in w.access.triggers)


def test_shortcuts_respect_hrm(graph: Graph) -> None:
    cc = graph.best(shortcut_target(["ctrl"], "KC_C"))
    assert cc is not None
    assert cc.mods[0].label == "E"  # S (left, middle finger) collides with C
    alt_tab = graph.best(shortcut_target(["alt"], "KC_TAB"))
    assert alt_tab is not None and alt_tab.mods[0].label == "R"  # RAlt is AltGr


def test_unreachable_layer_detected_and_fixable() -> None:
    data = json.loads(VIL.read_text())
    m = build_model(parse_vil(data), load_host("us-intl"), load_keyboard())
    assert 10 not in build_graph(m).access
    patched = copy.deepcopy(data)
    patched["tap_dance"][16] = ["KC_C", "MO(10)", "KC_NO", "KC_NO", 200]
    patched["layout"][0][2][2] = "TD(16)"
    m2 = build_model(parse_vil(patched), load_host("us-intl"), load_keyboard())
    g2 = build_graph(m2)
    assert [p.label for p in g2.access[10]] == ["C"]
    copy_way = g2.best("k:KC_COPY")
    assert copy_way is not None and copy_way.final.layer == 10


def test_char_target_helper() -> None:
    assert char_target("x") == "c:x"
