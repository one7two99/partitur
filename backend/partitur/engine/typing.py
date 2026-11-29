"""keybr-Auswertung auf dem Sweep: Heatmaps, Trends, Schwachstellen, Tap-Dance-Effekt.

Zeichen werden über den Layer, auf dem sie direkt getippt werden (L0, Ziffern über L3),
auf physische Tasten abgebildet. Tastenart:
- ``normal``     – einfacher Keycode
- ``td_hrm``     – Tap-Dance mit Modifier-Hold (Home-Row-Mod)
- ``td_layer``   – Tap-Dance mit Layer-Hold bzw. Tap-Hold
- ``td``         – sonstiger Tap-Dance
- ``lt``         – Layer-Tap (LT)
- ``layer_key``  – Zeichen liegt auf einem Layer (z. B. Ziffern auf L3)
"""

from __future__ import annotations

import math
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from typing import Any

from .keybr import Filter, KeybrStore
from .model import KeyView, LayoutModel

KEY_TYPES = ("normal", "td_hrm", "td_layer", "td", "lt", "layer_key")
TYPE_LABEL = {
    "normal": "normal",
    "td_hrm": "Tap-Dance (HRM)",
    "td_layer": "Tap-Dance (Layer)",
    "td": "Tap-Dance",
    "lt": "Layer-Tap",
    "layer_key": "auf Layer",
}
BASELINE_LAYOUT = "en-colemak-dh-wide"  # letzte Ära ohne Sweep/Tap-Dances


@dataclass(frozen=True)
class KeyInfo:
    char: str
    layer: int
    row: int
    col: int
    hand: str
    finger: str
    row_name: str
    column: str
    type: str
    td: int | None
    term: int | None

    def to_json(self) -> dict[str, Any]:
        return {k: getattr(self, k) for k in self.__dataclass_fields__}


def _key_type(kv: KeyView) -> str:
    if kv.kind == "layertap":
        return "lt"
    if kv.kind != "tapdance":
        return "normal"
    hold = kv.slot("hold")
    th = kv.slot("tap_hold")
    if hold and hold.output.kind == "modifier":
        return "td_hrm"
    if (hold and hold.output.kind == "layer") or (th and th.output.kind == "layer"):
        return "td_layer"
    return "td"


def key_map(model: LayoutModel) -> dict[str, KeyInfo]:
    """Zeichen -> Taste. L0 hat Vorrang; Ziffern u. Ä. kommen vom Layer, wo sie getippt werden."""
    out: dict[str, KeyInfo] = {}
    for layer in range(len(model.layers)):
        for kv in model.layers[layer]:
            tap = kv.slot("tap")
            if not tap or tap.output.kind != "char" or not tap.output.text:
                continue
            ch = tap.output.text
            if ch in out:
                continue
            p = kv.phys
            out[ch] = KeyInfo(
                ch,
                layer,
                kv.row,
                kv.col,
                p.hand,
                p.finger,
                p.row_name,
                p.column,
                _key_type(kv) if layer == 0 else "layer_key",
                kv.tap_dance,
                kv.tapping_term,
            )
        if layer == 0:
            # Großbuchstaben: gleiche Taste wie der Kleinbuchstabe (mit Shift)
            for ch, ki in list(out.items()):
                if ch.isalpha() and ch.upper() not in out:
                    out[ch.upper()] = KeyInfo(ch.upper(), *list(ki.to_json().values())[1:])
    return out


def _wmean(pairs: list[tuple[float, float]]) -> float | None:
    """Gewichteter Mittelwert aus (Wert, Gewicht)."""
    tw = sum(w for _, w in pairs)
    return sum(v * w for v, w in pairs) / tw if tw else None


# --------------------------------------------------------------------------- Heatmap


