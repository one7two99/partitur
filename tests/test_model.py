"""Golden-file tests against appendix A of the work order (Cadence v1.12.3)."""

from __future__ import annotations

from partitur.engine.model import KeyView, LayoutModel
from partitur.engine.render import render_all

from .conftest import FIXTURES


def labels(kv: KeyView) -> dict[str, str]:
    return {s.state: s.output.label for s in kv.slots}


def test_golden_render(model: LayoutModel) -> None:
    golden = (FIXTURES / "golden_render_us-intl.txt").read_text(encoding="utf-8")
    assert render_all(model) == golden


def test_no_unknown_keycodes(model: LayoutModel) -> None:
    assert model.unknown_keycodes() == []


def test_twelve_layers_used(model: LayoutModel) -> None:
    assert [i for i in range(16) if model.is_empty(i)] == [12, 13, 14, 15]


def test_base_layer_appendix_a(model: LayoutModel) -> None:
    def row(r: int) -> list[dict[str, str]]:
        return [labels(model.key(0, r, c)) for c in range(5)]

    top = row(0) + row(4)
    assert [x["tap"] for x in top] == ["q", "w", "f", "p", "b", "j", "l", "u", "y", "'"]
    assert [x.get("hold") for x in top] == [
        "L11",
        "L7",
        "L6",
        None,
        None,
        None,
        None,
        "L6",
        "L7",
        "L11",
    ]
    home = row(1) + row(5)
    assert [x["tap"] for x in home] == list("arstgmneio")
    assert [x.get("hold") for x in home] == [
        "Gui",
        "Alt",
        "Ctl",
        "Sft",
        None,
        None,
        "Sft",
        "Ctl",
        "AltGr",
        "Gui",
    ]
    bottom = row(2) + row(6)
    assert [x["tap"] for x in bottom] == list("zxcdvkh,./")
    assert [x.get("hold") for x in bottom] == [
        "L8",
        "L9",
        None,
        None,
        None,
        None,
        None,
        None,
        "L9",
        "L8",
    ]


def test_thumbs(model: LayoutModel) -> None:
    space, tab = model.key(0, 3, 0), model.key(0, 3, 1)
    enter, bksp = model.key(0, 7, 0), model.key(0, 7, 1)
    assert labels(space) == {"tap": "Space", "hold": "L4", "tap_hold": "L5"}
    assert labels(tab) == {"tap": "Tab", "hold": "L1"}
    assert labels(enter) == {"tap": "Enter", "hold": "L3"} and enter.kind == "layertap"
    assert labels(bksp) == {"tap": "Bksp", "hold": "L2"} and bksp.kind == "layertap"
    # physical position: left outer Space, inner Tab; right inner Enter, outer Bksp
    assert space.phys.column == "thumb_outer" and tab.phys.column == "thumb_inner"
    assert enter.phys.column == "thumb_inner" and bksp.phys.column == "thumb_outer"
    assert space.phys.x < tab.phys.x < enter.phys.x < bksp.phys.x


def test_dead_quote_on_base(model: LayoutModel) -> None:
    q = model.key(0, 4, 4).slot("tap")
    assert q is not None and q.output.kind == "dead" and q.output.dead == "acute"


def test_l1_umlauts(model: LayoutModel) -> None:
    assert labels(model.key(1, 1, 0)) == {"tap": "ä", "hold": "Ä"}
    assert labels(model.key(1, 1, 2))["tap"] == "ß"
    assert labels(model.key(1, 1, 1))["tap"] == "€"
    assert labels(model.key(1, 4, 2)) == {"tap": "ü", "hold": "Ü"}
    assert labels(model.key(1, 5, 4)) == {"tap": "ö", "hold": "Ö"}
    assert labels(model.key(1, 7, 1))["tap"] == "Esc"


def test_l2_symbols_tap_hold_dt(model: LayoutModel) -> None:
    assert labels(model.key(2, 4, 1)) == {"tap": "(", "hold": ")", "double_tap": ")"}
    assert labels(model.key(2, 4, 4)) == {"tap": "{", "hold": "}", "double_tap": "}"}
    assert labels(model.key(2, 1, 3)) == {"tap": "*", "hold": "@"}
    assert labels(model.key(2, 1, 2)) == {"tap": "!", "hold": "&"}


def test_l7_macros(model: LayoutModel) -> None:
    assert labels(model.key(7, 1, 1))["tap"] == "2>&1"
    assert labels(model.key(7, 5, 2)) == {"tap": "$()←", "hold": "${}←"}
    assert labels(model.key(7, 5, 1)) == {"tap": "/", "hold": "~/", "double_tap": "../"}


def test_transparent_origin(model: LayoutModel) -> None:
    kv = model.key(3, 7, 0)  # L3 Enter position is KC_TRNS
    assert kv.kind == "transparent" and kv.transparent_origin is not None
    assert kv.transparent_origin.raw == "LT3(KC_ENTER)"


def test_resources_appendix_a(model: LayoutModel) -> None:
    r = model.resources()
    assert r["tap_dance"]["free"] == [4, 5, 16, 17, 18, 19, 51, 59, 60, 61, 62, 63]
    assert r["macro"]["free"] == list(range(20, 32))
    assert r["combo"]["used"] == 0 and r["key_override"]["used"] == 0
    assert r["layers"]["empty"] == [12, 13, 14, 15]


def test_settings_named(model: LayoutModel) -> None:
    s = {e["name"]: e["value"] for e in model.to_json()["settings"]}
    assert s["Tapping Term"] == 200
    assert s["Quick Tap Term"] == 200
    assert s["Permissive Hold"] is False
