#!/usr/bin/env python3
"""Erzeugt profiles/host/*.yaml aus den xkb-Daten des Entwicklungsrechners.

Nur auf dem Host nötig (braucht setxkbmap, xkbcomp, keysymdef.h und die
Compose-Datei). Der Container liest ausschließlich die erzeugten YAML-Dateien.

    python3 scripts/gen_host_profiles.py
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "profiles" / "host"
KEYSYMDEF = Path("/usr/include/X11/keysymdef.h")
COMPOSE = Path("/usr/share/X11/locale/en_US.UTF-8/Compose")

PROFILES = [
    # id, layout, variant, name, default
    ("us-intl", "us", "intl", "English (US, intl., with dead keys)", True),
    ("us", "us", "basic", "English (US)", False),
    ("de", "de", "basic", "German (QWERTZ)", False),
    ("us-altgr-intl", "us", "altgr-intl", "English (intl., with AltGr dead keys)", False),
    ("eurkey", "eu", "basic", "EurKEY (US-based layout with European letters)", False),
]

# Tasten, die druckbare Zeichen erzeugen (xkb-Namen). Andere Tasten
# (Pfeile, F-Tasten …) sind layoutunabhängig und werden im Engine-Code behandelt.
PRINTABLE = (
    ["TLDE", "BKSL", "LSGT", "SPCE"]
    + [f"AE{i:02d}" for i in range(1, 13)]
    + [f"AD{i:02d}" for i in range(1, 13)]
    + [f"AC{i:02d}" for i in range(1, 12)]
    + [f"AB{i:02d}" for i in range(1, 11)]
    + ["KPDV", "KPMU", "KPSU", "KPAD", "KPDL", "KPEQ"]
    + [f"KP{i}" for i in range(10)]
)


def load_keysyms() -> dict[str, str]:
    table: dict[str, str] = {}
    pat = re.compile(r"^#define XK_(\w+)\s+0x([0-9a-fA-F]+)\s*(?:/\*(.*)\*/)?")
    for line in KEYSYMDEF.read_text(encoding="latin-1").splitlines():
        m = pat.match(line)
        if not m:
            continue
        name, value, comment = m.group(1), int(m.group(2), 16), m.group(3) or ""
        u = re.search(r"U\+([0-9A-Fa-f]{4,6})", comment)
        if u:
            table[name] = chr(int(u.group(1), 16))
        elif 0x20 <= value <= 0x7E or 0xA0 <= value <= 0xFF:
            table[name] = chr(value)
    return table


def keysym_value(sym: str, keysyms: dict[str, str]) -> object:
    if sym.startswith("dead_"):
        return {"dead": sym[5:]}
    if re.fullmatch(r"U[0-9A-Fa-f]{4,6}", sym):
        return chr(int(sym[1:], 16))
    if sym in keysyms:
        return keysyms[sym]
    return None  # NoSymbol, VoidSymbol, Funktions-Keysyms


def compile_keymap(layout: str, variant: str) -> str:
    printed = subprocess.run(
        ["setxkbmap", "-layout", layout, "-variant", variant, "-print"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    return subprocess.run(
        ["xkbcomp", "-w0", "-I/usr/share/X11/xkb", "-xkb", "-", "-"],
        input=printed,
        check=True,
        capture_output=True,
        text=True,
    ).stdout


def parse_symbols(xkb: str) -> dict[str, list[str]]:
    keys: dict[str, list[str]] = {}
    for m in re.finditer(r"key <(\w+)>\s*\{(.*?)\};", xkb, re.S):
        body = m.group(2)
        sm = re.search(r"symbols\[Group1\]\s*=\s*\[([^\]]*)\]", body) or re.match(
            r"\s*\[([^\]]*)\]", body
        )
        if sm:
            keys[m.group(1)] = [s.strip() for s in sm.group(1).split(",")]
    return keys


def load_compose(keysyms: dict[str, str]) -> dict[str, dict[str, str]]:
    """Zwei-Tasten-Sequenzen <dead_x> <sym> : "c" -> {x: {char(sym): c}}."""
    out: dict[str, dict[str, str]] = {}
    pat = re.compile(r'^<dead_(\w+)>\s+<(\w+)>\s*:\s*"((?:[^"\\]|\\.)*)"')
    for line in COMPOSE.read_text(encoding="utf-8").splitlines():
        m = pat.match(line)
        if not m:
            continue
        dead, sym, result = m.group(1), m.group(2), m.group(3)
        result = (
            result.encode().decode("unicode_escape").encode("latin-1").decode("utf-8")
            if "\\" in result
            else result
        )
        follower = keysym_value(sym, keysyms)
        if isinstance(follower, str):
            out.setdefault(dead, {})[follower] = result
        elif isinstance(follower, dict):  # zweite Tottaste, z. B. ' ' -> ´
            out.setdefault(dead, {})[f"dead:{follower['dead']}"] = result
    return out


class FlowList(list):  # type: ignore[type-arg]
    pass


yaml.SafeDumper.add_representer(
    FlowList, lambda d, v: d.represent_sequence("tag:yaml.org,2002:seq", v, flow_style=True)
)


def main() -> int:
    keysyms = load_keysyms()
    compose = load_compose(keysyms)
    OUT.mkdir(parents=True, exist_ok=True)
    for pid, layout, variant, name, default in PROFILES:
        syms = parse_symbols(compile_keymap(layout, variant))
        keys: dict[str, list[object]] = {}
        dead_used: set[str] = set()
        for k in PRINTABLE:
            if k not in syms:
                continue
            levels = [keysym_value(s, keysyms) for s in syms[k]][:4]
            levels += [None] * (4 - len(levels))
            # Fehlende Ebenen erben wie in xkb: Shift/AltGr -> Basis, Shift+AltGr -> Shift.
            levels[1] = levels[1] if levels[1] is not None else levels[0]
            levels[2] = levels[2] if levels[2] is not None else levels[0]
            levels[3] = levels[3] if levels[3] is not None else levels[1]
            for lv in levels:
                if isinstance(lv, dict):
                    dead_used.add(lv["dead"])
            keys[k] = levels
        dead_keys = {}
        for d in sorted(dead_used):
            table = compose.get(d, {})
            dead_keys[d] = {
                "space": table.get(" "),
                "compose": {k: v for k, v in sorted(table.items()) if k != " "},
            }
        level3 = "RALT" if "ISO_Level3_Shift" in " ".join(syms.get("RALT", [])) else None
        doc = {
            "id": pid,
            "name": name,
            "xkb": f"{layout}({variant})",
            "default": default,
            "level3_key": level3,
            "source": "Generiert mit scripts/gen_host_profiles.py aus xkeyboard-config "
            "(setxkbmap -print | xkbcomp) und der en_US.UTF-8-Compose-Tabelle.",
            "levels": ["base", "shift", "altgr", "shift_altgr"],
            "keys": keys,
            "dead_keys": dead_keys,
        }
        path = OUT / f"{pid}.yaml"
        for k in keys:
            keys[k] = FlowList(keys[k])
        path.write_text(
            "# Automatisch erzeugt – nicht von Hand bearbeiten.\n"
            + yaml.safe_dump(doc, allow_unicode=True, sort_keys=False, width=120),
            encoding="utf-8",
        )
        print(f"{path.relative_to(ROOT)}: {len(keys)} Tasten, Tottasten {sorted(dead_used)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