def heatmap(store: KeybrStore, model: LayoutModel, f: Filter) -> dict[str, Any]:
    km = key_map(model)
    stats = store.char_stats(f)
    keys: dict[tuple[int, int, int], dict[str, Any]] = {}
    unmapped = []
    for r in stats:
        ki = km.get(r["char"])
        if ki is None:
            unmapped.append(r["char"])
            continue
        k = keys.setdefault(
            (ki.layer, ki.row, ki.col),
            {**ki.to_json(), "chars": [], "hits": 0, "misses": 0, "_ms": []},
        )
        k["chars"].append(r["char"])
        k["hits"] += r["hits"]
        k["misses"] += r["misses"]
        if r["ms"]:
            k["_ms"].append((r["ms"], r["hits"]))
    out = []
    for k in keys.values():
        k["ms"] = _wmean(k.pop("_ms"))
        k["error_rate"] = k["misses"] / (k["hits"] + k["misses"]) if k["hits"] else 0
        out.append(k)
    out.sort(key=lambda k: (k["layer"], k["row"], k["col"]))
    return {"filter": _fjson(f), "keys": out, "unmapped": unmapped, "chars": stats}


def _fjson(f: Filter) -> dict[str, Any]:
    return {
        "layout": f.layout,
        "since": f.since,
        "until": f.until,
        "text_types": list(f.text_types),
        "last_n": f.last_n,
    }


# --------------------------------------------------------------------------- Schwachstellen


def weaknesses(store: KeybrStore, model: LayoutModel, f: Filter) -> dict[str, Any]:
    km = key_map(model)
    rows = [r for r in store.char_stats(f) if r["char"] in km and r["ms"] and r["hits"] >= 20]
    if not rows:
        return {"keys": [], "fingers": [], "rows": [], "types": []}
    ms_vals = [r["ms"] for r in rows]
    er_vals = [r["error_rate"] for r in rows]

    def z(v: float, vals: list[float]) -> float:
        m = sum(vals) / len(vals)
        sd = math.sqrt(sum((x - m) ** 2 for x in vals) / len(vals)) or 1.0
        return (v - m) / sd

    keys = []
    for r in rows:
        ki = km[r["char"]]
        score = 0.7 * z(r["ms"], ms_vals) + 0.3 * z(r["error_rate"], er_vals)
        keys.append(
            {
                "char": r["char"],
                "ms": round(r["ms"]),
                "error_rate": round(r["error_rate"], 4),
                "hits": r["hits"],
                "score": round(score, 2),
                "finger": ki.finger,
                "hand": ki.hand,
                "row": ki.row_name,
                "type": ki.type,
                "layer": ki.layer,
                "pos": [ki.row, ki.col],
            }
        )
    keys.sort(key=lambda k: -k["score"])

    def group(field: str) -> list[dict[str, Any]]:
        g: dict[str, list[dict[str, Any]]] = {}
        for k in keys:
            name = f"{k['hand']}-{k['finger']}" if field == "finger" else str(k[field])
            g.setdefault(name, []).append(k)
        res = []
        for name, ks in g.items():
            res.append(
                {
                    "name": name,
                    "chars": "".join(k["char"] for k in ks),
                    "ms": round(_wmean([(k["ms"], k["hits"]) for k in ks]) or 0),
                    "error_rate": round(_wmean([(k["error_rate"], k["hits"]) for k in ks]) or 0, 4),
                    "hits": sum(k["hits"] for k in ks),
                }
            )
        res.sort(key=lambda x: -x["ms"])
        return res

    return {"keys": keys, "fingers": group("finger"), "rows": group("row"), "types": group("type")}


# --------------------------------------------------------------------------- Trends


