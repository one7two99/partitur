"""keybr export (``typing-data.json``): parser, filters and SQLite cache.

The raw file (~29 MB) is read once, sorted by ``timeStamp`` and stored in
``<data>/cache/keybr.sqlite``. A fingerprint (size + mtime + parser version)
decides whether the cache is rebuilt.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterable, Iterator
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

PARSER_VERSION = 1
DEFAULT_LAYOUT = "en-colemak-dh-matrix"
REQUIRED = ("layout", "timeStamp", "length", "time", "errors", "speed", "histogram")


class KeybrError(ValueError):
    pass


@dataclass(frozen=True)
class HistEntry:
    code_point: int
    hits: int
    misses: int
    time_to_type: float


@dataclass(frozen=True)
class Session:
    timestamp: datetime
    layout: str
    text_type: str
    length: int
    time_ms: int
    errors: int
    speed_cpm: float
    histogram: tuple[HistEntry, ...]

    @property
    def wpm(self) -> float:
        return self.speed_cpm / 5


def _ts(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def parse_sessions(data: Any) -> list[Session]:
    """Parses the JSON array and sorts it chronologically (the file is unsorted)."""
    if not isinstance(data, list):
        raise KeybrError("keybr export: JSON array of sessions expected")
    out: list[Session] = []
    for i, s in enumerate(data):
        if not isinstance(s, dict):
            raise KeybrError(f"Session {i}: object expected")
        missing = [k for k in REQUIRED if k not in s]
        if missing:
            raise KeybrError(f"Session {i}: required field(s) missing: {', '.join(missing)}")
        try:
            hist = tuple(
                HistEntry(
                    int(h["codePoint"]),
                    int(h["hitCount"]),
                    int(h["missCount"]),
                    float(h["timeToType"]),
                )
                for h in s["histogram"]
            )
            out.append(
                Session(
                    timestamp=_ts(s["timeStamp"]),
                    layout=str(s["layout"]),
                    text_type=str(s.get("textType", "unknown")),
                    length=int(s["length"]),
                    time_ms=int(s["time"]),
                    errors=int(s["errors"]),
                    speed_cpm=float(s["speed"]),
                    histogram=hist,
                )
            )
        except (KeyError, TypeError, ValueError) as e:
            raise KeybrError(f"Session {i}: invalid value ({e})") from e
    out.sort(key=lambda x: x.timestamp)
    return out


def load_sessions(path: Path) -> list[Session]:
    try:
        with path.open(encoding="utf-8") as f:
            data = json.load(f)
    except OSError as e:
        raise KeybrError(f"{path}: not readable ({e})") from e
    except json.JSONDecodeError as e:
        raise KeybrError(f"{path}: not valid JSON ({e})") from e
    return parse_sessions(data)


# --------------------------------------------------------------------------- Cache

SCHEMA = """
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE sessions (
    id INTEGER PRIMARY KEY,            -- chronological order
    ts TEXT NOT NULL, layout TEXT NOT NULL, text_type TEXT NOT NULL,
    length INTEGER NOT NULL, time_ms INTEGER NOT NULL, errors INTEGER NOT NULL,
    speed_cpm REAL NOT NULL
);
CREATE TABLE hist (
    session_id INTEGER NOT NULL REFERENCES sessions(id),
    code_point INTEGER NOT NULL, hits INTEGER NOT NULL, misses INTEGER NOT NULL,
    time_to_type REAL NOT NULL
);
CREATE INDEX sessions_layout_ts ON sessions(layout, ts);
CREATE INDEX hist_session ON hist(session_id);
"""


def _fingerprint(path: Path) -> str:
    st = path.stat()
    return f"v{PARSER_VERSION}:{path.name}:{st.st_size}:{int(st.st_mtime)}"


def build_cache(source: Path, cache: Path, *, force: bool = False) -> bool:
    """Builds the cache if needed. Returns True if it was rebuilt."""
    fp = _fingerprint(source)
    if cache.exists() and not force:
        try:
            with closing(sqlite3.connect(cache)) as con:
                row = con.execute("SELECT value FROM meta WHERE key='fingerprint'").fetchone()
            if row and row[0] == fp:
                return False
        except sqlite3.DatabaseError:
            pass
    sessions = load_sessions(source)
    cache.parent.mkdir(parents=True, exist_ok=True)
    tmp = cache.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    with closing(sqlite3.connect(tmp)) as con:
        con.executescript(SCHEMA)
        con.executemany(
            "INSERT INTO sessions VALUES (?,?,?,?,?,?,?,?)",
            (
                (
                    i,
                    s.timestamp.isoformat(),
                    s.layout,
                    s.text_type,
                    s.length,
                    s.time_ms,
                    s.errors,
                    s.speed_cpm,
                )
                for i, s in enumerate(sessions)
            ),
        )
        con.executemany(
            "INSERT INTO hist VALUES (?,?,?,?,?)",
            (
                (i, h.code_point, h.hits, h.misses, h.time_to_type)
                for i, s in enumerate(sessions)
                for h in s.histogram
            ),
        )
        con.execute("INSERT INTO meta VALUES ('fingerprint', ?)", (fp,))
        con.execute("INSERT INTO meta VALUES ('source', ?)", (source.name,))
        con.execute("INSERT INTO meta VALUES ('built', ?)", (datetime.now(UTC).isoformat(),))
        con.commit()
    tmp.replace(cache)
    return True


@dataclass(frozen=True)
class Filter:
    layout: str | None = DEFAULT_LAYOUT  # None = all layouts
    since: str | None = None  # ISO date, inclusive
    until: str | None = None  # ISO date, exclusive
    text_types: tuple[str, ...] = ()  # empty = all
    last_n: int | None = None  # only the last N sessions (after the other filters)

    def where(self) -> tuple[str, list[Any]]:
        clauses: list[str] = []
        args: list[Any] = []
        if self.layout:
            clauses.append("layout = ?")
            args.append(self.layout)
        if self.since:
            clauses.append("ts >= ?")
            args.append(self.since)
        if self.until:
            clauses.append("ts < ?")
            args.append(self.until)
        if self.text_types:
            clauses.append(f"text_type IN ({','.join('?' * len(self.text_types))})")
            args.extend(self.text_types)
        return (" WHERE " + " AND ".join(clauses)) if clauses else "", args


class KeybrStore:
    def __init__(self, cache: Path):
        if not cache.exists():
            raise KeybrError(f"keybr cache {cache} missing – run 'partitur keybr-import' first")
        self.cache = cache

    def _con(self) -> sqlite3.Connection:
        con = sqlite3.connect(f"file:{self.cache}?mode=ro", uri=True)
        con.row_factory = sqlite3.Row
        return con

    def _session_ids_sql(self, f: Filter) -> tuple[str, list[Any]]:
        where, args = f.where()
        sql = f"SELECT id FROM sessions{where} ORDER BY ts"
        if f.last_n:
            sql = f"SELECT id FROM (SELECT id, ts FROM sessions{where} ORDER BY ts DESC LIMIT ?)"
            args = [*args, f.last_n]
        return sql, args

    def summary(self, f: Filter | None = None) -> dict[str, Any]:
        f = f or Filter()
        with closing(self._con()) as con:
            total = con.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
            layouts = [
                dict(r)
                for r in con.execute(
                    "SELECT layout, COUNT(*) AS sessions, MIN(ts) AS first, MAX(ts) AS last "
                    "FROM sessions GROUP BY layout ORDER BY sessions DESC"
                )
            ]
            text_types = [
                dict(r)
                for r in con.execute(
                    "SELECT text_type, COUNT(*) AS sessions FROM sessions GROUP BY text_type "
                    "ORDER BY sessions DESC"
                )
            ]
            ids_sql, args = self._session_ids_sql(f)
            row = con.execute(
                f"SELECT COUNT(*) AS n, MIN(ts) AS first, MAX(ts) AS last, "
                f"AVG(speed_cpm) AS cpm, SUM(errors) AS errors, SUM(length) AS chars "
                f"FROM sessions WHERE id IN ({ids_sql})",
                args,
            ).fetchone()
            meta = {r["key"]: r["value"] for r in con.execute("SELECT key, value FROM meta")}
        return {
            "total_sessions": total,
            "layouts": layouts,
            "text_types": text_types,
            "filter": f.__dict__ | {"text_types": list(f.text_types)},
            "filtered": {
                "sessions": row["n"],
                "first": row["first"],
                "last": row["last"],
                "avg_cpm": row["cpm"],
                "avg_wpm": (row["cpm"] or 0) / 5,
                "chars": row["chars"],
                "errors": row["errors"],
            },
            "cache": meta,
        }

    def char_stats(self, f: Filter | None = None) -> list[dict[str, Any]]:
        """Per character: hits, misses, mean ms (weighted by hits)."""
        f = f or Filter()
        ids_sql, args = self._session_ids_sql(f)
        with closing(self._con()) as con:
            rows = con.execute(
                f"SELECT code_point, SUM(hits) AS hits, SUM(misses) AS misses, "
                f"SUM(time_to_type * hits) / NULLIF(SUM(hits), 0) AS ms, "
                f"COUNT(DISTINCT session_id) AS sessions "
                f"FROM hist WHERE session_id IN ({ids_sql}) GROUP BY code_point "
                f"ORDER BY code_point",
                args,
            ).fetchall()
        out = []
        for r in rows:
            hits, misses = r["hits"], r["misses"]
            out.append(
                {
                    "char": chr(r["code_point"]),
                    "code_point": r["code_point"],
                    "hits": hits,
                    "misses": misses,
                    "error_rate": misses / (hits + misses) if hits + misses else 0,
                    "ms": r["ms"],
                    "sessions": r["sessions"],
                }
            )
        return out

    def sessions(self, f: Filter | None = None) -> Iterator[dict[str, Any]]:
        f = f or Filter()
        ids_sql, args = self._session_ids_sql(f)
        with closing(self._con()) as con:
            for r in con.execute(
                f"SELECT * FROM sessions WHERE id IN ({ids_sql}) ORDER BY ts", args
            ):
                yield dict(r)


def layout_switches(sessions: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Points in time where the dominant layout changes (markers for the time axis)."""
    out: list[dict[str, Any]] = []
    first_seen: dict[str, str] = {}
    for s in sessions:
        first_seen.setdefault(s["layout"], s["ts"])
    for layout, ts in sorted(first_seen.items(), key=lambda kv: kv[1]):
        out.append({"layout": layout, "first": ts})
    return out
