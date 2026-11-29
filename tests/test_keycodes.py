from __future__ import annotations

import pytest

from partitur.engine.keycodes import (
    Basic,
    LayerMod,
    LayerOp,
    LayerTap,
    MacroRef,
    Modded,
    ModTap,
    NoKey,
    OneShotMod,
    Special,
    TapDanceRef,
    Transparent,
    Unknown,
    parse,
)


@pytest.mark.parametrize(
    ("legacy", "modern"),
    [
        ("KC_BSPACE", "KC_BACKSPACE"),
        ("KC_SCOLON", "KC_SEMICOLON"),
        ("KC_LCTRL", "KC_LEFT_CTRL"),
        ("KC_PGDOWN", "KC_PAGE_DOWN"),
        ("KC_PSCREEN", "KC_PRINT_SCREEN"),
        ("KC_SCROLLLOCK", "KC_SCROLL_LOCK"),
        ("KC_APPLICATION", "KC_APPLICATION"),
        ("KC_AGIN", "KC_AGAIN"),
        ("KC_PSTE", "KC_PASTE"),
        ("KC_BSPC", "KC_BACKSPACE"),
        ("KC_LBRACKET", "KC_LEFT_BRACKET"),
        ("KC_MS_U", "MS_UP"),
        ("KC_BTN1", "MS_BTN1"),
        ("KC_WH_D", "MS_WHLD"),
        ("KC_RALT", "KC_RIGHT_ALT"),
    ],
)
def test_legacy_and_modern_aliases(legacy: str, modern: str) -> None:
    a, b = parse(legacy), parse(modern)
    assert isinstance(a, Basic) and isinstance(b, Basic)
    assert a.key == b.key


def test_special_values() -> None:
    assert parse(-1) is None
    assert isinstance(parse("KC_NO"), NoKey)
    assert isinstance(parse("KC_TRNS"), Transparent)
    assert isinstance(parse("_______"), Transparent)


def test_vial_layer_tap_syntax() -> None:
    a = parse("LT3(KC_ENTER)")
    assert isinstance(a, LayerTap) and a.layer == 3
    assert isinstance(a.tap, Basic) and a.tap.key.name == "KC_ENTER"
    b = parse("LT(12, KC_BSPACE)")
    assert isinstance(b, LayerTap) and b.layer == 12


@pytest.mark.parametrize(
    ("raw", "op", "layer"),
    [
        ("MO(1)", "MO", 1),
        ("DF(5)", "DF", 5),
        ("TG(2)", "TG", 2),
        ("TO(0)", "TO", 0),
        ("TT(3)", "TT", 3),
        ("OSL(4)", "OSL", 4),
    ],
)
def test_layer_ops(raw: str, op: str, layer: int) -> None:
    a = parse(raw)
    assert isinstance(a, LayerOp) and (a.op, a.layer) == (op, layer)


def test_mod_wrappers() -> None:
    a = parse("RALT(KC_Q)")
    assert isinstance(a, Modded) and a.mods == {"RALT"}
    b = parse("SGUI(KC_LEFT)")
    assert isinstance(b, Modded) and b.mods == {"LSFT", "LGUI"}
    c = parse("LCTL(LSFT(KC_C))")
    assert isinstance(c, Modded) and c.mods == {"LCTL", "LSFT"}
    assert isinstance(c.inner, Basic) and c.inner.key.name == "KC_C"
    d = parse("C_S(KC_V)")
    assert isinstance(d, Modded) and d.mods == {"LCTL", "LSFT"}


def test_mod_tap_variants() -> None:
    a = parse("LSFT_T(KC_T)")
    assert isinstance(a, ModTap) and a.mods == {"LSFT"}
    b = parse("MT(MOD_LCTL | MOD_LALT, KC_S)")
    assert isinstance(b, ModTap) and b.mods == {"LCTL", "LALT"}
    c = parse("HYPR_T(KC_ESC)")
    assert isinstance(c, ModTap) and len(c.mods) == 4
    d = parse("OSM(MOD_LSFT)")
    assert isinstance(d, OneShotMod)
    e = parse("LM(2, MOD_LSFT)")
    assert isinstance(e, LayerMod) and e.layer == 2


def test_td_macro_specials() -> None:
    assert parse("TD(46)") == TapDanceRef("", 46)
    assert parse("M19") == MacroRef("", 19)
    assert isinstance(parse("QK_BOOT"), Special)
    assert isinstance(parse("QK_REBOOT"), Special)
    assert isinstance(parse("CW_TOGG"), Special)
    assert isinstance(parse("RESET"), Special)


def test_shifted_aliases() -> None:
    a = parse("KC_TILD")
    assert isinstance(a, Modded) and a.mods == {"LSFT"}
    assert isinstance(a.inner, Basic) and a.inner.key.name == "KC_GRAVE"


def test_numeric_keycodes() -> None:
    a = parse("0x0204")  # LSFT(KC_A)
    assert isinstance(a, Modded) and a.mods == {"LSFT"}
    assert isinstance(parse("0x7e00"), Unknown)


def test_unknown_is_reported_not_swallowed() -> None:
    a = parse("KC_FOOBAR")
    assert isinstance(a, Unknown)
    assert a.raw == "KC_FOOBAR"
    b = parse("LT3(KC_FOOBAR)")
    assert isinstance(b, LayerTap) and isinstance(b.tap, Unknown)
