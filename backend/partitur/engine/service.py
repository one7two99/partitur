"""Gemeinsamer Einstiegspunkt für CLI und API: Eingaben finden, Modell bauen, cachen."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .keybr import KeybrStore, build_cache
from .model import LayoutModel, build_model
from .profiles import data_dir, load_host, load_keyboard
from .vil import find_input, load_vil

KEYBR_FILE = "typing-data.json"


@dataclass(frozen=True)
class Paths:
    data: Path

    @property
    def input(self) -> Path:
        return self.data / "input"

    @property
    def cache(self) -> Path:
        return self.data / "cache"

    @property
    def keybr_source(self) -> Path:
        return self.input / KEYBR_FILE

    @property
    def keybr_cache(self) -> Path:
        return self.cache / "keybr.sqlite"

    @property
    def analysis(self) -> Path:
        return self.data / "analysis"

    @property
    def proposals(self) -> Path:
        return self.data / "proposals"

    @property
    def corpus(self) -> Path:
        return self.data / "corpus"


def paths() -> Paths:
    return Paths(data_dir())


def load_model(
    host: str = "us-intl", vil_path: Path | None = None, keyboard: str = "ferris_sweep"
) -> LayoutModel:
    p = vil_path or find_input(paths().input)
    return build_model(load_vil(p), load_host(host), load_keyboard(keyboard))


def keybr_store(*, rebuild: bool = False) -> KeybrStore:
    p = paths()
    if p.keybr_source.exists():
        build_cache(p.keybr_source, p.keybr_cache, force=rebuild)
    return KeybrStore(p.keybr_cache)


def keybr_chars_recent(n: int = 1000) -> list[dict[str, object]] | None:
    """Zeichenstatistik der letzten n Matrix-Sessions, falls keybr-Daten vorliegen."""
    from .keybr import Filter, KeybrError

    try:
        return keybr_store().char_stats(Filter(last_n=n))
    except KeybrError:
        return None


_ANALYSIS_CACHE: dict[tuple[object, ...], dict[str, object]] = {}


def run_analysis(
    host: str = "us-intl", mix: dict[str, float] | None = None, vil_path: Path | None = None
) -> dict[str, object]:
    from .analysis import analyze

    p = vil_path or find_input(paths().input)
    kb = paths().keybr_source
    key = (
        host,
        tuple(sorted((mix or {}).items())),
        str(p),
        p.stat().st_mtime,
        kb.stat().st_mtime if kb.exists() else None,
    )
    if key not in _ANALYSIS_CACHE:
        if len(_ANALYSIS_CACHE) > 16:
            _ANALYSIS_CACHE.clear()
        model = load_model(host, p)
        _ANALYSIS_CACHE[key] = analyze(model, mix, keybr_chars_recent())
    return _ANALYSIS_CACHE[key]


# --------------------------------------------------------------------------- Tippdaten


def typing_report(last_n: int = 1000) -> dict[str, object] | None:
    """Heatmap, Schwachstellen und Tap-Dance-Effekt (Sweep-Ära); None ohne keybr-Daten."""
    from .keybr import KeybrError
    from .typing import default_filters, heatmap, td_effect, weaknesses

    try:
        store = keybr_store()
    except KeybrError:
        return None
    model = load_model()
    f, base = default_filters(last_n)
    return {
        "heatmap": heatmap(store, model, f),
        "schwachstellen": weaknesses(store, model, f),
        "td_effekt": td_effect(store, model, f, base),
    }


# --------------------------------------------------------------------------- Bundle


def write_bundle(
    host: str = "us-intl",
    mix: dict[str, float] | None = None,
    vil_path: Path | None = None,
    graph: bool = False,
) -> dict[str, object]:
    """report.json + summary.md nach data/analysis schreiben."""
    import json

    from .analysis import generation_graph
    from .reach import build_graph
    from .summary import build_summary

    model = load_model(host, vil_path)
    report = dict(run_analysis(host, mix, vil_path))
    typing = typing_report()
    if typing:
        report["tippdaten"] = typing
    if graph:
        wanted: set[str] = set()
        for f in report["completeness"].values():  # type: ignore[attr-defined]
            wanted |= {i["char"] for i in f["items"] if "char" in i}
        report["generation_graph"] = generation_graph(build_graph(model, wanted))
    props = proposals_overview(host, mix, simulate_all=False)
    out = paths().analysis
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    (out / "summary.md").write_text(
        build_summary(model, report, typing, props["proposals"]), encoding="utf-8"
    )
    return report


# --------------------------------------------------------------------------- Vorschläge

_SIM_CACHE: dict[tuple[object, ...], dict[str, object]] = {}


def _proposal_file(pid: str) -> Path:
    p = paths().proposals / (pid if pid.endswith(".json") else f"{pid}.json")
    if not p.exists():
        cand = Path(pid)
        if cand.exists():
            return cand
        raise FileNotFoundError(f"Vorschlag {pid} nicht gefunden ({p})")
    return p


def simulate_proposal(
    pid: str, host: str = "us-intl", mix: dict[str, float] | None = None
) -> dict[str, object]:
    from .proposals import load_proposal, simulate

    path = _proposal_file(pid)
    vil = find_input(paths().input)
    key = (
        str(path),
        path.stat().st_mtime,
        str(vil),
        vil.stat().st_mtime,
        host,
        tuple(sorted((mix or {}).items())),
    )
    if key not in _SIM_CACHE:
        if len(_SIM_CACHE) > 32:
            _SIM_CACHE.clear()
        model = load_model(host, vil)
        before = run_analysis(host, mix, vil)
        _SIM_CACHE[key] = simulate(
            model,
            load_proposal(path),
            mix=mix,
            keybr_chars=keybr_chars_recent(),
            before_report=before,
        )
    return _SIM_CACHE[key]


def proposals_overview(
    host: str = "us-intl", mix: dict[str, float] | None = None, simulate_all: bool = True
) -> dict[str, list[dict[str, object]]]:
    from .proposals import list_proposals, load_state

    folder = paths().proposals
    if not folder.exists():
        return {"proposals": [], "errors": []}
    props, errors = list_proposals(folder)
    state = load_state(folder)
    out: list[dict[str, object]] = []
    for p in props:
        st = state.get(p.id, {})
        item: dict[str, object] = {
            "id": p.id,
            "title": p.data["title"],
            "category": p.data["category"],
            "status": st.get("status", "neu"),
            "status_geaendert": st.get("geaendert"),
            "file": p.path.name if p.path else None,
            "mtime": p.path.stat().st_mtime if p.path else None,
        }
        if simulate_all:
            try:
                sim = simulate_proposal(p.id, host, mix)
                mixk = sim["kennzahlen"]["mix"]  # type: ignore[index]
                item["gueltig"] = sim["gueltig"]
                item["summary"] = sim["summary"]
                item["kosten_delta"] = mixk["kosten_pro_zeichen"]["delta"]
            except Exception as e:
                item["fehler"] = str(e)
        out.append(item)
    return {"proposals": out, "errors": errors}  # type: ignore[dict-item]


# --------------------------------------------------------------------------- Export


def accepted_proposals() -> list[object]:
    from .proposals import list_proposals, load_state

    folder = paths().proposals
    if not folder.exists():
        return []
    props, _ = list_proposals(folder)
    state = load_state(folder)
    return [p for p in props if state.get(p.id, {}).get("status") == "angenommen"]


def export_accepted(
    host: str = "us-intl", level: str | None = None, write: bool = True
) -> dict[str, object]:
    from .export import build_export, write_export

    props = accepted_proposals()
    model = load_model(host)
    sims = {p.id: simulate_proposal(p.id, host) for p in props}  # type: ignore[attr-defined]
    res = build_export(model, props, level, sims)  # type: ignore[arg-type]
    if write:
        write_export(res, paths().data / "export")
    return res.to_json()
