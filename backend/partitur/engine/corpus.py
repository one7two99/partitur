"""Eigene Korpora (Opt-in): Texte und Shell-History -> aggregierte Zeichen-/Bigramm-Zähler.

Datenschutz: Es werden ausschließlich Zähler gespeichert (``<data>/cache/corpus_own.json``),
nie Rohzeilen. Der Import läuft nur auf ausdrücklichen Aufruf (``partitur corpus-import``).
"""

from __future__ import annotations

import json
import re
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

TYPO = str.maketrans(
    {
        "„": '"',
        "“": '"',
        "”": '"',
        "«": '"',
        "»": '"',
        "‚": "'",
        "‘": "'",
        "’": "'",
        "–": "-",
        "—": "-",
        "−": "-",
        "\u00a0": " ",
        "\u202f": " ",
        "\u2009": " ",
        "…": "...",
    }
)
TOP_BIGRAMS = 5000
OWN_FILE = "corpus_own.json"


def _count(texts: list[str]) -> tuple[Counter[str], Counter[str]]:
    chars: Counter[str] = Counter()
    bigrams: Counter[str] = Counter()
    for t in texts:
        chars.update(t)
        bigrams.update(t[i : i + 2] for i in range(len(t) - 1))
    return chars, bigrams


def parse_shell_history(text: str) -> list[str]:
    """Befehle aus fish-, zsh- (extended) oder bash-History; jeder Befehl endet mit Enter."""
    lines = text.splitlines()
    if any(ln.startswith("- cmd: ") for ln in lines[:50]):  # fish
        cmds = []
        for ln in lines:
            if ln.startswith("- cmd: "):
                c = ln[7:].replace("\\n", "\n").replace("\\\\", "\\")
                cmds.append(c)
        return [c + "\n" for c in cmds]
    out = []
    for ln in lines:
        m = re.match(r"^: \d+:\d+;(.*)$", ln)  # zsh extended history
        cmd = m.group(1) if m else ln
        if cmd.strip() and not re.fullmatch(r"#\d+", cmd.strip()):  # bash-Zeitstempel
            out.append(cmd + "\n")
    return out


def import_corpus(corpus_dir: Path, cache_dir: Path) -> dict[str, Any]:
    """Liest corpus_dir/*.txt und corpus_dir/shell_history, schreibt nur Zähler."""
    texts: list[str] = []
    sources: dict[str, Any] = {"texte": 0, "shell_befehle": 0}
    for p in sorted(corpus_dir.glob("*.txt")):
        t = p.read_text(encoding="utf-8", errors="replace").translate(TYPO)
        texts.append(re.sub(r"\n{2,}", "\n", t))
        sources["texte"] += 1
    shell: list[str] = []
    hist = corpus_dir / "shell_history"
    if hist.exists():
        shell = parse_shell_history(hist.read_text(encoding="utf-8", errors="replace"))
        sources["shell_befehle"] = len(shell)
    if not texts and not shell:
        raise FileNotFoundError(f"Keine Korpus-Dateien in {corpus_dir} (*.txt, shell_history)")
    chars, bigrams = _count(texts + shell)
    doc = {
        "id": "own",
        "name": "Eigene Texte/Shell",
        "note": "Nur aggregierte Zähler, keine Rohdaten.",
        "sources": sources | {"erstellt": datetime.now(UTC).isoformat(timespec="seconds")},
        "total_chars": sum(chars.values()),
        "total_bigrams": sum(bigrams.values()),
        "chars": dict(chars.most_common()),
        "bigrams": dict(bigrams.most_common(TOP_BIGRAMS)),
    }
    cache_dir.mkdir(parents=True, exist_ok=True)
    (cache_dir / OWN_FILE).write_text(json.dumps(doc, ensure_ascii=False) + "\n", encoding="utf-8")
    return {"zeichen": doc["total_chars"], **sources}
