#!/usr/bin/env python3
"""Erzeugt profiles/frequencies/{de,en,shell}.json (Zeichen- und Bigramm-Zähler).

Quellen (Details und Lizenzen in docs/data-sources.md):
- Deutsch/Englisch: feste Artikelliste der Wikipedia (CC BY-SA 4.0), Klartext über die API
- Shell: Befehlsbeispiele aus tldr-pages (CC BY 4.0), pages/common + pages/linux
- Code: ausgewählte Dateien aus CPython v3.12.8 (PSF-2.0)

Gespeichert werden nur aggregierte Zähler, keine Texte. Läuft auf dem Host
(Netzwerk nötig), nicht im Container:

    uv run python scripts/gen_frequencies.py [de] [en] [shell]
"""

from __future__ import annotations

import io
import json
import re
import sys
import tarfile
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "profiles" / "frequencies"
UA = {"User-Agent": "partitur-freqgen/0.1 (lokales Analysewerkzeug)"}
TOP_BIGRAMS = 5000

WIKI_TITLES = {
    "de": [
        "Tastatur",
        "Deutschland",
        "Musik",
        "Linux",
        "Geschichte des Internets",
        "Albert Einstein",
        "Klimawandel",
        "Kaffee",
        "Fußball",
        "Mathematik",
        "Johann Wolfgang von Goethe",
        "Fotografie",
        "Fahrrad",
        "Mond",
        "Jazz",
        "Schach",
        "Python (Programmiersprache)",
        "Elektrizität",
        "Demokratie",
        "Brot",
        "Tee",
        "Paris",
        "Vulkan",
        "Schlaf",
        "Haushund",
        "Rom",
        "Buchdruck",
        "Mount Everest",
        "Olympische Spiele",
        "Telefon",
    ],
    "en": [
        "Computer keyboard",
        "Germany",
        "Music",
        "Linux",
        "History of the Internet",
        "Albert Einstein",
        "Climate change",
        "Coffee",
        "Association football",
        "Mathematics",
        "William Shakespeare",
        "Photography",
        "Bicycle",
        "Moon",
        "Jazz",
        "Chess",
        "Python (programming language)",
        "Electricity",
        "Democracy",
        "Bread",
        "Tea",
        "Paris",
        "Volcano",
        "Sleep",
        "Dog",
        "Rome",
        "Printing press",
        "Mount Everest",
        "Olympic Games",
        "Telephone",
    ],
}

CPYTHON_TAG = "v3.12.8"
CPYTHON_FILES = [
    "Lib/argparse.py",
    "Lib/subprocess.py",
    "Lib/shutil.py",
    "Lib/json/encoder.py",
    "Lib/logging/__init__.py",
    "Lib/pathlib.py",
    "Lib/textwrap.py",
    "Lib/configparser.py",
    "Lib/csv.py",
    "Lib/dataclasses.py",
    ".github/workflows/build.yml",
    ".pre-commit-config.yaml",
    ".readthedocs.yml",
]
TLDR_URL = "https://github.com/tldr-pages/tldr/archive/refs/heads/main.tar.gz"

# Typografische Zeichen auf das, was man tatsächlich tippt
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


def fetch(url: str, retries: int = 6) -> bytes:
    req = urllib.request.Request(url, headers=UA)
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return bytes(r.read())
        except urllib.error.HTTPError as e:
            if e.code not in (429, 503) or attempt == retries - 1:
                raise
            wait = int(e.headers.get("Retry-After") or 0) or 5 * 2**attempt
            print(f"  {e.code}, warte {wait} s …", file=sys.stderr)
            time.sleep(wait)
    raise RuntimeError("unreachable")


def count(texts: list[str]) -> tuple[Counter[str], Counter[str]]:
    chars: Counter[str] = Counter()
    bigrams: Counter[str] = Counter()
    for t in texts:
        chars.update(t)
        bigrams.update(t[i : i + 2] for i in range(len(t) - 1))
    return chars, bigrams


def wiki(lang: str) -> tuple[list[str], list[dict[str, object]]]:
    texts, sources = [], []
    for title in WIKI_TITLES[lang]:
        q = urllib.parse.urlencode(
            {
                "action": "query",
                "prop": "extracts|revisions",
                "rvprop": "ids",
                "explaintext": 1,
                "titles": title,
                "format": "json",
                "formatversion": 2,
                "redirects": 1,
            }
        )
        page = json.loads(fetch(f"https://{lang}.wikipedia.org/w/api.php?{q}"))["query"]["pages"][0]
        text = page["extract"]
        text = re.sub(r"^=+ .* =+$", "", text, flags=re.M)  # Überschriften
        text = re.sub(r"\n{2,}", "\n", text).strip().translate(TYPO)
        texts.append(text + "\n")
        sources.append({"title": page["title"], "revid": page["revisions"][0]["revid"]})
        time.sleep(2)
    return texts, sources


