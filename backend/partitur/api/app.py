"""FastAPI-Backend. Liefert JSON unter /api und das gebaute Frontend unter /."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Annotated, Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from ..engine.keybr import DEFAULT_LAYOUT, Filter, KeybrError
from ..engine.profiles import list_hosts
from ..engine.render import render_all
from ..engine.service import keybr_store, load_model, run_analysis
from ..engine.vil import VilError

app = FastAPI(title="Partitur", version="0.1.0")


def _model(host: str) -> Any:
    try:
        return load_model(host)
    except (VilError, FileNotFoundError) as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/hosts")
def hosts() -> list[dict[str, Any]]:
    return list_hosts()


@app.get("/api/layout")
def layout(host: str = "us-intl") -> dict[str, Any]:
    return _model(host).to_json()  # type: ignore[no-any-return]


@app.get("/api/analysis")
def analysis(
    host: str = "us-intl", de: float = 40, en: float = 30, shell: float = 30
) -> dict[str, Any]:
    try:
        return run_analysis(host, {"de": de, "en": en, "shell": shell})
    except (VilError, FileNotFoundError) as e:
        raise HTTPException(status_code=404, detail=str(e)) from e


@app.get("/api/layout/text")
def layout_text(host: str = "us-intl") -> dict[str, str]:
    return {"text": render_all(_model(host))}


def _keybr_filter(
    layout: str, since: str | None, until: str | None, text_type: list[str] | None, last: int | None
) -> Filter:
    return Filter(
        layout=None if layout == "all" else layout,
        since=since,
        until=until,
        text_types=tuple(text_type or ()),
        last_n=last,
    )


@app.get("/api/keybr/summary")
def keybr_summary(
    layout: str = DEFAULT_LAYOUT,
    since: str | None = None,
    until: str | None = None,
    text_type: Annotated[list[str] | None, Query()] = None,
    last: int | None = None,
) -> dict[str, Any]:
    try:
        return keybr_store().summary(_keybr_filter(layout, since, until, text_type, last))
    except KeybrError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e


@app.get("/api/keybr/chars")
def keybr_chars(
    layout: str = DEFAULT_LAYOUT,
    since: str | None = None,
    until: str | None = None,
    text_type: Annotated[list[str] | None, Query()] = None,
    last: int | None = None,
) -> list[dict[str, Any]]:
    try:
        return keybr_store().char_stats(_keybr_filter(layout, since, until, text_type, last))
    except KeybrError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e


# --------------------------------------------------------------------------- Frontend

STATIC = Path(
    os.environ.get("PARTITUR_STATIC", Path(__file__).resolve().parents[3] / "frontend" / "dist")
)
if STATIC.is_dir():
    app.mount("/assets", StaticFiles(directory=STATIC / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str) -> FileResponse:
        f = STATIC / path
        if path and f.is_file() and STATIC in f.resolve().parents:
            return FileResponse(f)
        return FileResponse(STATIC / "index.html")
