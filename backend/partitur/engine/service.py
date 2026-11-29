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
