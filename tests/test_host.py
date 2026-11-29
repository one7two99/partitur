from __future__ import annotations

import pytest

from partitur.engine.host import describe, simulate_macro
from partitur.engine.keycodes import parse
from partitur.engine.profiles import HostProfile, load_host
from partitur.engine.vil import MacroStep, VialFile


def out(raw: str, host: HostProfile) -> tuple[str, str]:
    o = describe(parse(raw), host)
    return o.kind, o.text or o.label


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("RALT(KC_Q)", "ä"),
        ("RALT(KC_Y)", "ü"),
        ("RALT(KC_P)", "ö"),
        ("RALT(KC_S)", "ß"),
        ("RALT(KC_5)", "€"),
        ("RALT(KC_2)", "²"),
        ("RALT(KC_3)", "³"),
        ("RALT(KC_M)", "µ"),
        ("RSFT(RALT(KC_S))", "§"),
        ("RSFT(RALT(KC_SCOLON))", "°"),
        ("RALT(KC_QUOTE)", "'"),
        ("RSFT(RALT(KC_QUOTE))", '"'),
        ("RALT(KC_GRAVE)", "`"),
        ("LSFT(KC_1)", "!"),
        ("KC_KP_ASTERISK", "*"),
        ("KC_A", "a"),
        ("LSFT(KC_A)", "A"),
    ],
)
def test_us_intl_chars(raw: str, expected: str, us_intl: HostProfile) -> None:
    assert out(raw, us_intl) == ("char", expected)


@pytest.mark.parametrize(
    ("raw", "dead"),
    [
        ("KC_QUOTE", "acute"),
        ("LSFT(KC_QUOTE)", "diaeresis"),
        ("KC_GRAVE", "grave"),
        ("LSFT(KC_GRAVE)", "tilde"),
        ("LSFT(KC_6)", "circumflex"),
    ],
)
def test_us_intl_dead_keys(raw: str, dead: str, us_intl: HostProfile) -> None:
    o = describe(parse(raw), us_intl)
    assert o.kind == "dead" and o.dead == dead


def test_dead_key_literals(us_intl: HostProfile) -> None:
    lit = {
        d: us_intl.dead_keys[d].space
        for d in ("acute", "diaeresis", "grave", "tilde", "circumflex")
    }
    assert lit == {"acute": "'", "diaeresis": '"', "grave": "`", "tilde": "~", "circumflex": "^"}


def test_us_and_de_comparison() -> None:
    us, de = load_host("us"), load_host("de")
    assert out("KC_QUOTE", us) == ("char", "'")
    assert out("KC_SCOLON", de) == ("char", "ö")
    assert out("KC_Y", de) == ("char", "z")
    assert out("RALT(KC_Q)", de) == ("char", "@")


def test_shortcuts(us_intl: HostProfile) -> None:
    assert describe(parse("LCTL(KC_C)"), us_intl).label == "Ctl+C"
    assert describe(parse("SGUI(KC_1)"), us_intl).label == "Sft+Gui+1"
    assert describe(parse("LGUI(KC_LEFT)"), us_intl).kind == "shortcut"


def test_macros_resolve_dead_keys(vil: VialFile, us_intl: HostProfile) -> None:
    def prev(i: int) -> str:
        return simulate_macro(vil.macros[i], us_intl).preview

    assert prev(2) == "'"  # M2: ' + Space
    assert prev(4) == '"'  # M4: " + Space
    assert prev(19) == "`"  # M19: ` + Space
    assert prev(3) == "```"  # M3
    assert prev(7) == "2>&1"
    assert prev(8) == "$()←"
    assert prev(16) == "Ä" and prev(17) == "Ü" and prev(18) == "Ö"


def test_macro_text_with_dead_char_is_flagged(vil: VialFile, us_intl: HostProfile) -> None:
    r = simulate_macro(vil.macros[1], us_intl)  # M1: text "~/"
    assert r.uncertain
    assert any("tilde" in n for n in r.notes)


def test_macro_delay_and_compose(us_intl: HostProfile) -> None:
    steps = [
        MacroStep("tap", ("KC_QUOTE",)),
        MacroStep("delay", (50,)),
        MacroStep("tap", ("KC_E",)),
    ]
    r = simulate_macro(steps, us_intl)
    assert r.text == "é" and not r.uncertain