def trends(
    store: KeybrStore,
    model: LayoutModel,
    f: Filter,
    chars: list[str] | None = None,
    bucket: str = "week",
) -> dict[str, Any]:
    """Zeitreihen: Gesamt-WPM/Genauigkeit (alle Layouts, mit Layoutwechseln) und
    ⌀ ms je Tastenart, Finger und ausgewählten Zeichen im gefilterten Layout."""
    fmt = {"week": "%Y-%W", "month": "%Y-%m", "day": "%Y-%m-%d"}[bucket]
    km = key_map(model)
    with closing(sqlite3.connect(f"file:{store.cache}?mode=ro", uri=True)) as con:
        overall = [
            {
                "bucket": b,
                "start": s,
                "sessions": n,
                "wpm": round(cpm / 5, 1),
                "accuracy": round(1 - err / ln, 4) if ln else None,
                "layout": lay,
            }
            for b, s, n, cpm, err, ln, lay in con.execute(
                f"SELECT strftime('{fmt}', ts) AS b, MIN(ts), COUNT(*), "
                f"SUM(speed_cpm * length) / SUM(length), SUM(errors), SUM(length), "
                f"(SELECT layout FROM sessions s2 WHERE strftime('{fmt}', s2.ts) = "
                f"strftime('{fmt}', sessions.ts) GROUP BY layout ORDER BY COUNT(*) DESC LIMIT 1) "
                f"FROM sessions GROUP BY b ORDER BY b"
            )
        ]
        where, args = f.where()
        per_char = con.execute(
            f"SELECT strftime('{fmt}', s.ts) AS b, h.code_point, SUM(h.hits), "
            f"SUM(h.time_to_type * h.hits) / NULLIF(SUM(h.hits), 0) "
            f"FROM hist h JOIN sessions s ON s.id = h.session_id "
            f"{where.replace('layout', 's.layout').replace('ts ', 's.ts ')} "
            f"GROUP BY b, h.code_point ORDER BY b",
            args,
        ).fetchall()
        switches = [
            {"layout": lay, "first": first}
            for lay, first in con.execute(
                "SELECT layout, MIN(ts) FROM sessions GROUP BY layout ORDER BY MIN(ts)"
            )
        ]
    by_bucket: dict[str, dict[str, list[tuple[float, float]]]] = {}
    char_series: dict[str, dict[str, float]] = {}
    wanted = set(chars or [])
    for b, cp, hits, ms in per_char:
        ch = chr(cp)
        ki = km.get(ch)
        if ki is None or ms is None or not hits:
            continue
        d = by_bucket.setdefault(b, {})
        d.setdefault(f"type:{ki.type}", []).append((ms, hits))
        d.setdefault(f"finger:{ki.hand}-{ki.finger}", []).append((ms, hits))
        if ch in wanted:
            char_series.setdefault(ch, {})[b] = round(ms, 1)
    buckets = sorted(by_bucket)
    series: dict[str, list[float | None]] = {}
    keys = sorted({k for d in by_bucket.values() for k in d})
    for k in keys:
        series[k] = [
            round(v, 1) if (v := _wmean(by_bucket[b].get(k, []))) is not None else None
            for b in buckets
        ]
    return {
        "bucket": bucket,
        "overall": overall,
        "layout_switches": switches,
        "filtered": {
            "buckets": buckets,
            "series": series,
            "chars": {
                c: [char_series.get(c, {}).get(b) for b in buckets] for c in sorted(char_series)
            },
        },
        "filter": _fjson(f),
    }


# --------------------------------------------------------------------------- Tap-Dance-Effekt


def _solve(a: list[list[float]], b: list[float]) -> list[float] | None:
    """Gauß-Elimination mit Pivotsuche; None bei singulärer Matrix."""
    n = len(b)
    m = [row[:] + [b[i]] for i, row in enumerate(a)]
    for c in range(n):
        piv = max(range(c, n), key=lambda r: abs(m[r][c]))
        if abs(m[piv][c]) < 1e-9:
            return None
        m[c], m[piv] = m[piv], m[c]
        for r in range(n):
            if r != c:
                fct = m[r][c] / m[c][c]
                m[r] = [x - fct * y for x, y in zip(m[r], m[c], strict=True)]
    return [m[i][n] / m[i][i] for i in range(n)]


