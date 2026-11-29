"""Erzeugungsgraph: alle Wege zu Zeichen, Funktionen und Shortcuts.

Ein *Weg* besteht aus
- einem Layer-Zugang (Kette gehaltener oder eingerasteter Trigger, ausgehend vom Default-Layer),
- optional gehaltenen Modifiern (Home-Row-Mods des Default-Layers oder Modifier-Tasten
  auf dem aktiven Layer),
- einer Zieltaste in einem Tap-Dance-Zustand (tap/hold/double_tap/tap_hold),
- optional Folgeschritten (Tottaste + Space, Tottaste + Folgezeichen = Komposition).

Physisch unmögliche Kombinationen werden verworfen: Eine Taste kann nicht gleichzeitig
gehalten und getippt werden, und ein Finger kann nicht zwei Tasten gleichzeitig bedienen.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from .host import Output, describe
from .keycodes import Action, LayerTap, ModTap, NoKey, Transparent
from .model import KeyView, LayoutModel
from .profiles import PhysKey

# Zuschläge (in Effort-Einheiten; Home-Row-Zeigefinger-Tap = 1.0)
STATE_EXTRA = {"tap": 0.0, "hold": 0.6, "double_tap": 0.9, "tap_hold": 1.2, "combo": 0.0}
TRIGGER_BASE = 0.3
LONG_TERM_EXTRA = 0.5  # Tapping Term ≥ 400 ms
LOCK_EXTRA = 1.0  # einrastender Layer (DF/TG/TO) muss wieder verlassen werden
MOD_BASE = 0.3
TD_HOLD_EXTRA = 0.2  # Modifier per Tap-Dance-Hold (Wartezeit Tapping Term)
SAME_HAND = 0.4  # je gehaltener Taste auf derselben Hand wie die Zieltaste
CHORD_EXTRA = 0.5  # je gehaltener Taste ab der zweiten
DEAD_RESOLVE_EXTRA = 0.2
COMPOSE_EXTRA = 0.1
COMBO_BASE = 0.5
COMBO_FACTOR = 0.6  # Tasten einer Combo werden gemeinsam gedrückt
CUMBERSOME_COST = 5.0
CUMBERSOME_HELD = 3
MAX_WAYS = 6

MOD_COMBOS: tuple[tuple[str, ...], ...] = (
    (),
    ("shift",),
    ("altgr",),
    ("shift", "altgr"),
    ("ctrl",),
    ("ctrl", "shift"),
    ("alt",),
    ("gui",),
    ("shift", "gui"),
    ("ctrl", "alt"),
)
HOLD_OPS = ("MO", "LM", "TT")
LOCK_OPS = ("DF", "TG", "TO", "PDF")

Finger = tuple[str, str]  # (Hand, Finger)


def logical_mod(mod: str, level3: str | None) -> str:
    if mod == level3:
        return "altgr"
    return {
        "LSFT": "shift",
        "RSFT": "shift",
        "LCTL": "ctrl",
        "RCTL": "ctrl",
        "LALT": "alt",
        "RALT": "alt",
        "LGUI": "gui",
        "RGUI": "gui",
    }[mod]


@dataclass(frozen=True)
class Trigger:
    layer: int  # Layer, auf dem die Trigger-Taste liegt
    row: int
    col: int
    state: str  # Zustand der Taste: tap | hold | double_tap | tap_hold
    target: int
    op: str  # MO, LM, TT, OSL, DF, TG, TO
    held: bool  # bleibt während des Tippens gehalten
    term: int | None
    label: str
    cost: float
    extra: tuple[tuple[int, int], ...] = ()  # weitere Tasten (Combo)

    @property
    def pos(self) -> tuple[int, int]:
        return (self.row, self.col)

    @property
    def positions(self) -> tuple[tuple[int, int], ...]:
        return (self.pos, *self.extra)

    def to_json(self) -> dict[str, Any]:
        return {
            "extra": [list(x) for x in self.extra],
            "layer": self.layer,
            "row": self.row,
            "col": self.col,
            "state": self.state,
            "target": self.target,
            "op": self.op,
            "held": self.held,
            "term": self.term,
            "label": self.label,
        }


@dataclass(frozen=True)
class AccessPath:
    target: int
    triggers: tuple[Trigger, ...]
    layers: tuple[int, ...]  # aktiver Layer-Stapel, unten -> oben
    cost: float

    @property
    def held(self) -> tuple[Trigger, ...]:
        """Während des Tippens gehaltene Trigger (nach einem Einrasten ist alles losgelassen)."""
        last_lock = max((i for i, t in enumerate(self.triggers) if t.op in LOCK_OPS), default=-1)
        return tuple(t for t in self.triggers[last_lock + 1 :] if t.held)

    @property
    def held_positions(self) -> tuple[tuple[int, int], ...]:
        return tuple(x for t in self.held for x in t.positions)

    @property
    def lock(self) -> bool:
        return any(t.op in LOCK_OPS for t in self.triggers)

    @property
    def label(self) -> str:
        if not self.triggers:
            return f"L{self.target} (Default)"
        return " → ".join(t.label for t in self.triggers)

    def to_json(self) -> dict[str, Any]:
        return {
            "target": self.target,
            "layers": list(self.layers),
            "cost": round(self.cost, 2),
            "label": self.label,
            "triggers": [t.to_json() for t in self.triggers],
        }


@dataclass(frozen=True)
class ModSource:
    mod: str  # konkret, z. B. RSFT
    logical: str  # shift, ctrl, alt, gui, altgr
    layer: int
    row: int
    col: int
    state: str
    via_td: bool
    label: str
    cost: float

    @property
    def pos(self) -> tuple[int, int]:
        return (self.row, self.col)

    def to_json(self) -> dict[str, Any]:
        return {
            "mod": self.mod,
            "logical": self.logical,
            "layer": self.layer,
            "row": self.row,
            "col": self.col,
            "state": self.state,
            "label": self.label,
        }


@dataclass(frozen=True)
class KeyRef:
    layer: int
    row: int
    col: int
    state: str
    label: str
    hand: str = ""  # L | R

    def to_json(self) -> dict[str, Any]:
        return {
            "layer": self.layer,
            "row": self.row,
            "col": self.col,
            "state": self.state,
            "label": self.label,
        }


@dataclass
class Way:
    target: str
    output: Output
    access: AccessPath
    mods: tuple[ModSource, ...]
    final: KeyRef
    cost: float
    breakdown: dict[str, float]
    kind: str = "direct"  # direct | dead_space | compose
    steps_after: tuple[str, ...] = ()
    prefix: Way | None = None  # bei compose: der Tottasten-Weg davor
    flags: list[str] = field(default_factory=list)
    combo_keys: tuple[tuple[int, int], ...] = ()  # weitere Tasten einer Combo

    @property
    def held_count(self) -> int:
        return len(self.access.held_positions) + len(self.mods)

    @property
    def cumbersome(self) -> bool:
        return self.cost > CUMBERSOME_COST or self.held_count >= CUMBERSOME_HELD

    def signature(self) -> tuple[Any, ...]:
        return (
            self.kind,
            tuple((t.layer, t.pos, t.state) for t in self.access.triggers),
            tuple(sorted((m.mod, m.pos) for m in self.mods)),
            (self.final.layer, self.final.row, self.final.col, self.final.state),
            self.prefix.signature() if self.prefix else None,
            self.combo_keys,
        )

    def steps(self) -> list[str]:
        out: list[str] = []
        if self.prefix is not None:
            out += self.prefix.steps()
        for t in self.access.triggers:
            verb = "halte" if t.held else "tippe"
            out.append(f"{verb} {t.label} → L{t.target}")
        for m in self.mods:
            out.append(f"halte {m.label} ({m.logical})")
        state = {
            "tap": "tippe",
            "hold": "halte",
            "double_tap": "doppeltippe",
            "tap_hold": "tippe+halte",
            "combo": "drücke gleichzeitig",
        }[self.final.state]
        hand = {"L": ", links", "R": ", rechts"}.get(self.final.hand, "")
        out.append(f"{state} {self.final.label} (L{self.final.layer}{hand})")
        out += list(self.steps_after)
        return out

    def keys(self) -> list[dict[str, Any]]:
        """Beteiligte Tasten für die Hervorhebung in der UI."""
        ks: list[dict[str, Any]] = []
        if self.prefix is not None:
            ks += self.prefix.keys()
        ks += [
            {"layer": t.layer, "row": r, "col": c, "role": "trigger"}
            for t in self.access.triggers
            for r, c in t.positions
        ]
        ks += [{"layer": m.layer, "row": m.row, "col": m.col, "role": "mod"} for m in self.mods]
        ks.append(
            {
                "layer": self.final.layer,
                "row": self.final.row,
                "col": self.final.col,
                "role": "final",
            }
        )
        ks += [
            {"layer": self.final.layer, "row": r, "col": c, "role": "final"}
            for r, c in self.combo_keys
        ]
        return ks

    def to_json(self) -> dict[str, Any]:
        return {
            "target": self.target,
            "kind": self.kind,
            "cost": round(self.cost, 2),
            "breakdown": {k: round(v, 2) for k, v in self.breakdown.items() if v},
            "held": self.held_count,
            "cumbersome": self.cumbersome,
            "layer": self.final.layer,
            "access": self.access.label,
            "steps": self.steps(),
            "keys": self.keys(),
            "output": self.output.to_json(),
            "flags": self.flags,
        }


# --------------------------------------------------------------------------- Graph


@dataclass
class Graph:
    model: LayoutModel
    access: dict[int, list[AccessPath]]
    ways: dict[str, list[Way]]
    space_cost: float
    totals: dict[str, int] = field(default_factory=dict)  # Anzahl Wege vor dem Kürzen

    def total(self, target: str) -> int:
        return self.totals.get(target, len(self.ways.get(target, [])))

    def best(self, target: str) -> Way | None:
        ws = self.ways.get(target)
        return ws[0] if ws else None

    def char(self, c: str) -> Way | None:
        return self.best(char_target(c))


def char_target(c: str) -> str:
    return f"c:{c}"


def key_target(name: str) -> str:
    return f"k:{name}"


def mod_target(mod: str) -> str:
    return f"m:{mod}"


def shortcut_target(logical_mods: Iterable[str], key: str) -> str:
    return "s:" + "+".join(sorted(set(logical_mods))) + "+" + key


class _Builder:
    def __init__(self, model: LayoutModel):
        self.m = model
        self.kb = model.keyboard
        self.host = model.host
        self.level3 = model.host.level3_key
        self.phys = {k.pos: k for k in self.kb.keys}
        self.ways: dict[str, list[Way]] = {}
        self._combos: list[dict[str, Any]] | None = None

    # ---------------------------------------------------------------- Hilfen

    def finger(self, pos: tuple[int, int]) -> Finger:
        p = self.phys[pos]
        return (p.hand, p.finger)

    def key_label(self, pos: tuple[int, int]) -> str:
        """Name der Taste nach ihrer Basis-Belegung (z. B. 'Bksp', 'I')."""
        kv = self.m.key(0, *pos)
        tap = kv.slot("tap")
        lab = tap.output.label if tap and tap.output.label else f"[{pos[0]},{pos[1]}]"
        if tap and tap.output.kind == "char" and len(lab) == 1:
            lab = lab.upper()
        return lab

    def hold_cost(self, p: PhysKey) -> float:
        return float(self.kb.effort.get("hold", {}).get(p.finger, 1.5))

    def resolve(self, layers: tuple[int, ...], pos: tuple[int, int]) -> KeyView | None:
        for layer in reversed(layers):
            kv = self.m.key(layer, *pos)
            if kv.kind == "transparent":
                continue
            if kv.kind == "none":
                return None
            return kv
        return None

    # ---------------------------------------------------------------- Layer-Zugang

    def access_paths(self, max_depth: int = 2) -> dict[int, list[AccessPath]]:
        root = AccessPath(0, (), (0,), 0.0)
        paths: dict[int, list[AccessPath]] = {0: [root]}
        frontier = [root]
        seen: set[tuple[int, tuple[Any, ...]]] = {(0, ())}
        for _ in range(max_depth):
            nxt: list[AccessPath] = []
            for p in frontier:
                held_pos = set(p.held_positions)
                held_fingers = {self.finger(x) for x in p.held_positions}
                if not p.triggers:
                    for cb in self.combos():
                        o = cb["output"]
                        if o.kind != "layer" or o.layer is None or o.layer == 0:
                            continue
                        op = o.layer_op or "MO"
                        held = op in HOLD_OPS
                        first, *rest = cb["positions"]
                        trig = Trigger(
                            0,
                            first[0],
                            first[1],
                            "combo",
                            o.layer,
                            op,
                            held,
                            None,
                            cb["label"],
                            cb["cost"] + (LOCK_EXTRA if op in LOCK_OPS else 0.0),
                            tuple(rest),
                        )
                        layers_c: tuple[int, ...] = (
                            (o.layer,) if op in ("DF", "TO", "PDF") else (0, o.layer)
                        )
                        new_c = AccessPath(o.layer, (trig,), layers_c, trig.cost)
                        key_c = (o.layer, ((0, first, "combo"),))
                        if key_c not in seen:
                            seen.add(key_c)
                            paths.setdefault(o.layer, []).append(new_c)
                            nxt.append(new_c)
                for pk in self.kb.keys:
                    if pk.pos in held_pos:
                        continue
                    kv = self.resolve(p.layers, pk.pos)
                    if kv is None:
                        continue
                    for s in kv.slots:
                        o = s.output
                        if o.kind != "layer" or o.layer is None:
                            continue
                        op = o.layer_op or "MO"
                        # Einrasten (DF/TO) in einen schon aktiven Layer ist ein neuer Zustand,
                        # alles andere in einen aktiven Layer bringt nichts.
                        if o.layer in p.layers and not (
                            op in ("DF", "TO", "PDF") and p.layers != (o.layer,)
                        ):
                            continue
                        held = op in HOLD_OPS or s.state in ("hold", "tap_hold")
                        if op in LOCK_OPS or op == "OSL":
                            held = False
                        if held and self.finger(pk.pos) in held_fingers:
                            continue
                        term = kv.tapping_term
                        cost = TRIGGER_BASE + (
                            self.hold_cost(pk) if held else self.kb.tap_effort(pk)
                        )
                        cost += STATE_EXTRA[s.state] if s.state != "hold" else 0.0
                        if term and term >= 400 and held:
                            cost += LONG_TERM_EXTRA
                        if op in LOCK_OPS:
                            cost += LOCK_EXTRA
                        state_lab = {
                            "tap": "",
                            "hold": "",
                            "double_tap": " Doppeltipp",
                            "tap_hold": " Tap-Hold",
                        }[s.state]
                        name = (
                            self.key_label(pk.pos) + state_lab + (f" ({op})" if op != "MO" else "")
                            if kv.layer == 0
                            else f"{o.label} auf L{kv.layer}"
                        )
                        trig = Trigger(
                            kv.layer, pk.row, pk.col, s.state, o.layer, op, held, term, name, cost
                        )
                        if op in ("DF", "TO", "PDF"):
                            layers: tuple[int, ...] = (o.layer,)
                        else:
                            layers = (*p.layers, o.layer)
                        new = AccessPath(o.layer, (*p.triggers, trig), layers, p.cost + cost)
                        key = (o.layer, tuple((t.layer, t.pos, t.state) for t in new.triggers))
                        if key in seen:
                            continue
                        seen.add(key)
                        paths.setdefault(o.layer, []).append(new)
                        nxt.append(new)
            frontier = nxt
        for ps in paths.values():
            ps.sort(key=lambda a: a.cost)
        return paths

    # ---------------------------------------------------------------- Combos

    def combos(self) -> list[dict[str, Any]]:
        """Belegte Combos mit physischen Positionen auf L0 (Keycodes wie dort belegt)."""
        if self._combos is not None:
            return self._combos
        out: list[dict[str, Any]] = []
        for c in self.m.vil.combos:
            if c.is_empty:
                continue
            positions: list[tuple[int, int]] = []
            for a in c.keys:
                kv = next((k for k in self.m.layers[0] if k.raw == a.raw), None)
                if kv is None:
                    positions = []
                    break
                positions.append((kv.row, kv.col))
            if len(positions) < 2 or len(set(positions)) != len(positions):
                continue
            fingers = [self.finger(x) for x in positions]
            ok = True
            for i in range(len(positions)):
                for j in range(i + 1, len(positions)):
                    if fingers[i] == fingers[j]:
                        a_, b_ = self.phys[positions[i]], self.phys[positions[j]]
                        if abs(a_.x - b_.x) > 1.1 or abs(a_.y - b_.y) > 1.1:
                            ok = False  # gleicher Finger, nicht benachbart
            if not ok:
                continue
            cost = COMBO_BASE + COMBO_FACTOR * sum(
                self.kb.tap_effort(self.phys[x]) for x in positions
            )
            names = "+".join(self.key_label(x) for x in positions)
            out.append(
                {
                    "index": c.index,
                    "positions": positions,
                    "cost": cost,
                    "label": f"Combo {names}",
                    "action": c.output,
                    "output": describe(c.output, self.host, macros=self.m.vil.macros),
                }
            )
        self._combos = out
        return out

    def build_combo_ways(self, root: AccessPath) -> None:
        for cb in self.combos():
            o = cb["output"]
            if o.kind in ("layer", "none", "transparent", "unknown"):
                continue
            first, *rest = cb["positions"]
            pk = self.phys[first]
            final = KeyRef(0, first[0], first[1], "combo", cb["label"], pk.hand)
            breakdown = {"combo": cb["cost"]}
            for t in self.output_targets(o, ()):
                self.add(
                    Way(
                        t,
                        o,
                        root,
                        (),
                        final,
                        cb["cost"],
                        breakdown,
                        kind="combo",
                        combo_keys=tuple(rest),
                        flags=["combo"],
                    )
                )

    # ---------------------------------------------------------------- Modifier-Quellen

    def mod_sources(self, p: AccessPath) -> dict[str, list[ModSource]]:
        held_pos = set(p.held_positions)
        held_fingers = {self.finger(x) for x in p.held_positions}
        layers_to_scan = [p.layers[0]]
        if p.layers[-1] != p.layers[0]:
            layers_to_scan.append(p.layers[-1])
        out: dict[str, list[ModSource]] = {}
        for layer in layers_to_scan:
            for pk in self.kb.keys:
                if pk.pos in held_pos or self.finger(pk.pos) in held_fingers:
                    continue
                stack = p.layers[: p.layers.index(layer) + 1]
                kv = self.resolve(stack, pk.pos)
                if kv is None:
                    continue
                for s in kv.slots:
                    if s.output.kind != "modifier" or s.output.label.startswith("OS "):
                        continue
                    if s.state not in ("tap", "hold"):
                        continue
                    for mod in s.output.mods:
                        lg = logical_mod(mod, self.level3)
                        via_td = kv.kind == "tapdance" or s.state == "hold"
                        cost = MOD_BASE + self.hold_cost(pk) + (TD_HOLD_EXTRA if via_td else 0)
                        lab = (
                            self.key_label(pk.pos)
                            if layer == p.layers[0] and s.state == "hold"
                            else f"{s.output.label} auf L{layer}"
                        )
                        out.setdefault(lg, []).append(
                            ModSource(mod, lg, layer, pk.row, pk.col, s.state, via_td, lab, cost)
                        )
        for lst in out.values():
            lst.sort(key=lambda x: x.cost)
        return out

    # ---------------------------------------------------------------- Wege

    def add(self, w: Way) -> None:
        lst = self.ways.setdefault(w.target, [])
        sig = w.signature()
        for i, other in enumerate(lst):
            if other.signature() == sig:
                if w.cost < other.cost:
                    lst[i] = w
                return
        lst.append(w)

    def output_targets(self, o: Output, combo: tuple[str, ...]) -> list[str]:
        ts: list[str] = []
        if o.kind == "char":
            ts.append(char_target(o.text))
            if o.key in ("KC_ENTER", "KC_TAB"):
                ts.append(key_target(o.key))
        elif o.kind == "macro" and o.text:
            ts.append(char_target(o.text) if len(o.text) == 1 else f"t:{o.text}")
        elif o.kind == "shortcut" and o.key:
            ts.append(shortcut_target((logical_mod(m, self.level3) for m in o.mods), o.key))
        elif o.kind == "modifier" and not combo:
            ts += [mod_target(m) for m in o.mods]
        elif o.key and o.kind in ("function", "media", "mouse", "lock", "firmware", "repeat"):
            if not combo:
                ts.append(key_target(o.key))
        return ts

    def build_direct(self, access: dict[int, list[AccessPath]], space_cost: float) -> list[Way]:
        dead_ways: list[Way] = []
        for paths in access.values():
            for p in paths:
                held_pos = set(p.held_positions)
                held_fingers = {self.finger(x) for x in p.held_positions}
                sources = self.mod_sources(p)
                for pk in self.kb.keys:
                    if pk.pos in held_pos or self.finger(pk.pos) in held_fingers:
                        continue
                    kv = self.resolve(p.layers, pk.pos)
                    if kv is None:
                        continue
                    for s in kv.slots:
                        self._ways_for_slot(
                            p, pk, kv, s.state, s.action, s.output, sources, space_cost, dead_ways
                        )
        return dead_ways

    def _ways_for_slot(
        self,
        p: AccessPath,
        pk: PhysKey,
        kv: KeyView,
        state: str,
        action: Action,
        base_out: Output,
        sources: dict[str, list[ModSource]],
        space_cost: float,
        dead_ways: list[Way],
    ) -> None:
        if base_out.kind in ("none", "transparent", "unknown", "tapdance"):
            return
        is_hold_part = state == "hold" and isinstance(action, LayerTap | ModTap)
        mod_capable = not is_hold_part and base_out.kind in (
            "char",
            "dead",
            "shortcut",
            "function",
            "media",
            "mouse",
        )
        held_pos = set(p.held_positions) | {pk.pos}
        held_fingers = {self.finger(x) for x in p.held_positions} | {self.finger(pk.pos)}
        final = KeyRef(
            kv.layer,
            pk.row,
            pk.col,
            state,
            self.key_label(pk.pos) if kv.layer == 0 else (base_out.label or self.key_label(pk.pos)),
            pk.hand,
        )
        base_final = self.kb.tap_effort(pk) + STATE_EXTRA[state]
        for combo in MOD_COMBOS if mod_capable else ((),):
            if "altgr" in combo and self.level3 is None:
                continue
            chosen: list[ModSource] = []
            used_pos, used_f = set(held_pos), set(held_fingers)
            ok = True
            for lg in combo:
                cands = [
                    s
                    for s in sources.get(lg, [])
                    if s.pos not in used_pos and self.finger(s.pos) not in used_f
                ]
                # Gegenhand bevorzugen: Kosten inkl. Gleiche-Hand-Zuschlag vergleichen
                src = min(
                    cands,
                    key=lambda s: s.cost + (SAME_HAND if self.phys[s.pos].hand == pk.hand else 0.0),
                    default=None,
                )
                if src is None:
                    ok = False
                    break
                chosen.append(src)
                used_pos.add(src.pos)
                used_f.add(self.finger(src.pos))
            if not ok:
                continue
            if combo:
                held_mods = frozenset(c.mod for c in chosen)
                out = describe(
                    action if not isinstance(action, LayerTap | ModTap) else action.tap,
                    self.host,
                    held_mods,
                    self.m.vil.macros,
                )
            else:
                out = base_out
            # Wirkungslose Modifier aussortieren (z. B. AltGr+B = b unter us-intl):
            # Ergibt eine Teilmenge der Modifier dieselbe Ausgabe, ist der Weg redundant.
            if combo and any(
                self._canon_out(action, sub) == (out.kind, out.text, out.label)
                for sub in _subcombos(combo)
            ):
                continue
            held_keys = [*p.held_positions, *(c.pos for c in chosen)]
            same_hand = sum(1 for hp in held_keys if self.phys[hp].hand == pk.hand) * SAME_HAND
            chord = CHORD_EXTRA * max(0, len(held_keys) - 1)
            mod_cost = sum(c.cost for c in chosen)
            breakdown = {
                "position": base_final - STATE_EXTRA[state],
                "zustand": STATE_EXTRA[state],
                "layer": p.cost,
                "modifier": mod_cost,
                "gleiche_hand": same_hand,
                "akkord": chord,
            }
            cost = sum(breakdown.values())
            if out.kind == "dead":
                w = Way(f"dead:{out.dead}", out, p, tuple(chosen), final, cost, breakdown)
                dead_ways.append(w)
                lit = out.text
                b2 = dict(breakdown, tottaste=space_cost + DEAD_RESOLVE_EXTRA)
                self.add(
                    Way(
                        char_target(lit),
                        out,
                        p,
                        tuple(chosen),
                        final,
                        sum(b2.values()),
                        b2,
                        kind="dead_space",
                        steps_after=("dann Space (Tottaste auflösen)",),
                        flags=["tottaste"],
                    )
                )
                continue
            for t in self.output_targets(out, combo):
                flags = ["unsicher"] if out.uncertain else []
                self.add(Way(t, out, p, tuple(chosen), final, cost, dict(breakdown), flags=flags))

    def _canon_out(self, action: Action, combo: tuple[str, ...]) -> tuple[str, str, str]:
        """Ausgabe mit kanonischen Modifiern für eine logische Kombination."""
        canon = {
            "shift": "LSFT",
            "ctrl": "LCTL",
            "alt": "LALT",
            "gui": "LGUI",
            "altgr": self.level3 or "RALT",
        }
        inner = action.tap if isinstance(action, LayerTap | ModTap) else action
        o = describe(inner, self.host, frozenset(canon[c] for c in combo), self.m.vil.macros)
        return (o.kind, o.text, o.label)

    def build_compose(self, dead_ways: list[Way], wanted: set[str]) -> None:
        best_dead: dict[str, Way] = {}
        for w in dead_ways:
            d = w.output.dead or ""
            if d not in best_dead or w.cost < best_dead[d].cost:
                best_dead[d] = w
        for d, dw in best_dead.items():
            dk = self.host.dead_keys.get(d)
            if dk is None:
                continue
            for follower, result in dk.compose.items():
                if char_target(result) not in wanted:
                    continue
                if follower.startswith("dead:"):
                    fw = best_dead.get(follower[5:])
                else:
                    cand = [
                        w for w in self.ways.get(char_target(follower), []) if w.kind == "direct"
                    ]
                    fw = min(cand, key=lambda w: w.cost) if cand else None
                if fw is None:
                    continue
                b = {
                    "tottaste": dw.cost,
                    **{k: v for k, v in fw.breakdown.items()},
                    "komposition": COMPOSE_EXTRA,
                }
                self.add(
                    Way(
                        char_target(result),
                        Output("char", result, text=result),
                        fw.access,
                        fw.mods,
                        fw.final,
                        dw.cost + fw.cost + COMPOSE_EXTRA,
                        b,
                        kind="compose",
                        prefix=dw,
                        flags=["tottaste", "komposition"],
                    )
                )


def build_graph(model: LayoutModel, wanted_chars: Iterable[str] = ()) -> Graph:
    b = _Builder(model)
    access = b.access_paths()
    space_key = next(
        (
            k
            for k in model.layers[0]
            if (s := k.slot("tap")) is not None and s.output.kind == "char" and s.output.text == " "
        ),
        None,
    )
    space_cost = model.keyboard.tap_effort(space_key.phys) if space_key else 1.5
    dead_ways = b.build_direct(access, space_cost)
    b.build_combo_ways(access[0][0])
    wanted = {char_target(c) for c in wanted_chars}
    b.build_compose(dead_ways, wanted)
    totals = {}
    for t, lst in b.ways.items():
        lst.sort(key=lambda w: (w.cost, w.held_count))
        totals[t] = len(lst)
        del lst[MAX_WAYS:]
    return Graph(model, access, b.ways, space_cost, totals)


def _subcombos(combo: tuple[str, ...]) -> list[tuple[str, ...]]:
    """Alle echten Teilmengen, die genau einen Modifier weglassen."""
    return [tuple(c for c in combo if c != m) for m in combo]


def is_plain(action: Action) -> bool:
    return isinstance(action, NoKey | Transparent)
