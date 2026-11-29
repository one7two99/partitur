"""Keycode -> Ausgabe unter einem Host-Layout, inkl. Tottasten und Macro-Simulation.

Vial-Keycodes sind US-HID-Keycodes. Welches Zeichen entsteht, entscheidet das
Tastaturlayout des Betriebssystems (hier als :class:`HostProfile` modelliert).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .keycodes import (
    BASIC,
    BASIC_BY_NAME,
    MOD_KEY,
    Action,
    Basic,
    BasicDef,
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
    mods_label,
    parse,
)
from .profiles import HostProfile, load_host
from .vil import MacroStep

SHIFT_MODS = frozenset({"LSFT", "RSFT"})

DEAD_SYMBOL = {
    "acute": "´",
    "grave": "`",
    "tilde": "~",
    "circumflex": "^",
    "diaeresis": "¨",
    "cedilla": "¸",
    "caron": "ˇ",
    "macron": "¯",
    "breve": "˘",
    "abovedot": "˙",
    "abovering": "˚",
    "doubleacute": "˝",
    "ogonek": "˛",
    "belowdot": "̣",
    "hook": "̉",
    "horn": "̛",
    "stroke": "/",
    "greek": "µ",
    "belowmacron": "ˍ",
}

WHITESPACE_LABEL = {" ": "Space", "\t": "Tab", "\n": "Enter"}


@dataclass(frozen=True)
class Output:
    """Was ein einzelner Tastendruck bewirkt.

    kind: char | dead | function | modifier | shortcut | layer | macro | mouse | media |
          firmware | none | transparent | unknown | tapdance
    """

    kind: str
    label: str  # kurze Anzeige für die Taste
    text: str = ""  # erzeugter Text (char/macro) bzw. Literal einer Tottaste mit Space
    detail: str = ""  # Langform für Tooltips
    dead: str | None = None  # Name der Tottaste
    mods: frozenset[str] = frozenset()
    layer: int | None = None
    layer_op: str | None = None
    macro: int | None = None
    uncertain: bool = False
    key: str | None = None  # Basis-Keycode (kanonischer Name), falls es einer ist

    def to_json(self) -> dict[str, object]:
        d: dict[str, object] = {"kind": self.kind, "label": self.label}
        for k in ("text", "detail", "dead", "layer", "layer_op", "macro", "key"):
            v = getattr(self, k)
            if v not in (None, ""):
                d[k] = v
        if self.mods:
            d["mods"] = sorted(self.mods)
        if self.uncertain:
            d["uncertain"] = True
        return d


def _char_label(c: str) -> str:
    return WHITESPACE_LABEL.get(c, c)


def _level(host: HostProfile, mods: frozenset[str]) -> tuple[int, frozenset[str]]:
    """Host-Ebene (0–3) und die Modifier, die *nicht* in die Ebene eingehen."""
    shift = bool(mods & SHIFT_MODS)
    altgr = host.level3_key is not None and host.level3_key in mods
    rest = mods - SHIFT_MODS
    if altgr:
        rest = rest - {host.level3_key}  # type: ignore[arg-type]
    return (1 if shift else 0) + (2 if altgr else 0), frozenset(rest)


def emit_basic(key: BasicDef, mods: frozenset[str], host: HostProfile) -> Output:
    if key.category == "modifier":
        m = MOD_KEY[key.name]
        lab = mods_label(frozenset({m}))
        return Output("modifier", lab, detail=key.name, mods=frozenset({m}) | mods, key=key.name)
    level, rest = _level(host, mods)
    levels = host.keys.get(key.xkb) if key.xkb else None

    if rest:  # Ctrl/Alt/GUI dabei -> Shortcut
        if key.category == "letter":
            base = key.label.upper()
        elif levels and isinstance(levels[0], str):
            base = _char_label(levels[0])
        else:
            base = key.label
        lab = f"{mods_label(mods)}+{base}"
        return Output("shortcut", lab, detail=lab, mods=mods, key=key.name)

    if levels is not None:
        v = levels[level]
        if isinstance(v, dict) and "dead" in v:
            dk = host.dead_keys.get(v["dead"])
            lit = (dk.space if dk else None) or DEAD_SYMBOL.get(v["dead"], "?")
            return Output(
                "dead",
                lit,
                text=lit,
                dead=v["dead"],
                detail=f"Tottaste {v['dead']} (+Space = {lit})",
                mods=mods,
                key=key.name,
            )
        if isinstance(v, str):
            return Output("char", _char_label(v), text=v, mods=mods, key=key.name)
        return Output(
            "none", "", detail=f"{key.name}: keine Belegung auf Ebene {level}", key=key.name
        )

    kind = {"mouse": "mouse", "media": "media"}.get(key.category, "function")
    if key.name == "KC_ENTER":
        return (
            Output("char", "Enter", text="\n", mods=mods, key=key.name)
            if not mods
            else Output("shortcut", f"{mods_label(mods)}+Enter", mods=mods, key=key.name)
        )
    if key.name == "KC_TAB":
        return (
            Output("char", "Tab", text="\t", mods=mods, key=key.name)
            if not mods
            else Output("shortcut", f"{mods_label(mods)}+Tab", mods=mods, key=key.name)
        )
    if mods:
        lab = f"{mods_label(mods)}+{key.label}"
        return Output("shortcut", lab, detail=lab, mods=mods, key=key.name)
    return Output(kind, key.label, detail=key.name, key=key.name)


def describe(
    action: Action | None,
    host: HostProfile,
    held: frozenset[str] = frozenset(),
    macros: list[list[MacroStep]] | None = None,
) -> Output:
    """Ausgabe einer Aktion beim *Tippen* (für LT/MT: der Tap-Anteil)."""
    if action is None or isinstance(action, NoKey):
        return Output("none", "")
    if isinstance(action, Transparent):
        return Output("transparent", "▽", detail="KC_TRNS")
    if isinstance(action, Basic):
        return emit_basic(action.key, held, host)
    if isinstance(action, Modded):
        inner = action.inner
        if isinstance(inner, Basic):
            return emit_basic(inner.key, held | action.mods, host)
        return describe(inner, host, held | action.mods, macros)
    if isinstance(action, LayerTap | ModTap):
        return describe(action.tap, host, held, macros)
    if isinstance(action, LayerOp):
        lab = f"L{action.layer}" if action.op == "MO" else f"{action.op}{action.layer}"
        return Output(
            "layer",
            lab,
            detail=f"{action.op}({action.layer})",
            layer=action.layer,
            layer_op=action.op,
        )
    if isinstance(action, LayerMod):
        lab = f"L{action.layer}+{mods_label(action.mods)}"
        return Output(
            "layer", lab, detail=action.raw, layer=action.layer, layer_op="LM", mods=action.mods
        )
    if isinstance(action, OneShotMod):
        return Output(
            "modifier", f"OS {mods_label(action.mods)}", detail=action.raw, mods=action.mods
        )
    if isinstance(action, TapDanceRef):
        return Output("tapdance", f"TD{action.index}", detail=action.raw)
    if isinstance(action, MacroRef):
        if macros is not None and 0 <= action.index < len(macros):
            res = simulate_macro(macros[action.index], host)
            return Output(
                "macro",
                res.preview or f"M{action.index}",
                text=res.text,
                detail=f"M{action.index}: {res.preview!r}",
                macro=action.index,
                uncertain=res.uncertain,
            )
        return Output("macro", f"M{action.index}", macro=action.index)
    if isinstance(action, Special):
        return Output(
            "firmware" if action.category == "firmware" else action.category,
            action.label,
            detail=action.name,
            key=action.name,
        )
    if isinstance(action, Unknown):
        return Output("unknown", f"?{action.raw}", detail=action.reason)
    return Output("unknown", f"?{action.raw}", detail="nicht modelliert")


def hold_output(action: Action, host: HostProfile) -> Output | None:
    """Hold-Anteil von LT/MT als eigene Ausgabe."""
    if isinstance(action, LayerTap):
        return Output(
            "layer",
            f"L{action.layer}",
            detail=f"LT → MO({action.layer})",
            layer=action.layer,
            layer_op="MO",
        )
    if isinstance(action, ModTap):
        return Output("modifier", mods_label(action.mods), detail=action.raw, mods=action.mods)
    return None


# --------------------------------------------------------------------------- send_string


def _build_ascii_table() -> dict[str, tuple[BasicDef, bool]]:
    """ASCII -> (Basis-Keycode, Shift) wie QMKs send_string (US-Layout)."""
    us = load_host("us")
    table: dict[str, tuple[BasicDef, bool]] = {}
    for b in BASIC:
        if not b.xkb or b.category == "keypad" or b.name in ("KC_NONUS_HASH", "KC_NONUS_BACKSLASH"):
            continue
        lv = us.keys.get(b.xkb)
        if not lv:
            continue
        for shift, v in ((False, lv[0]), (True, lv[1])):
            if isinstance(v, str) and v not in table:
                table[v] = (b, shift)
    table["\n"] = (BASIC_BY_NAME["KC_ENTER"], False)
    table["\t"] = (BASIC_BY_NAME["KC_TAB"], False)
    return table


_ASCII: dict[str, tuple[BasicDef, bool]] | None = None


def ascii_table() -> dict[str, tuple[BasicDef, bool]]:
    global _ASCII
    if _ASCII is None:
        _ASCII = _build_ascii_table()
    return _ASCII


# --------------------------------------------------------------------------- Simulation


@dataclass
class TypingResult:
    text: str = ""
    tokens: list[str] = field(default_factory=list)  # Text und Funktionssymbole (z. B. ←)
    pending_dead: str | None = None
    uncertain: bool = False
    notes: list[str] = field(default_factory=list)

    @property
    def preview(self) -> str:
        return "".join(self.tokens)


class Typist:
    """Simuliert eine Tastenfolge am Host inkl. Tottasten-Komposition."""

    def __init__(self, host: HostProfile):
        self.host = host
        self.held: set[str] = set()
        self.res = TypingResult()

    def _emit_text(self, s: str) -> None:
        self.res.text += s
        self.res.tokens.append(s)

    def _flush_dead(self, reason: str) -> None:
        if self.res.pending_dead:
            dk = self.host.dead_keys.get(self.res.pending_dead)
            lit = (dk.space if dk else None) or DEAD_SYMBOL.get(self.res.pending_dead, "?")
            self.res.uncertain = True
            self.res.notes.append(
                f"Tottaste {self.res.pending_dead} vor {reason} – Verhalten "
                "hängt von der Eingabemethode ab"
            )
            self._emit_text(lit)
            self.res.pending_dead = None

    def feed(self, out: Output) -> None:
        if out.kind == "char":
            c = out.text
            if self.res.pending_dead:
                dk = self.host.dead_keys.get(self.res.pending_dead)
                composed = dk.compose.get(c) if dk else None
                if c == " " and dk and dk.space:
                    self._emit_text(dk.space)
                elif composed:
                    self._emit_text(composed)
                else:
                    lit = (dk.space if dk else None) or "?"
                    self.res.uncertain = True
                    self.res.notes.append(
                        f"Tottaste {self.res.pending_dead} + {c!r}: keine Komposition – "
                        "Ergebnis hängt von der Eingabemethode ab"
                    )
                    self._emit_text(lit + c)
                self.res.pending_dead = None
            else:
                self._emit_text(c)
        elif out.kind == "dead":
            if self.res.pending_dead:
                dk = self.host.dead_keys.get(self.res.pending_dead)
                composed = dk.compose.get(f"dead:{out.dead}") if dk else None
                if composed:
                    self._emit_text(composed)
                    self.res.pending_dead = None
                    return
                self._flush_dead("einer weiteren Tottaste")
            self.res.pending_dead = out.dead
        elif out.kind in ("function", "shortcut", "media", "mouse"):
            self._flush_dead(out.label)
            self.res.tokens.append(out.label)
        elif out.kind == "modifier":
            pass
        else:
            self.res.tokens.append(f"[{out.label}]")

    def press(self, action: Action | None) -> None:
        if action is None:
            return
        self.feed(describe(action, self.host, frozenset(self.held)))

    def down(self, action: Action | None) -> None:
        if isinstance(action, Basic) and action.key.name in MOD_KEY:
            self.held.add(MOD_KEY[action.key.name])
        else:
            self.press(action)

    def up(self, action: Action | None) -> None:
        if isinstance(action, Basic) and action.key.name in MOD_KEY:
            self.held.discard(MOD_KEY[action.key.name])

    def send_string(self, s: str) -> None:
        table = ascii_table()
        for ch in s:
            if ch not in table:
                self.res.notes.append(f"send_string: {ch!r} nicht im ASCII-Bereich")
                self.res.uncertain = True
                continue
            key, shift = table[ch]
            mods = frozenset(self.held) | (frozenset({"LSFT"}) if shift else frozenset())
            self.feed(emit_basic(key, mods, self.host))


def simulate_macro(steps: list[MacroStep], host: HostProfile) -> TypingResult:
    t = Typist(host)
    for st in steps:
        if st.kind == "text":
            t.send_string("".join(str(a) for a in st.args))
        elif st.kind == "tap":
            for kc in st.args:
                t.press(parse(kc))
        elif st.kind == "down":
            for kc in st.args:
                t.down(parse(kc))
        elif st.kind == "up":
            for kc in st.args:
                t.up(parse(kc))
        elif st.kind in ("delay", "beep"):
            continue
        else:
            t.res.notes.append(f"unbekannte Macro-Aktion {st.kind!r}")
            t.res.uncertain = True
    if t.res.pending_dead:
        t.res.notes.append(f"endet mit offener Tottaste {t.res.pending_dead}")
        t.res.uncertain = True
    return t.res
