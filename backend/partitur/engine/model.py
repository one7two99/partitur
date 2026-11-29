"""Aufgelöstes Layoutmodell: pro Layer und Taste alle Zustände und ihre Ausgaben."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .host import Output, describe, hold_output, simulate_macro
from .keycodes import (
    Action,
    LayerOp,
    LayerTap,
    MacroRef,
    ModTap,
    NoKey,
    Special,
    TapDanceRef,
    Transparent,
    Unknown,
    iter_unknown,
    parse,
)
from .profiles import HostProfile, KeyboardProfile, PhysKey, describe_settings
from .vil import VialFile

STATES = ("tap", "hold", "double_tap", "tap_hold")
STATE_SHORT = {"tap": "", "hold": "", "double_tap": "DT:", "tap_hold": "TH:"}


@dataclass
class SlotView:
    state: str  # tap | hold | double_tap | tap_hold
    raw: str
    action: Action
    output: Output

    def to_json(self) -> dict[str, Any]:
        return {"state": self.state, "raw": self.raw, **self.output.to_json()}


@dataclass
class KeyView:
    layer: int
    row: int
    col: int
    raw: str
    kind: str  # basic | tapdance | layertap | modtap | layer | macro | transparent | none | other
    slots: list[SlotView]
    phys: PhysKey
    tap_dance: int | None = None
    tapping_term: int | None = None
    transparent_origin: KeyView | None = None
    unknown: list[Unknown] = field(default_factory=list)

    def slot(self, state: str) -> SlotView | None:
        for s in self.slots:
            if s.state == state:
                return s
        return None

    def to_json(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            "layer": self.layer,
            "row": self.row,
            "col": self.col,
            "raw": self.raw,
            "kind": self.kind,
            "slots": [s.to_json() for s in self.slots],
        }
        if self.tap_dance is not None:
            d["tap_dance"] = self.tap_dance
            d["tapping_term"] = self.tapping_term
        if self.transparent_origin is not None:
            o = self.transparent_origin
            d["transparent_origin"] = {
                "layer": o.layer,
                "raw": o.raw,
                "slots": [s.to_json() for s in o.slots],
            }
        if self.unknown:
            d["unknown"] = [{"raw": u.raw, "reason": u.reason} for u in self.unknown]
        return d


@dataclass
class LayoutModel:
    vil: VialFile
    host: HostProfile
    keyboard: KeyboardProfile
    layers: list[list[KeyView]]  # [layer] -> Tasten in Profilreihenfolge

    def key(self, layer: int, row: int, col: int) -> KeyView:
        for k in self.layers[layer]:
            if k.row == row and k.col == col:
                return k
        raise KeyError((layer, row, col))

    def is_empty(self, layer: int) -> bool:
        return self.vil.is_layer_empty(layer)

    def unknown_keycodes(self) -> list[dict[str, Any]]:
        out = []
        for layer in self.layers:
            for k in layer:
                for u in k.unknown:
                    out.append(
                        {
                            "layer": k.layer,
                            "row": k.row,
                            "col": k.col,
                            "raw": u.raw,
                            "reason": u.reason,
                        }
                    )
        for td in self.vil.tap_dances:
            for state, a in td.slots().items():
                for u in iter_unknown(a):
                    out.append(
                        {"tap_dance": td.index, "state": state, "raw": u.raw, "reason": u.reason}
                    )
        for i, steps in enumerate(self.vil.macros):
            for st in steps:
                if st.kind in ("tap", "down", "up"):
                    for kc in st.args:
                        for u in iter_unknown(parse(kc)):
                            out.append({"macro": i, "raw": u.raw, "reason": u.reason})
        return out

    def resources(self) -> dict[str, Any]:
        v = self.vil
        td_free = [t.index for t in v.tap_dances if t.is_empty]
        m_free = [i for i, m in enumerate(v.macros) if not m]
        c_free = [c.index for c in v.combos if c.is_empty]
        ko_free = [k.index for k in v.key_overrides if k.is_empty]
        ark_free = [
            i for i, a in enumerate(v.alt_repeat_keys) if a.get("keycode", "KC_NO") == "KC_NO"
        ]
        empty_layers = [i for i in range(v.num_layers) if v.is_layer_empty(i)]
        return {
            "tap_dance": {
                "total": len(v.tap_dances),
                "used": len(v.tap_dances) - len(td_free),
                "free": td_free,
            },
            "macro": {"total": len(v.macros), "used": len(v.macros) - len(m_free), "free": m_free},
            "combo": {"total": len(v.combos), "used": len(v.combos) - len(c_free), "free": c_free},
            "key_override": {
                "total": len(v.key_overrides),
                "used": len(v.key_overrides) - len(ko_free),
                "free": ko_free,
            },
            "alt_repeat_key": {
                "total": len(v.alt_repeat_keys),
                "used": len(v.alt_repeat_keys) - len(ark_free),
                "free": ark_free,
            },
            "layers": {
                "total": v.num_layers,
                "used": v.num_layers - len(empty_layers),
                "empty": empty_layers,
            },
        }

    def to_json(self) -> dict[str, Any]:
        v = self.vil
        return {
            "source": v.path.name if v.path else None,
            "host": {"id": self.host.id, "name": self.host.name, "xkb": self.host.xkb},
            "keyboard": {
                "id": self.keyboard.id,
                "name": self.keyboard.name,
                "keys": [
                    {
                        "row": k.row,
                        "col": k.col,
                        "x": k.x,
                        "y": k.y,
                        "rot": k.rot,
                        "hand": k.hand,
                        "finger": k.finger,
                        "row_name": k.row_name,
                        "column": k.column,
                    }
                    for k in self.keyboard.keys
                ],
            },
            "layers": [
                {"index": i, "empty": self.is_empty(i), "keys": [k.to_json() for k in layer]}
                for i, layer in enumerate(self.layers)
            ],
            "tap_dances": [
                {
                    "index": t.index,
                    "term": t.tapping_term,
                    "empty": t.is_empty,
                    "slots": {
                        st: describe(a, self.host, macros=v.macros).to_json() | {"raw": a.raw}
                        for st, a in t.slots().items()
                    },
                }
                for t in v.tap_dances
            ],
            "macros": [
                {
                    "index": i,
                    "empty": not steps,
                    "steps": [[s.kind, *s.args] for s in steps],
                    **_macro_json(steps, self.host),
                }
                for i, steps in enumerate(v.macros)
            ],
            "settings": describe_settings(v.settings),
            "resources": self.resources(),
            "unknown_keycodes": self.unknown_keycodes(),
        }


def _macro_json(steps: Any, host: HostProfile) -> dict[str, Any]:
    if not steps:
        return {"preview": "", "text": ""}
    r = simulate_macro(steps, host)
    return {"preview": r.preview, "text": r.text, "uncertain": r.uncertain, "notes": r.notes}


def _slot(state: str, action: Action, host: HostProfile, vil: VialFile) -> SlotView:
    return SlotView(state, action.raw, action, describe(action, host, macros=vil.macros))


def _build_key(vil: VialFile, host: HostProfile, layer: int, pk: PhysKey) -> KeyView:
    raw = vil.keycode(layer, pk.row, pk.col)
    action = parse(raw)
    if action is None:
        raise ValueError(f"L{layer} {pk.pos}: Profil erwartet eine Taste, .vil enthält -1")
    kv = KeyView(layer, pk.row, pk.col, str(raw), "basic", [], pk, unknown=iter_unknown(action))

    if isinstance(action, NoKey):
        kv.kind = "none"
    elif isinstance(action, Transparent):
        kv.kind = "transparent"
    elif isinstance(action, TapDanceRef):
        kv.kind = "tapdance"
        kv.tap_dance = action.index
        if 0 <= action.index < len(vil.tap_dances):
            td = vil.tap_dances[action.index]
            kv.tapping_term = td.tapping_term
            for st, a in td.slots().items():
                if not isinstance(a, NoKey):
                    kv.slots.append(_slot(st, a, host, vil))
        else:
            kv.unknown.append(Unknown(str(raw), f"Tap-Dance {action.index} existiert nicht"))
    elif isinstance(action, LayerTap | ModTap):
        kv.kind = "layertap" if isinstance(action, LayerTap) else "modtap"
        kv.slots.append(_slot("tap", action.tap, host, vil))
        hold = hold_output(action, host)
        if hold:
            kv.slots.append(SlotView("hold", action.raw, action, hold))
    else:
        if isinstance(action, LayerOp):
            kv.kind = "layer"
        elif isinstance(action, MacroRef):
            kv.kind = "macro"
        elif isinstance(action, Special | Unknown):
            kv.kind = "other"
        kv.slots.append(_slot("tap", action, host, vil))
    return kv


def build_model(vil: VialFile, host: HostProfile, keyboard: KeyboardProfile) -> LayoutModel:
    if (vil.rows, vil.cols) != (keyboard.rows, keyboard.cols):
        raise ValueError(
            f"Matrix der .vil ({vil.rows}×{vil.cols}) passt nicht zum Keyboard-Profil "
            f"{keyboard.id} ({keyboard.rows}×{keyboard.cols})"
        )
    layers = [
        [_build_key(vil, host, li, pk) for pk in keyboard.keys] for li in range(vil.num_layers)
    ]
    # KC_TRNS fällt auf den Default-Layer 0 durch (Aktivierung aus dem Basis-Layer).
    for li in range(1, len(layers)):
        for kv in layers[li]:
            if kv.kind == "transparent":
                kv.transparent_origin = layers[0][keyboard.keys.index(kv.phys)]
    return LayoutModel(vil, host, keyboard, layers)