def tldr() -> tuple[list[str], dict[str, object]]:
    data = fetch(TLDR_URL)
    cmds: list[str] = []
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
        for m in tar.getmembers():
            if not m.isfile() or not re.search(r"/pages/(common|linux)/[^/]+\.md$", m.name):
                continue
            f = tar.extractfile(m)
            assert f is not None
            for line in f.read().decode("utf-8").splitlines():
                mm = re.fullmatch(r"`(.+)`", line.strip())
                if mm:
                    # tldr-Schreibweise [-r|--recursive] meint eine der Optionen -> Kurzform
                    cmd = re.sub(r"\[(-[^|\]\s]+)\|--?[^\]\s]+\]", r"\1", mm.group(1))
                    cmd = re.sub(r"\{\{(.*?)\}\}", r"\1", cmd)
                    cmds.append(cmd + "\n")
    return cmds, {
        "repo": "tldr-pages/tldr",
        "ref": "main",
        "commands": len(cmds),
        "license": "CC BY 4.0",
    }


def cpython() -> tuple[list[str], dict[str, object]]:
    texts = []
    for path in CPYTHON_FILES:
        raw = fetch(f"https://raw.githubusercontent.com/python/cpython/{CPYTHON_TAG}/{path}")
        # Einrückung erzeugt der Editor; nur getippte Zeichen zählen
        lines = [ln.strip() for ln in raw.decode("utf-8").splitlines()]
        texts.append("\n".join(ln for ln in lines if ln) + "\n")
    return texts, {
        "repo": "python/cpython",
        "ref": CPYTHON_TAG,
        "files": CPYTHON_FILES,
        "license": "PSF-2.0",
    }


def normalized(c: Counter[str]) -> dict[str, float]:
    total = sum(c.values())
    return {k: v / total for k, v in c.items()}


def write(
    pid: str, name: str, chars: Counter[str], bigrams: Counter[str], sources: object, note: str
) -> None:
    doc = {
        "id": pid,
        "name": name,
        "note": note,
        "sources": sources,
        "total_chars": sum(chars.values()),
        "total_bigrams": sum(bigrams.values()),
        "chars": dict(chars.most_common()),
        "bigrams": dict(bigrams.most_common(TOP_BIGRAMS)),
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{pid}.json").write_text(
        json.dumps(doc, ensure_ascii=False, indent=0) + "\n", encoding="utf-8"
    )
    print(f"{pid}: {doc['total_chars']} Zeichen, {len(chars)} verschiedene")


def main() -> int:
    parts = set(sys.argv[1:]) or {"de", "en", "shell"}
    note_wiki = (
        "Wikipedia-Fließtext, typografische Anführungszeichen/Striche auf ASCII "
        "abgebildet, Zeilenumbruch = Enter"
    )
    for lang, name in (("de", "Deutsch (Wikipedia)"), ("en", "Englisch (Wikipedia)")):
        if lang not in parts:
            continue
        texts, src = wiki(lang)
        c, b = count(texts)
        write(
            lang,
            name,
            c,
            b,
            {"wikipedia": lang, "license": "CC BY-SA 4.0", "articles": src},
            note_wiki,
        )

    if "shell" not in parts:
        return 0
    shell_texts, shell_src = tldr()
    code_texts, code_src = cpython()
    sc, sb = count(shell_texts)
    cc, cb = count(code_texts)
    # Mischung Shell 60 % / Code 40 %, auf eine gemeinsame Zählbasis skaliert
    scale_s = 0.6 / sum(sc.values())
    scale_c = 0.4 / sum(cc.values())
    base = 1_000_000
    chars = Counter({k: round(base * (sc[k] * scale_s + cc[k] * scale_c)) for k in sc | cc})
    sbt, cbt = sum(sb.values()), sum(cb.values())
    bigrams = Counter({k: round(base * (sb[k] * 0.6 / sbt + cb[k] * 0.4 / cbt)) for k in sb | cb})
    write(
        "shell",
        "Shell/Code (tldr-pages 60 %, CPython 40 %)",
        +chars,
        +bigrams,
        {"shell": shell_src, "code": code_src},
        "Zähler auf 1.000.000 Zeichen skaliert; Code ohne Einrückung",
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
