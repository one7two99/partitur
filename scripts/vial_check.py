#!/usr/bin/env python3
"""Prüft eine .vil mit dem Keycode-Parser von vial-gui (so wie Vial sie beim Laden liest).

Lädt die Keycode-Module von vial-gui (GPL-2.0) in einer festen Version nach
``data/cache/vial-gui/`` – sie werden nicht ins Repo übernommen. Läuft auf dem Host:

    uv run --no-project --with simpleeval python scripts/vial_check.py data/export/X.vil

Exit-Code 0 = alle Keycodes werden von Vial verstanden.
"""

from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path
from typing import Any, ClassVar

VIAL_GUI_COMMIT = "aef8222a2d0429a183b2ed692d5f9efcfd383f08"
FILES = [
    "keycodes/__init__.py",
    "keycodes/keycodes.py",
    "keycodes/keycodes_v5.py",
    "keycodes/keycodes_v6.py",
    "any_keycode.py",
]
ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "data" / "cache" / "vial-gui" / VIAL_GUI_COMMIT


def fetch() -> Path:
    for f in FILES:
        dst = CACHE / f
        if dst.exists():
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        url = (
            f"https://raw.githubusercontent.com/vial-kb/vial-gui/{VIAL_GUI_COMMIT}/"
            f"src/main/python/{f}"
        )
        try:
            with urllib.request.urlopen(url, timeout=30) as r:
                dst.write_bytes(r.read())
        except Exception:
            if f.endswith("__init__.py"):
                dst.write_text("")
            else:
                raise
    return CACHE


def keycodes_of(vil: dict[str, Any]) -> list[tuple[str, Any]]:
    out: list[tuple[str, Any]] = []
    for li, layer in enumerate(vil["layout"]):
        for ri, row in enumerate(layer):
            for ci, kc in enumerate(row):
                if kc != -1:
                    out.append((f"layout L{li}[{ri},{ci}]", kc))
    for i, td in enumerate(vil.get("tap_dance", [])):
        out += [(f"tap_dance[{i}][{j}]", kc) for j, kc in enumerate(td[:4])]
    for i, c in enumerate(vil.get("combo", [])):
        out += [(f"combo[{i}][{j}]", kc) for j, kc in enumerate(c)]
    for i, ko in enumerate(vil.get("key_override", [])):
        out += [(f"key_override[{i}].{k}", ko[k]) for k in ("trigger", "replacement") if k in ko]
    for i, m in enumerate(vil.get("macro", [])):
        for j, act in enumerate(m):
            if act and act[0] in ("tap", "down", "up"):
                out += [(f"macro[{i}][{j}]", kc) for kc in act[1:]]
    return out


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    sys.path.insert(0, str(fetch()))
    from keycodes.keycodes import (  # type: ignore[import-not-found]
        Keycode,
        recreate_keyboard_keycodes,
    )

    vil = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))

    class KeyboardStub:
        """Was vial-gui beim Verbinden vom Keyboard erfährt – hier aus der .vil abgeleitet."""

        vial_protocol = vil.get("vial_protocol", 6)
        layers = len(vil["layout"])
        macro_count = len(vil.get("macro", []))
        tap_dance_count = len(vil.get("tap_dance", []))
        custom_keycodes = None
        midi = None
        # Cadence-Firmware (rules.mk): REPEAT_KEY ja, CAPS_WORD/LAYER_LOCK nein
        supported_features: ClassVar[set[str]] = {"repeat_key"}

    # Wie in vial-gui nach dem Verbinden: Layer-, Macro- und Tap-Dance-Keycodes erzeugen
    recreate_keyboard_keycodes(KeyboardStub())
    bad = []
    normalized = {}
    items = keycodes_of(vil)
    for where, kc in items:
        try:
            code = Keycode.deserialize(kc, reraise=True)
        except Exception as e:
            bad.append((where, kc, f"{type(e).__name__}: {e}"))
            continue
        if code == 0 and kc not in ("KC_NO", "XXXXXXX"):
            bad.append((where, kc, "wird zu 0 (KC_NO)"))
            continue
        back = Keycode.serialize(code)
        if back != kc:
            normalized[kc] = back
    print(
        f"{sys.argv[1]}: {len(items)} Keycodes geprüft (vial-gui {VIAL_GUI_COMMIT[:7]}, "
        f"Protokoll {Keycode.protocol}, {KeyboardStub.layers} Layer, "
        f"{KeyboardStub.macro_count} Macros, {KeyboardStub.tap_dance_count} Tap-Dances)"
    )
    for kc, back in sorted(normalized.items()):
        print(f"  Hinweis: {kc} speichert Vial als {back}")
    for where, kc, why in bad:
        print(f"  FEHLER {where}: {kc!r} – {why}")
    print("OK – Vial versteht alle Keycodes" if not bad else f"{len(bad)} Fehler")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
