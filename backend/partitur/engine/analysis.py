"""Analyse: Erzeugungsgraph, Vollständigkeit, Kennzahlen, Findings – als ein Report."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from .charsets import load_charset, load_functions, load_shortcuts
from .constraints import Constraint, load_constraints
from .findings import SEVERITIES, Context, Finding, pos, run_checks
from .frequency import FreqTable, available_profiles, load_freq, mixed, normalize_mix
from .model import LayoutModel
from .reach import Graph, Way, build_graph, char_target, key_target, mod_target, shortcut_target

TARGET_SETS = ("de", "en")
MAX_ALTERNATIVES = 5
B6_CHARS = "€§°²³µ"
WHITESPACE = {"\n", "\t", " "}


def _way_summary(w: Way | None) -> dict[str, Any] | None:
    return w.to_json() if w else None


def _status(w: Way | None) -> str:
    if w is None:
        return "missing"
    return "cumbersome" if w.cumbersome else "covered"


# --------------------------------------------------------------------------- Vollständigkeit


def completeness(g: Graph) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for cid in TARGET_SETS:
        cs = load_charset(cid)
        items = []
        for c in cs.chars:
            w = g.char(c)
            items.append(
                {
                    "char": c,
                    "group": cs.group_of(c),
                    "status": _status(w),
                    "best": _way_summary(w),
                    "ways_total": g.total(char_target(c)),
                    "alternatives": [x.to_json() for x in g.ways.get(char_target(c), [])[1:]],
                }
            )
        out[cid] = {"name": cs.name, "items": items, **_counts(items)}

    fitems = []
    for f in load_functions():
        cands: list[Way] = []
        total = 0
        targets = [key_target(k) for k in f.get("keys", [])] + [
            mod_target(m) for m in f.get("mods", [])
        ]
        for t in targets:
            cands += g.ways.get(t, [])
            total += g.total(t)
        cands.sort(key=lambda w: w.cost)
        w = cands[0] if cands else None
        fitems.append(
            {
                "id": f["id"],
                "label": f["label"],
                "group": f["group"],
                "status": _status(w),
                "best": _way_summary(w),
                "ways_total": total,
                "alternatives": [x.to_json() for x in cands[1 : MAX_ALTERNATIVES + 1]],
            }
        )
    out["functions"] = {"name": "Funktionen", "items": fitems, **_counts(fitems)}

    sitems = []
    for s in load_shortcuts():
        st = shortcut_target(s["mods"], s["key"])
        w = g.best(st)
        sitems.append(
            {
                "label": s["label"],
                "group": s["group"],
                "status": _status(w),
                "best": _way_summary(w),
                "ways_total": g.total(st),
                "alternatives": [x.to_json() for x in g.ways.get(st, [])[1:]],
            }
        )
    out["shortcuts"] = {"name": "Shortcuts", "items": sitems, **_counts(sitems)}
    return out


def _counts(items: list[dict[str, Any]]) -> dict[str, int]:
    c = {"covered": 0, "cumbersome": 0, "missing": 0}
    for i in items:
        c[i["status"]] += 1
    return {**c, "total": len(items)}


def completeness_findings(comp: dict[str, Any], constraints: list[Constraint]) -> list[Finding]:
    goal = next((c for c in constraints if c.kind == "goal"), None)
    out: list[Finding] = []
    for cid in (*TARGET_SETS, "functions", "shortcuts"):
        sec = comp[cid]
        key = "char" if cid in TARGET_SETS else "label"
        missing = [i for i in sec["items"] if i["status"] == "missing"]
        cumbersome = [i for i in sec["items"] if i["status"] == "cumbersome"]
        in_goal = goal is not None and (cid in goal.charsets or cid == "functions")
        if missing:
            out.append(
                Finding(
                    id=f"missing-{cid}",
                    severity="error" if in_goal else "warn",
                    category="completeness",
                    message=f"{sec['name']}: {len(missing)} nicht erreichbar: "
                    + " ".join(repr(i[key]) if key == "char" else i[key] for i in missing),
                    evidence={"fehlend": [i[key] for i in missing]},
                    constraint=goal.id if in_goal and goal else None,
                )
            )
        if cumbersome:
            out.append(
                Finding(
                    id=f"cumbersome-{cid}",
                    severity="warn" if cid in TARGET_SETS else "info",
                    category="completeness",
                    positions=[k for i in cumbersome for k in _final_positions(i["best"])],
                    message=f"{sec['name']}: {len(cumbersome)} nur umständlich erreichbar "
                    "(Kosten > 5 oder ≥ 3 gehaltene Tasten): "
                    + ", ".join(f"{i[key]} ({i['best']['cost']})" for i in cumbersome),
                    evidence={"umstaendlich": {i[key]: i["best"]["steps"] for i in cumbersome}},
                )
            )
    # Hypothese B6: € § ° ² ³ µ
    items = {i["char"]: i for i in comp["de"]["items"]}
    b6 = {c: items[c] for c in B6_CHARS if c in items}
    hard = [c for c, i in b6.items() if i["status"] != "covered"]
    out.append(
        Finding(
            id="b6-special-chars",
            severity="warn" if hard else "info",
            category="completeness",
            positions=[k for i in b6.values() if i["best"] for k in _final_positions(i["best"])],
            message="€ § ° ² ³ µ: "
            + "; ".join(f"{c} {_short(i)}" for c, i in b6.items())
            + (f" – unbequem: {' '.join(hard)}" if hard else " – alle bequem erreichbar"),
            evidence={c: (i["best"]["steps"] if i["best"] else None) for c, i in b6.items()},
            hypothesis="B6",
        )
    )
    return out


def _short(i: dict[str, Any]) -> str:
    b = i["best"]
    if not b:
        return "fehlt"
    return f"{b['cost']} ({b['held']} gehalten, {'L' + str(b['layer'])})"


def _final_positions(best: dict[str, Any] | None) -> list[dict[str, int]]:
    if not best:
        return []
    return [pos(k["layer"], k["row"], k["col"]) for k in best["keys"] if k["role"] == "final"]


# --------------------------------------------------------------------------- Kennzahlen


def metrics(g: Graph, ft: FreqTable) -> dict[str, Any]:
    universe = set(WHITESPACE)
    for cid in TARGET_SETS:
        universe |= set(load_charset(cid).chars)
    covered_p = missing_p = outside_p = 0.0
    cost_sum = layer_sum = mod_sum = dead_sum = 0.0
    finger_load: dict[str, float] = defaultdict(float)
    best: dict[str, Way] = {}
    missing_chars: dict[str, float] = {}
    for c, p in ft.chars.items():
        if c not in universe:
            outside_p += p
            continue
        w = g.char(c)
        if w is None:
            missing_p += p
            missing_chars[c] = p
            continue
        best[c] = w
        covered_p += p
        cost_sum += p * w.cost
        layer_sum += p * (1 if any(t for t in w.access.triggers) else 0)
        mod_sum += p * len(w.mods)
        dead_sum += p * (1 if "tottaste" in w.flags else 0)
        for k in w.keys():  # noqa: SIM118 – Way.keys() ist eine Methode, kein dict
            pk = g.model.keyboard.key_at(k["row"], k["col"])
            if pk:
                finger_load[f"{pk.hand}-{pk.finger}"] += p
    sfb = alt = switch = total_b = 0.0
    for bg, p in ft.bigrams.items():
        a, b = bg[0], bg[1]
        if a not in best or b not in best:
            continue
        wa, wb = best[a], best[b]
        fa = g.model.keyboard.key_at(wa.final.row, wa.final.col)
        fb = g.model.keyboard.key_at(wb.final.row, wb.final.col)
        if fa is None or fb is None:
            continue
        total_b += p
        if (fa.hand, fa.finger) == (fb.hand, fb.finger) and fa.pos != fb.pos:
            sfb += p
        if fa.hand != fb.hand:
            alt += p
        if wa.access.label != wb.access.label:
            switch += p
    lt = sum(finger_load.values()) or 1.0
    per = 1000 / covered_p if covered_p else 0.0
    return {
        "profile": ft.id,
        "name": ft.name,
        "abdeckung": {
            "abgedeckt": round(covered_p, 4),
            "fehlend": round(missing_p, 5),
            "ausserhalb_zielzeichensatz": round(outside_p, 4),
            "fehlende_zeichen": {
                c: round(p * 1000, 3) for c, p in sorted(missing_chars.items(), key=lambda x: -x[1])
            },
        },
        "kosten_pro_zeichen": round(cost_sum / covered_p, 3) if covered_p else None,
        "layer_zugriffe_pro_1000": round(layer_sum * per, 1),
        "modifier_pro_1000": round(mod_sum * per, 1),
        "tottasten_aufloesungen_pro_1000": round(dead_sum * per, 2),
        "same_finger_bigramme": round(sfb / total_b, 4) if total_b else None,
        "handwechselrate": round(alt / total_b, 4) if total_b else None,
        "layer_wechsel_pro_1000": round(1000 * switch / total_b, 1) if total_b else None,
        "fingerlast": {k: round(v / lt, 4) for k, v in sorted(finger_load.items())},
    }


# --------------------------------------------------------------------------- Navigation


def nav_graph(g: Graph) -> dict[str, Any]:
    edges = []
    for layer, paths in sorted(g.access.items()):
        for p in paths:
            if not p.triggers:
                continue
            t = p.triggers[-1]
            pk = g.model.keyboard.key_at(t.row, t.col)
            edges.append(
                {
                    "from": p.layers[-2]
                    if len(p.layers) > 1 and t.op not in ("DF", "TO")
                    else t.layer,
                    "to": layer,
                    "via": p.label,
                    "op": t.op,
                    "state": t.state,
                    "held": t.held,
                    "hand": pk.hand if pk else None,
                    "depth": len(p.triggers),
                    "cost": round(p.cost, 2),
                    "row": t.row,
                    "col": t.col,
                    "trigger_layer": t.layer,
                }
            )
    nodes = [
        {"layer": i, "empty": g.model.is_empty(i), "reachable": i in g.access}
        for i in range(len(g.model.layers))
    ]
    return {"nodes": nodes, "edges": edges}


# --------------------------------------------------------------------------- Report


def analyze(
    model: LayoutModel,
    mix: dict[str, float] | None = None,
    keybr_chars: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    constraints = load_constraints()
    freqs = {pid: load_freq(pid) for pid in available_profiles()}
    freqs["mix"] = mixed(mix)
    wanted: set[str] = set()
    for cid in TARGET_SETS:
        wanted |= set(load_charset(cid).chars)
    for ft in freqs.values():
        wanted |= {c for c, p in ft.chars.items() if p > 1e-6}
    g = build_graph(model, wanted)
    keybr = {r["char"]: r for r in keybr_chars} if keybr_chars else None
    ctx = Context(model, g, constraints, freqs, keybr)

    comp = completeness(g)
    findings, rules = run_checks(ctx)
    findings += completeness_findings(comp, constraints)
    order = {s: i for i, s in enumerate(SEVERITIES)}
    findings.sort(key=lambda f: (order[f.severity], f.category, f.id))

    return {
        "source": model.vil.path.name if model.vil.path else None,
        "host": {"id": model.host.id, "xkb": model.host.xkb},
        "mix": normalize_mix(mix),
        "summary": {s: sum(1 for f in findings if f.severity == s) for s in SEVERITIES},
        "findings": [f.to_json() for f in findings],
        "rules": rules,
        "constraints": [c.to_json() for c in constraints],
        "completeness": comp,
        "metrics": {pid: metrics(g, ft) for pid, ft in freqs.items()},
        "navigation": nav_graph(g),
        "access": {str(k): [p.to_json() for p in v] for k, v in sorted(g.access.items())},
        "resources": model.resources(),
        "keybr_filter": "en-colemak-dh-matrix, letzte 1000 Sessions" if keybr else None,
    }


def generation_graph(g: Graph, limit: int = 3) -> dict[str, list[dict[str, Any]]]:
    """Kompakter Erzeugungsgraph für report.json: pro Ziel die besten Wege."""
    return {t: [w.to_json() for w in ws[:limit]] for t, ws in sorted(g.ways.items())}
