"""Deterministic checks. Every check returns structured findings.

The hypotheses from appendix B of the work order are test cases: each one must appear
here as a finding or be refuted with reasons (``evidence``).
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from statistics import mean
from typing import Any

from .constraints import Constraint, by_id
from .frequency import FreqTable
from .keycodes import Basic, Modded, parse
from .model import KeyView, LayoutModel
from .reach import AccessPath, Graph, char_target
from .vil import VialFile

SEVERITIES = ("error", "warn", "info")


@dataclass
class Finding:
    id: str
    severity: str  # error | warn | info
    category: str
    message: str
    layer: int | None = None
    positions: list[dict[str, int]] = field(default_factory=list)  # {layer,row,col}
    evidence: dict[str, Any] = field(default_factory=dict)
    hypothesis: str | None = None  # appendix B number, e.g. "B1"
    constraint: str | None = None

    def to_json(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            "id": self.id,
            "severity": self.severity,
            "category": self.category,
            "message": self.message,
            "layer": self.layer,
            "positions": self.positions,
            "evidence": self.evidence,
        }
        if self.hypothesis:
            d["hypothesis"] = self.hypothesis
        if self.constraint:
            d["constraint"] = self.constraint
        return d


def pos(layer: int, row: int, col: int) -> dict[str, int]:
    return {"layer": layer, "row": row, "col": col}


@dataclass
class Context:
    model: LayoutModel
    graph: Graph
    constraints: list[Constraint]
    freqs: dict[str, FreqTable]  # de, en, shell, mix
    keybr: dict[str, dict[str, Any]] | None  # character -> statistics (last N sessions)

    @property
    def vil(self) -> VialFile:
        return self.model.vil

    def label(self, layer: int, row: int, col: int) -> str:
        kv = self.model.key(layer, row, col)
        tap = kv.slot("tap")
        return tap.output.label if tap and tap.output.label else kv.raw


def _finger(kv: KeyView) -> tuple[str, str]:
    return (kv.phys.hand, kv.phys.finger)


def _single_hold_paths(g: Graph, layer: int) -> list[AccessPath]:
    return [p for p in g.access.get(layer, []) if len(p.triggers) == 1 and p.triggers[0].held]


# --------------------------------------------------------------------------- Checks


def check_unreachable_layers(ctx: Context) -> list[Finding]:
    out = []
    dormant = by_id(ctx.constraints, "l10-dormant")
    for i in range(ctx.vil.num_layers):
        if ctx.model.is_empty(i) or i in ctx.graph.access:
            continue
        refs = []
        for li, layer in enumerate(ctx.model.layers):
            for kv in layer:
                for s in kv.slots:
                    if s.output.kind == "layer" and s.output.layer == i:
                        refs.append(f"L{li}[{kv.row},{kv.col}]")
        combo_refs = [
            c.index for c in ctx.vil.combos if not c.is_empty and c.output.raw.endswith(f"({i})")
        ]
        is_dormant = dormant is not None and i in dormant.layers
        out.append(
            Finding(
                id=f"unreachable-L{i}",
                severity="info" if is_dormant else "error",
                category="reachability",
                layer=i,
                message=f"L{i} has content but no access (no MO/LT/TG/TO/OSL/TT/DF, "
                f"no tap dance, no combo)"
                + (" – deliberately dormant according to constraint" if is_dormant else ""),
                evidence={"references": refs, "combos": combo_refs},
                hypothesis="B1" if i == 10 else None,
                constraint=dormant.id if is_dormant and dormant else None,
            )
        )
    return out


def check_dead_keys_base(ctx: Context) -> list[Finding]:
    out = []
    for kv in ctx.model.layers[0]:
        for s in kv.slots:
            o = s.output
            if o.kind != "dead" or s.state != "tap":
                continue
            dk = ctx.model.host.dead_keys.get(o.dead or "")
            lit = o.text
            per_lang: dict[str, Any] = {}
            for pid in ("en", "de", "shell"):
                ft = ctx.freqs.get(pid)
                if ft is None:
                    continue
                p_lit = ft.chars.get(lit, 0.0)
                follow = {b[1]: v for b, v in ft.bigrams.items() if b[0] == lit}
                total_follow = sum(follow.values()) or 1.0
                composes = {c: v for c, v in follow.items() if dk and c in dk.compose}
                examples = sorted(composes.items(), key=lambda kv2: -kv2[1])[:5]
                per_lang[pid] = {
                    "per_1000_chars": round(1000 * p_lit, 2),
                    "share_composing": round(sum(composes.values()) / total_follow, 3),
                    "examples": {f"{lit}{c}": dk.compose[c] for c, _ in examples} if dk else {},
                }
            literal_ways = [
                w for w in ctx.graph.ways.get(char_target(lit), []) if "dead_key" not in w.flags
            ]
            best_dead = next(
                (
                    w
                    for w in ctx.graph.ways.get(char_target(lit), [])
                    if w.kind == "dead_space" and w.final.layer == 0
                ),
                None,
            )
            out.append(
                Finding(
                    id=f"dead-base-{kv.row}-{kv.col}",
                    severity="warn",
                    category="host",
                    layer=0,
                    positions=[pos(0, kv.row, kv.col)],
                    message=f"{lit!r} on L0 ({kv.raw}) is a dead key under "
                    f"{ctx.model.host.xkb} "
                    f"({o.dead}): the literal needs a following character (Space) or another "
                    f"way. Before letters like s/e/a it produces an accent "
                    f"(e.g. it's → it{dk.compose.get('s', 's') if dk else 's'}).",
                    evidence={
                        "languages": per_lang,
                        "cost_dead_key_plus_space": round(best_dead.cost, 2) if best_dead else None,
                        "best_literal_way": literal_ways[0].to_json() if literal_ways else None,
                    },
                    hypothesis="B2" if lit == "'" else None,
                )
            )
    return out


def _keybr_rank(ctx: Context, char: str) -> dict[str, Any] | None:
    if not ctx.keybr or char not in ctx.keybr:
        return None
    ranked = sorted(ctx.keybr.values(), key=lambda r: -(r["ms"] or 0))
    idx = next(i for i, r in enumerate(ranked) if r["char"] == char)
    r = ctx.keybr[char]
    return {
        "ms": round(r["ms"] or 0),
        "rank_slowest": idx + 1,
        "of": len(ranked),
        "error_rate": round(r["error_rate"], 3),
        "hits": r["hits"],
    }


def check_td_latency(ctx: Context) -> list[Finding]:
    """Tap dances with double-tap/tap-hold: the tap is resolved with a delay."""
    out = []
    for kv in ctx.model.layers[0]:
        if kv.kind != "tapdance":
            continue
        tap = kv.slot("tap")
        extra = [s for s in kv.slots if s.state in ("double_tap", "tap_hold")]
        if not tap or not extra or tap.output.kind != "char":
            continue
        ch = tap.output.text
        out.append(
            Finding(
                id=f"td-latency-{kv.row}-{kv.col}",
                severity="warn",
                category="latency",
                layer=0,
                positions=[pos(0, kv.row, kv.col)],
                message=f"{tap.output.label} is TD{kv.tap_dance} with "
                + ", ".join(f"{s.state}={s.output.label}" for s in extra)
                + f": the tap is only sent after the tapping term ({kv.tapping_term} ms) "
                "expires or on the next key press. This can delay the output.",
                evidence={"tapping_term": kv.tapping_term, "keybr": _keybr_rank(ctx, ch)},
                hypothesis="B3" if ch == " " else None,
            )
        )
    return out


def check_hrm_tapdance(ctx: Context) -> list[Finding]:
    hrm: list[KeyView] = []
    for kv in ctx.model.layers[0]:
        tap, hold = kv.slot("tap"), kv.slot("hold")
        if (
            kv.kind == "tapdance"
            and tap
            and hold
            and tap.output.kind == "char"
            and hold.output.kind == "modifier"
        ):
            hrm.append(kv)
    if not hrm:
        return []
    settings = {s["name"]: s["value"] for s in ctx.model.to_json()["settings"]}
    ev: dict[str, Any] = {
        "keys": [
            {
                "char": k.slot("tap").output.text,  # type: ignore[union-attr]
                "modifier": k.slot("hold").output.label,  # type: ignore[union-attr]
                "td": k.tap_dance,
                "tapping_term": k.tapping_term,
                "finger": k.phys.finger,
            }
            for k in hrm
        ],
        "settings": {
            k: settings.get(k)
            for k in (
                "Tapping Term",
                "Permissive Hold",
                "Hold On Other Key Press",
                "Quick Tap Term",
                "Chordal Hold",
                "Flow Tap",
            )
        },
    }
    if ctx.keybr:
        hrm_chars = {k.slot("tap").output.text for k in hrm}  # type: ignore[union-attr]
        kb = ctx.keybr
        td_letters: set[str] = set()
        plain_letters: set[str] = set()
        for kv in ctx.model.layers[0]:
            tap = kv.slot("tap")
            if tap and tap.output.kind == "char" and tap.output.text.isalpha():
                (td_letters if kv.kind == "tapdance" else plain_letters).add(tap.output.text)

        def avg(cs: set[str]) -> float | None:
            vals = [kb[c]["ms"] for c in cs if c in kb and kb[c]["ms"]]
            return round(mean(vals), 1) if vals else None

        ev["keybr_ms"] = {c: _keybr_rank(ctx, c) for c in sorted(hrm_chars)}
        ev["keybr_mean_ms"] = {
            "hrm_tap_dance": avg(hrm_chars),
            "tap_dance_all_letters": avg(td_letters),
            "plain_letters": avg(plain_letters),
        }
    terms = sorted({k.tapping_term for k in hrm if k.tapping_term})
    return [
        Finding(
            id="hrm-tapdance",
            severity="warn",
            category="latency",
            layer=0,
            positions=[pos(0, k.row, k.col) for k in hrm],
            message=f"{len(hrm)} home-row mods are implemented as tap dances instead of mod-taps "
            f"(tapping term {', '.join(map(str, terms))} ms). Tap dances only resolve "
            "after the term expires or on interruption; fast rolls risk delays and "
            "misfires. Mod-tap options such as Permissive Hold or Chordal Hold do not "
            "apply to tap dances.",
            evidence=ev,
            hypothesis="B4",
            constraint="hrm-order",
        )
    ]


def check_trigger_conflicts(ctx: Context) -> list[Finding]:
    """Same key and same finger: target keys that lie under their own trigger."""
    out: list[Finding] = []
    g = ctx.graph
    for layer, paths in sorted(g.access.items()):
        if layer == 0:
            continue
        singles = _single_hold_paths(g, layer)
        if not singles:
            continue
        blocked: dict[tuple[int, int], dict[str, list[str]]] = defaultdict(
            lambda: {"same_key": [], "same_finger": []}
        )
        content: dict[tuple[int, int], KeyView] = {}
        for kv in ctx.model.layers[layer]:
            if kv.kind in ("none", "transparent"):
                continue
            content[(kv.row, kv.col)] = kv
            for p in singles:
                t = p.triggers[0]
                tkv = ctx.model.key(t.layer, t.row, t.col)
                if (t.row, t.col) == (kv.row, kv.col):
                    blocked[(kv.row, kv.col)]["same_key"].append(t.label)
                elif _finger(tkv) == _finger(kv):
                    blocked[(kv.row, kv.col)]["same_finger"].append(t.label)
        for (r, c), b in sorted(blocked.items()):
            kv = content[(r, c)]
            bad = set(b["same_key"]) | set(b["same_finger"])
            alt = [
                p.label
                for p in paths
                if p.triggers
                and p.label not in bad
                and all((t.row, t.col) != (r, c) for t in p.held)
                and all(
                    _finger(ctx.model.key(t.layer, t.row, t.col)) != _finger(kv) for t in p.held
                )
            ]
            lab = ctx.label(layer, r, c)
            tap = kv.slot("tap")
            is_return = (
                tap is not None
                and tap.output.kind == "layer"
                and tap.output.layer_op in ("DF", "TO")
            )
            if b["same_key"]:
                sev = ("info" if is_return else "warn") if alt else "error"
                msg = (
                    f"{lab} (L{layer}) lies under its own trigger "
                    f"{'/'.join(b['same_key'])} and cannot be reached through it"
                    + (f"; only via {', '.join(alt)}" if alt else " – no other way")
                )
                out.append(
                    Finding(
                        id=f"same-key-L{layer}-{r}-{c}",
                        severity=sev,
                        category="conflict",
                        layer=layer,
                        positions=[pos(layer, r, c)],
                        message=msg,
                        evidence={"trigger": b["same_key"], "alternatives": alt},
                        hypothesis="B5" if (layer, lab) == (6, "F8") else None,
                    )
                )
            elif not alt:
                out.append(
                    Finding(
                        id=f"same-finger-L{layer}-{r}-{c}",
                        severity="error",
                        category="conflict",
                        layer=layer,
                        positions=[pos(layer, r, c)],
                        message=f"{lab} (L{layer}) needs the same finger as the trigger "
                        f"{'/'.join(b['same_finger'])} – no other way",
                        evidence={"trigger": b["same_finger"]},
                    )
                )
        sf = [(rc, b) for rc, b in blocked.items() if b["same_finger"] and not b["same_key"]]
        if sf:
            out.append(
                Finding(
                    id=f"same-finger-L{layer}",
                    severity="info",
                    category="conflict",
                    layer=layer,
                    positions=[pos(layer, r, c) for (r, c), _ in sorted(sf)],
                    message=f"L{layer}: {len(sf)} keys lie on a trigger's finger "
                    "and are "
                    "only reachable via another access: "
                    + ", ".join(
                        f"{ctx.label(layer, r, c)} (not via {'/'.join(b['same_finger'])})"
                        for (r, c), b in sorted(sf)
                    ),
                    evidence={"count": len(sf)},
                )
            )
    return out


def check_same_hand(ctx: Context) -> list[Finding]:
    """Layers whose triggers are on one hand only: content on the same hand costs more."""
    out = []
    for layer in sorted(ctx.graph.access):
        singles = _single_hold_paths(ctx.graph, layer)
        if layer == 0 or not singles:
            continue
        hands = {
            ctx.model.key(p.triggers[0].layer, p.triggers[0].row, p.triggers[0].col).phys.hand
            for p in singles
        }
        if len(hands) != 1:
            continue
        hand = next(iter(hands))
        same = [
            kv
            for kv in ctx.model.layers[layer]
            if kv.kind not in ("none", "transparent") and kv.phys.hand == hand
        ]
        if not same:
            continue
        total = sum(1 for kv in ctx.model.layers[layer] if kv.kind not in ("none", "transparent"))
        out.append(
            Finding(
                id=f"same-hand-L{layer}",
                severity="info",
                category="ergonomics",
                layer=layer,
                positions=[pos(layer, k.row, k.col) for k in same],
                message=f"L{layer} is only activated with the {'left' if hand == 'L' else 'right'} "
                f"hand ({', '.join(p.label for p in singles)}); {len(same)} of {total} "
                "assigned keys are on the same hand (possible, but more costly): "
                + ", ".join(ctx.label(layer, k.row, k.col) for k in same),
                evidence={"hand": hand, "same_hand": len(same), "assigned": total},
            )
        )
    return out


def check_df_return(ctx: Context) -> list[Finding]:
    out = []
    for layer, layer_keys in enumerate(ctx.model.layers):
        for kv in layer_keys:
            for s in kv.slots:
                o = s.output
                if o.kind != "layer" or o.layer_op not in ("DF", "TO", "TG") or o.layer in (0,):
                    continue
                target = o.layer or 0
                back = [
                    f"L{target}[{k.row},{k.col}] {s2.output.label}"
                    for k in ctx.model.layers[target]
                    for s2 in k.slots
                    if s2.output.kind == "layer"
                    and s2.output.layer == 0
                    and s2.output.layer_op in ("DF", "TO")
                ]
                if o.layer_op == "TG":
                    back.append(f"tap {o.label} again")
                hold_access = [
                    p.label
                    for p in ctx.graph.access.get(target, [])
                    if p.triggers and all(t.held for t in p.triggers)
                ]
                out.append(
                    Finding(
                        id=f"lock-L{layer}-{kv.row}-{kv.col}",
                        severity="info" if back else "error",
                        category="reachability",
                        layer=layer,
                        positions=[pos(layer, kv.row, kv.col)],
                        message=f"{o.label} on L{layer} locks L{target}; "
                        + (f"way back: {', '.join(back)}" if back else "no way back!")
                        + f". While L{target} is locked, the hold triggers of the "
                        "base layer are not available.",
                        evidence={"way_back": back, "also_via_hold": hold_access},
                    )
                )
    return out


def check_duplicates(ctx: Context) -> list[Finding]:
    locs: dict[str, set[tuple[int, int, int, str]]] = defaultdict(set)
    for layer, keys in enumerate(ctx.model.layers):
        for kv in keys:
            for s in kv.slots:
                o = s.output
                if o.kind in ("char", "dead") and o.text and o.text not in (" ", "\n", "\t"):
                    locs[o.text].add((layer, kv.row, kv.col, s.state))
    dups = {}
    for ch, ls in locs.items():
        layers = sorted({x[0] for x in ls})
        if len(layers) >= 2:
            dups[ch] = sorted(ls)
    if not dups:
        return []
    positions = [pos(layer, r, c) for v in dups.values() for (layer, r, c, _) in v]
    summary = {
        ch: [f"L{layer}[{r},{c}]{'' if st == 'tap' else ' ' + st}" for layer, r, c, st in v]
        for ch, v in sorted(dups.items())
    }
    return [
        Finding(
            id="duplicates",
            severity="info",
            category="redundancy",
            positions=positions,
            message=f"{len(dups)} characters are on several layers (e.g. "
            + ", ".join(
                f"{c!r}: {' / '.join(sorted({s.split('[')[0] for s in v}))}"
                for c, v in list(summary.items())[:8]
            )
            + "). Intentional (convenient access in context) or wasted space?",
            evidence={"chars": summary},
            hypothesis="B8",
        )
    ]


def check_free_good_positions(ctx: Context) -> list[Finding]:
    out = []
    kb = ctx.model.keyboard
    for layer, paths in sorted(ctx.graph.access.items()):
        if layer == 0 or ctx.model.is_empty(layer):
            continue
        holds = [p for p in paths if p.triggers]
        free = []
        for kv in ctx.model.layers[layer]:
            if kv.kind != "none" or kb.tap_effort(kv.phys) > 1.3:
                continue
            usable = any(
                all(
                    (t.row, t.col) != (kv.row, kv.col)
                    and _finger(ctx.model.key(t.layer, t.row, t.col)) != _finger(kv)
                    for t in p.held
                )
                for p in holds
            )
            if usable:
                free.append(kv)
        if free:
            out.append(
                Finding(
                    id=f"free-good-L{layer}",
                    severity="info",
                    category="resources",
                    layer=layer,
                    positions=[pos(layer, k.row, k.col) for k in free],
                    message=f"L{layer}: {len(free)} easily reachable position(s) are free "
                    "(KC_NO): "
                    + ", ".join(
                        f"[{k.row},{k.col}] {k.phys.finger}/{k.phys.row_name}" for k in free
                    ),
                    evidence={"effort_limit": 1.3},
                )
            )
    return out


def check_resources(ctx: Context) -> list[Finding]:
    r = ctx.model.resources()
    return [
        Finding(
            id="free-resources",
            severity="info",
            category="resources",
            message=f"Unused resources: {len(r['combo']['free'])} combos, "
            f"{len(r['key_override']['free'])} key overrides, "
            f"{len(r['tap_dance']['free'])} tap dances, {len(r['macro']['free'])} macros, "
            f"{len(r['layers']['empty'])} empty layers",
            evidence=r,
            hypothesis="B7",
        )
    ]


def check_host_support(ctx: Context) -> list[Finding]:
    keypad: list[dict[str, int]] = []
    keypad_raw: list[str] = []
    hid: list[dict[str, int]] = []
    hid_layers: set[int] = set()
    for layer, keys in enumerate(ctx.model.layers):
        for kv in keys:
            for s in kv.slots:
                a = s.action
                inner = a.inner if isinstance(a, Modded) else a
                if not isinstance(inner, Basic):
                    continue
                if inner.key.category == "keypad" and s.output.kind == "char":
                    keypad.append(pos(layer, kv.row, kv.col))
                    keypad_raw.append(
                        f"L{layer}[{kv.row},{kv.col}] {s.state}: {s.raw}"
                        + (f" (TD{kv.tap_dance})" if kv.tap_dance is not None else "")
                    )
                if inner.key.category == "hid_edit":
                    hid.append(pos(layer, kv.row, kv.col))
                    hid_layers.add(layer)
    out = []
    if keypad:
        out.append(
            Finding(
                id="keypad-keycodes",
                severity="info",
                category="host",
                positions=keypad,
                message="Keypad keycodes produce characters ("
                + "; ".join(keypad_raw)
                + "). They send different scancodes than the main keyboard (e.g. KP-* instead "
                "of Shift+8) and behave differently in some programs "
                "(shortcuts, terminal, Vim, NumLock).",
                evidence={"locations": keypad_raw},
                hypothesis="B9",
            )
        )
    if hid:
        dormant = all(layer not in ctx.graph.access for layer in hid_layers)
        out.append(
            Finding(
                id="hid-edit-keycodes",
                severity="info",
                category="host",
                positions=hid,
                message="HID edit keycodes (KC_UNDO/CUT/COPY/PASTE/AGAIN) on "
                + ", ".join(f"L{x}" for x in sorted(hid_layers))
                + " are ignored by many Linux programs; Ctrl+Z/X/C/V/Y are more robust"
                + (" (only affects a dormant layer)" if dormant else ""),
                evidence={"layer": sorted(hid_layers), "dormant": dormant},
                hypothesis="B10",
            )
        )
    return out


def check_macros(ctx: Context) -> list[Finding]:
    out = []
    lay = ctx.model.to_json()
    for m in lay["macros"]:
        if m["empty"] or not m.get("uncertain"):
            continue
        used = [
            pos(layer, kv.row, kv.col)
            for layer, keys in enumerate(ctx.model.layers)
            for kv in keys
            for s in kv.slots
            if s.output.macro == m["index"]
        ]
        out.append(
            Finding(
                id=f"macro-uncertain-M{m['index']}",
                severity="warn",
                category="host",
                positions=used,
                message=f"M{m['index']} ({m['steps']}) may not produce the intended "
                f"output under {ctx.model.host.xkb}: " + "; ".join(m.get("notes", [])),
                evidence={"simulated": m["preview"]},
            )
        )
    return out


# --------------------------------------------------------------------------- Rules


ARROW_SUFFIX = ("LEFT", "DOWN", "UP", "RIGHT")


def _arrow_dir(key: str | None) -> str | None:
    if not key:
        return None
    k = key.replace("RGHT", "RIGHT").replace("WHL", "WH_")
    for d in ARROW_SUFFIX:
        if k.endswith(d) or k.endswith("_" + d[0]):
            return d
    return None


def check_rules(ctx: Context) -> tuple[list[Finding], list[dict[str, Any]]]:
    findings: list[Finding] = []
    results: list[dict[str, Any]] = []
    for c in ctx.constraints:
        if c.kind != "rule":
            continue
        violations: list[str] = []
        vpos: list[dict[str, int]] = []
        if c.check == "inner_column_plain":
            for layer, keys in enumerate(ctx.model.layers):
                for kv in keys:
                    if kv.phys.column != "index_inner":
                        continue
                    bad = [
                        s
                        for s in kv.slots
                        if s.state in ("hold", "tap_hold") or s.output.kind == "layer"
                    ]
                    if kv.kind in ("layertap", "modtap") or bad:
                        violations.append(f"L{layer}[{kv.row},{kv.col}] {kv.raw}")
                        vpos.append(pos(layer, kv.row, kv.col))
        elif c.check == "neio_arrows":
            for layer in c.layers:
                rows = [
                    kv
                    for kv in ctx.model.layers[layer]
                    if kv.phys.hand == "R"
                    and kv.phys.row_name == "home"
                    and kv.phys.column in ("index", "middle", "ring", "pinky")
                ]
                rows.sort(key=lambda k: k.phys.x)
                dirs = []
                for kv in rows:
                    t = kv.slot("tap")
                    dirs.append(_arrow_dir(t.output.key if t else None))
                if dirs != list(ARROW_SUFFIX):
                    violations.append(f"L{layer}: NEIO = {dirs}")
                    vpos += [pos(layer, k.row, k.col) for k in rows]
        elif c.check == "bilateral_triggers":
            for layer in c.layers:
                hands = {
                    ctx.model.key(
                        p.triggers[0].layer, p.triggers[0].row, p.triggers[0].col
                    ).phys.hand
                    for p in _single_hold_paths(ctx.graph, layer)
                }
                if hands != {"L", "R"}:
                    violations.append(f"L{layer}: triggers only {sorted(hands) or 'none'}")
        else:
            violations.append(f"unknown check {c.check!r}")
        results.append(
            {
                "id": c.id,
                "title": c.title,
                "passed": not violations,
                "violations": violations,
                "locked": c.locked,
            }
        )
        if violations:
            findings.append(
                Finding(
                    id=f"rule-{c.id}",
                    severity="error",
                    category="rule",
                    positions=vpos,
                    message=f"Rule violated: {c.title} – " + "; ".join(violations),
                    evidence={"violations": violations},
                    constraint=c.id,
                )
            )
    return findings, results


def run_checks(ctx: Context) -> tuple[list[Finding], list[dict[str, Any]]]:
    findings: list[Finding] = []
    for check in (
        check_unreachable_layers,
        check_dead_keys_base,
        check_td_latency,
        check_hrm_tapdance,
        check_trigger_conflicts,
        check_same_hand,
        check_df_return,
        check_duplicates,
        check_free_good_positions,
        check_resources,
        check_host_support,
        check_macros,
    ):
        findings += check(ctx)
    rule_findings, rule_results = check_rules(ctx)
    findings += rule_findings
    return findings, rule_results


def keycode_is(raw: str, name: str) -> bool:
    a = parse(raw)
    return isinstance(a, Basic) and a.key.name == name