def _wls(rows: list[dict[str, Any]], features: list[str]) -> dict[str, Any] | None:
    """Gewichtete Regression ms ~ features (0/1-Dummies), Gewicht = Treffer."""
    names = ["basis", *features]
    x = [[1.0, *[float(r[f]) for f in features]] for r in rows]
    y = [r["ms"] for r in rows]
    w = [r["hits"] for r in rows]
    k = len(names)
    xtwx = [
        [sum(w[i] * x[i][p] * x[i][q] for i in range(len(rows))) for q in range(k)]
        for p in range(k)
    ]
    xtwy = [sum(w[i] * x[i][p] * y[i] for i in range(len(rows))) for p in range(k)]
    beta = _solve(xtwx, xtwy)
    if beta is None:
        return None
    pred = [sum(b * xi for b, xi in zip(beta, row, strict=True)) for row in x]
    ybar = sum(wi * yi for wi, yi in zip(w, y, strict=True)) / sum(w)
    ss_res = sum(wi * (yi - pi) ** 2 for wi, yi, pi in zip(w, y, pred, strict=True))
    ss_tot = sum(wi * (yi - ybar) ** 2 for wi, yi in zip(w, y, strict=True)) or 1.0
    return {
        "koeffizienten_ms": {n: round(b, 1) for n, b in zip(names, beta, strict=True)},
        "r2": round(1 - ss_res / ss_tot, 3),
        "n": len(rows),
    }


def td_effect(
    store: KeybrStore, model: LayoutModel, f: Filter, baseline: Filter | None = None
) -> dict[str, Any]:
    """Trennt den Tap-Dance-Effekt vom Finger-/Reihen-Effekt (Hypothese, nicht Annahme)."""
    km = key_map(model)
    stats = {r["char"]: r for r in store.char_stats(f) if r["ms"] and r["hits"] >= 20}
    letters = [c for c in stats if c.isalpha() and c.islower() and c in km]
    rows = []
    for c in letters:
        ki = km[c]
        rows.append(
            {
                "char": c,
                "ms": stats[c]["ms"],
                "hits": stats[c]["hits"],
                "type": ki.type,
                "finger": ki.finger,
                "row": ki.row_name,
                "hand": ki.hand,
                "td": int(ki.type.startswith("td")),
                "td_hrm": int(ki.type == "td_hrm"),
                "td_layer": int(ki.type == "td_layer"),
            }
        )

    # 1) Vergleich innerhalb desselben Fingers bzw. derselben Reihe
    def strat(field: str) -> list[dict[str, Any]]:
        out = []
        groups: dict[str, list[dict[str, Any]]] = {}
        for r in rows:
            name = f"{r['hand']}-{r[field]}" if field == "finger" else r[field]
            groups.setdefault(name, []).append(r)
        for name, rs in sorted(groups.items()):
            td = [r for r in rs if r["td"]]
            pl = [r for r in rs if not r["td"]]
            if not td or not pl:
                continue
            mt = _wmean([(r["ms"], r["hits"]) for r in td]) or 0
            mp = _wmean([(r["ms"], r["hits"]) for r in pl]) or 0
            out.append(
                {
                    "gruppe": name,
                    "td": "".join(r["char"] for r in td),
                    "normal": "".join(r["char"] for r in pl),
                    "td_ms": round(mt),
                    "normal_ms": round(mp),
                    "differenz_ms": round(mt - mp),
                }
            )
        return out

    # 2) Regression ms ~ Finger + Reihe + Tap-Dance-Art
    for r in rows:
        for fg in ("pinky", "ring", "middle"):
            r[f"finger_{fg}"] = int(r["finger"] == fg)
        for rw in ("top", "bottom"):
            r[f"reihe_{rw}"] = int(r["row"] == rw)
    feats = [
        "finger_pinky",
        "finger_ring",
        "finger_middle",
        "reihe_top",
        "reihe_bottom",
        "td_hrm",
        "td_layer",
    ]
    model_fit = _wls(rows, feats) if len(rows) > len(feats) + 3 else None

    # 3) Ären-Vergleich: derselbe Buchstabe vorher ohne Tap-Dance (Wide) vs. jetzt
    did = None
    if baseline is not None:
        base = {r["char"]: r for r in store.char_stats(baseline) if r["ms"] and r["hits"] >= 20}
        per = []
        for r in rows:
            b = base.get(r["char"])
            if b:
                per.append(
                    {
                        "char": r["char"],
                        "type": r["type"],
                        "jetzt_ms": round(r["ms"]),
                        "vorher_ms": round(b["ms"]),
                        "faktor": round(r["ms"] / b["ms"], 3),
                        "hits": r["hits"],
                    }
                )
        groups: dict[str, list[dict[str, Any]]] = {}
        for p in per:
            groups.setdefault(p["type"], []).append(p)
        summary = {
            t: {
                "faktor": round(
                    math.exp(_wmean([(math.log(p["faktor"]), p["hits"]) for p in ps]) or 0), 3
                ),
                "zeichen": "".join(p["char"] for p in ps),
            }
            for t, ps in groups.items()
        }
        did = {
            "baseline": _fjson(baseline),
            "pro_zeichen": sorted(per, key=lambda p: -p["faktor"]),
            "pro_art": summary,
        }

    # Space separat (Daumen, einzig)
    space = None
    if " " in stats and " " in km:
        thumbs = [stats[c] for c, ki in km.items() if ki.finger == "thumb" and c in stats]
        space = {
            "ms": round(stats[" "]["ms"]),
            "type": km[" "].type,
            "rang_langsamste": sorted(stats.values(), key=lambda r: -r["ms"]).index(stats[" "]) + 1,
            "von": len(stats),
            "andere_daumentasten": len(thumbs) - 1,
        }

    return {
        "filter": _fjson(f),
        "zeichen": rows,
        "gleicher_finger": strat("finger"),
        "gleiche_reihe": strat("row"),
        "regression": model_fit,
        "aeren_vergleich": did,
        "space": space,
        "fazit": _conclusion(model_fit, did, space),
    }


