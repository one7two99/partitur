"""Lesen und Schreiben von Vial-Exporten (``*.vil`` / ``*.vial``).

Das Original-Dict bleibt unverändert erhalten (``VialFile.raw``), damit Export
und Round-Trip alle Felder, ihre Reihenfolge und unbekannte Felder bewahren.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .keycodes import Action, parse


class VilError(ValueError):
    """Klare Fehlermeldung für ungültige oder unvollständige Vial-Dateien."""


REQUIRED = ("layout", "tap_dance", "macro")


@dataclass(frozen=True)
class TapDance:
    index: int
    on_tap: Action
    on_hold: Action
    on_double_tap: Action
    on_tap_hold: Action
    tapping_term: int
    raw: tuple[str, str, str, str, int]

    @property
    def is_empty(self) -> bool:
        return all(
            a.raw in ("KC_NO", "KC_TRNS")
            for a in (self.on_tap, self.on_hold, self.on_double_tap, self.on_tap_hold)
        )

    def slots(self) -> dict[str, Action]:
        return {
            "tap": self.on_tap,
            "hold": self.on_hold,
            "double_tap": self.on_double_tap,
            "tap_hold": self.on_tap_hold,
        }


@dataclass(frozen=True)
class MacroStep:
    kind: str  # text, tap, down, up, delay, beep
    args: tuple[Any, ...]


@dataclass(frozen=True)
class Combo:
    index: int
    keys: tuple[Action, ...]  # nur belegte Tasten
    output: Action

    @property
    def is_empty(self) -> bool:
        return not self.keys or self.output.raw == "KC_NO"


@dataclass(frozen=True)
class KeyOverride:
    index: int
    raw: dict[str, Any]
    trigger: Action
    replacement: Action

    @property
    def is_empty(self) -> bool:
        return self.trigger.raw == "KC_NO" and self.replacement.raw == "KC_NO"


@dataclass(frozen=True)
class VialFile:
    path: Path | None
    raw: dict[str, Any]
    layout: list[list[list[str | int]]]  # [layer][row][col]
    tap_dances: list[TapDance]
    macros: list[list[MacroStep]]
    combos: list[Combo]
    key_overrides: list[KeyOverride]
    alt_repeat_keys: list[dict[str, Any]]
    settings: dict[int, int]

    @property
    def num_layers(self) -> int:
        return len(self.layout)

    @property
    def rows(self) -> int:
        return len(self.layout[0]) if self.layout else 0

    @property
    def cols(self) -> int:
        return len(self.layout[0][0]) if self.layout and self.layout[0] else 0

    def keycode(self, layer: int, row: int, col: int) -> str | int:
        return self.layout[layer][row][col]

    def is_layer_empty(self, layer: int) -> bool:
        return all(k in ("KC_NO", "KC_TRNS", -1) for row in self.layout[layer] for k in row)


def _parse_macro(index: int, entry: Any) -> list[MacroStep]:
    if not isinstance(entry, list):
        raise VilError(
            f"macro[{index}]: Liste von Aktionen erwartet, gefunden {type(entry).__name__}"
        )
    steps: list[MacroStep] = []
    for j, act in enumerate(entry):
        if not isinstance(act, list) or not act or not isinstance(act[0], str):
            raise VilError(f'macro[{index}][{j}]: Aktion der Form ["typ", …] erwartet')
        steps.append(MacroStep(act[0], tuple(act[1:])))
    return steps


def parse_vil(data: dict[str, Any], path: Path | None = None) -> VialFile:
    if not isinstance(data, dict):
        raise VilError("Vial-Datei: JSON-Objekt erwartet")
    missing = [k for k in REQUIRED if k not in data]
    if missing:
        raise VilError(f"Vial-Datei: Pflichtfeld(er) fehlen: {', '.join(missing)}")

    layout = data["layout"]
    if not isinstance(layout, list) or not layout:
        raise VilError("layout: nicht-leere Liste von Layern erwartet")
    shape = None
    for li, layer in enumerate(layout):
        if not isinstance(layer, list) or not all(isinstance(r, list) for r in layer):
            raise VilError(f"layout[{li}]: Liste von Matrixzeilen erwartet")
        s = (len(layer), tuple(len(r) for r in layer))
        if shape is None:
            shape = s
        elif s != shape:
            raise VilError(f"layout[{li}]: Matrixform {s} weicht von Layer 0 {shape} ab")
        for ri, row in enumerate(layer):
            for ci, kc in enumerate(row):
                if not isinstance(kc, str | int):
                    raise VilError(f"layout[{li}][{ri}][{ci}]: Keycode muss String oder -1 sein")

    tds: list[TapDance] = []
    for i, td in enumerate(data["tap_dance"]):
        if not isinstance(td, list) or len(td) != 5:
            raise VilError(
                f"tap_dance[{i}]: [on_tap, on_hold, on_double_tap, on_tap_hold, term] erwartet"
            )
        acts = [parse(x) for x in td[:4]]
        tds.append(
            TapDance(
                index=i,
                on_tap=acts[0] or parse("KC_NO"),  # type: ignore[arg-type]
                on_hold=acts[1] or parse("KC_NO"),  # type: ignore[arg-type]
                on_double_tap=acts[2] or parse("KC_NO"),  # type: ignore[arg-type]
                on_tap_hold=acts[3] or parse("KC_NO"),  # type: ignore[arg-type]
                tapping_term=int(td[4]),
                raw=(td[0], td[1], td[2], td[3], int(td[4])),
            )
        )

    macros = [_parse_macro(i, m) for i, m in enumerate(data["macro"])]

    combos: list[Combo] = []
    for i, c in enumerate(data.get("combo", [])):
        if not isinstance(c, list) or len(c) != 5:
            raise VilError(f"combo[{i}]: [k1, k2, k3, k4, output] erwartet")
        keys = tuple(a for a in (parse(k) for k in c[:4]) if a is not None and a.raw != "KC_NO")
        combos.append(Combo(i, keys, parse(c[4]) or parse("KC_NO")))  # type: ignore[arg-type]

    kos: list[KeyOverride] = []
    for i, ko in enumerate(data.get("key_override", [])):
        if not isinstance(ko, dict):
            raise VilError(f"key_override[{i}]: Objekt erwartet")
        kos.append(
            KeyOverride(
                i,
                ko,
                parse(ko.get("trigger", "KC_NO")) or parse("KC_NO"),  # type: ignore[arg-type]
                parse(ko.get("replacement", "KC_NO")) or parse("KC_NO"),  # type: ignore[arg-type]
            )
        )

    settings_raw = data.get("settings", {}) or {}
    try:
        settings = {int(k): int(v) for k, v in settings_raw.items()}
    except (TypeError, ValueError) as e:
        raise VilError(f"settings: ID→Zahl erwartet ({e})") from e

    return VialFile(
        path=path,
        raw=data,
        layout=layout,
        tap_dances=tds,
        macros=macros,
        combos=combos,
        key_overrides=kos,
        alt_repeat_keys=list(data.get("alt_repeat_key", [])),
        settings=settings,
    )


def load_vil(path: Path) -> VialFile:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as e:
        raise VilError(f"{path}: nicht lesbar ({e})") from e
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        raise VilError(f"{path}: kein gültiges JSON ({e})") from e
    return parse_vil(data, path)


def dump_vil(raw: dict[str, Any]) -> str:
    """Serialisiert wie vial-gui (json.dumps mit Standardoptionen)."""
    return json.dumps(raw)


def find_input(input_dir: Path) -> Path:
    """Neueste ``*.vil``/``*.vial`` im Eingabeordner."""
    files = sorted(
        [*input_dir.glob("*.vil"), *input_dir.glob("*.vial")],
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    if not files:
        raise VilError(f"Keine *.vil- oder *.vial-Datei in {input_dir} gefunden")
    return files[0]