def _conclusion(
    fit: dict[str, Any] | None, did: dict[str, Any] | None, space: dict[str, Any] | None
) -> list[str]:
    out = []
    if fit:
        c = fit["koeffizienten_ms"]
        out.append(
            f"Regression über {fit['n']} Buchstaben (R² {fit['r2']}): Bei gleichem Finger und "
            f"gleicher Reihe kostet ein HRM-Tap-Dance {c['td_hrm']:+.0f} ms, ein Layer-Tap-Dance "
            f"{c['td_layer']:+.0f} ms gegenüber einer normalen Taste."
        )
    if did:
        s = did["pro_art"]
        parts = [f"{TYPE_LABEL.get(t, t)} ×{v['faktor']:.2f}" for t, v in sorted(s.items())]
        out.append(
            "Gleicher Buchstabe jetzt vs. vor dem Sweep (Wide-Ära): "
            + ", ".join(parts)
            + ". Werte < 1 = schneller geworden. Der Unterschied zwischen den Arten "
            "ist der Tap-Dance-Effekt ohne Buchstaben-Schwierigkeit."
        )
        if "normal" in s and "td_hrm" in s:
            ratio = s["td_hrm"]["faktor"] / s["normal"]["faktor"]
            out.append(
                f"HRM-Tap-Dance-Buchstaben haben sich relativ zu normalen um "
                f"{(ratio - 1) * 100:+.0f} % entwickelt."
            )
    if space:
        out.append(
            f"Space ({TYPE_LABEL.get(space['type'], space['type'])}) ist mit "
            f"{space['ms']} ms Rang {space['rang_langsamste']} von {space['von']}."
        )
    return out


def default_filters(last_n: int = 1000) -> tuple[Filter, Filter]:
    return Filter(last_n=last_n), Filter(layout=BASELINE_LAYOUT, last_n=last_n)
