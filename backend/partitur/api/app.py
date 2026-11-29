"""FastAPI backend. Serves JSON under /api and the built frontend under /."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Annotated, Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from ..engine.export import ExportError
from ..engine.frequency import OWN, available_profiles, load_freq
from ..engine.keybr import DEFAULT_LAYOUT, Filter, KeybrError
from ..engine.profiles import list_hosts
from ..engine.proposals import STATUSES, ProposalError, normalize_status, set_status
from ..engine.render import render_all
from ..engine.service import (
    export_accepted,
    keybr_store,
    load_model,
    paths,
    proposals_overview,
    run_analysis,
    simulate_proposal,
)
from ..engine.typing import default_filters, heatmap, td_effect, trends, weaknesses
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


def _mix(de: float, en: float, shell: float, own: float) -> dict[str, float]:
    m = {"de": de, "en": en, "shell": shell}
    if own > 0:
        m["own"] = own
    return m


@app.get("/api/analysis")
def analysis(
    host: str = "us-intl", de: float = 40, en: float = 30, shell: float = 30, own: float = 0
) -> dict[str, Any]:
    try:
        return run_analysis(host, _mix(de, en, shell, own))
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


# --------------------------------------------------------------------------- Typing data


def _tfilter(
    layout: str, last: int | None, since: str | None, until: str | None, text_type: list[str] | None
) -> Filter:
    return Filter(
        layout=None if layout == "all" else layout,
        since=since,
        until=until,
        text_types=tuple(text_type or ()),
        last_n=last,
    )


@app.get("/api/typing")
def typing_data(
    layout: str = DEFAULT_LAYOUT,
    last: int | None = 1000,
    since: str | None = None,
    until: str | None = None,
    text_type: Annotated[list[str] | None, Query()] = None,
    bucket: str = "week",
    chars: str = "",
) -> dict[str, Any]:
    """Heatmap, weaknesses, trends and tap-dance effect for a filter."""
    try:
        store = keybr_store()
    except KeybrError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    model = load_model()
    f = _tfilter(layout, last, since, until, text_type)
    _, base = default_filters(last or 1000)
    if bucket not in ("day", "week", "month"):
        raise HTTPException(status_code=422, detail="bucket: day | week | month")
    return {
        "heatmap": heatmap(store, model, f),
        "weaknesses": weaknesses(store, model, f),
        "trends": trends(
            store,
            model,
            Filter(layout=f.layout, since=since, until=until, text_types=f.text_types),
            list(chars),
            bucket,
        ),
        "td_effect": td_effect(store, model, f, base),
    }


# --------------------------------------------------------------------------- Corpus


@app.get("/api/corpus")
def corpus() -> dict[str, Any]:
    profiles = []
    for pid in available_profiles():
        ft = load_freq(pid)
        profiles.append({"id": pid, "name": ft.name, "own": pid == OWN})
    return {"profiles": profiles, "own_available": OWN in available_profiles()}


# --------------------------------------------------------------------------- Proposals


@app.get("/api/proposals")
def proposals(host: str = "us-intl") -> dict[str, Any]:
    return proposals_overview(host)


@app.get("/api/proposals/{pid}")
def proposal(pid: str, host: str = "us-intl") -> dict[str, Any]:
    if not pid.startswith("P-") or "/" in pid:
        raise HTTPException(status_code=422, detail="invalid ID")
    try:
        sim = simulate_proposal(pid, host)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except ProposalError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    from ..engine.proposals import load_state

    st = load_state(paths().proposals).get(pid, {})
    return {**sim, "status": st.get("status", "new")}


class StatusBody(BaseModel):
    status: str


@app.post("/api/proposals/{pid}/status")
def proposal_status(pid: str, body: StatusBody) -> dict[str, Any]:
    if not pid.startswith("P-") or "/" in pid:
        raise HTTPException(status_code=422, detail="invalid ID")
    status = normalize_status(body.status)
    if status not in STATUSES:
        raise HTTPException(status_code=422, detail=f"status: {', '.join(STATUSES)}")
    if not (paths().proposals / f"{pid}.json").exists():
        raise HTTPException(status_code=404, detail=f"Proposal {pid} not found")
    return {"id": pid, **set_status(paths().proposals, pid, status)[pid]}


# --------------------------------------------------------------------------- Export


@app.get("/api/export/preview")
def export_preview(host: str = "us-intl", bump: str | None = None) -> dict[str, Any]:
    try:
        return export_accepted(host, bump, write=False)
    except ExportError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e


class ExportBody(BaseModel):
    bump: str | None = None


@app.post("/api/export")
def export_run(body: ExportBody, host: str = "us-intl") -> dict[str, Any]:
    try:
        return export_accepted(host, body.bump, write=True)
    except ExportError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e


@app.get("/api/export/files")
def export_files() -> list[dict[str, Any]]:
    d = paths().data / "export"
    if not d.is_dir():
        return []
    return [
        {"name": f.name, "size": f.stat().st_size, "mtime": f.stat().st_mtime}
        for f in sorted(d.iterdir(), key=lambda f: f.stat().st_mtime, reverse=True)
        if f.suffix in (".vil", ".md")
    ]


@app.get("/api/export/files/{name}")
def export_file(name: str) -> FileResponse:
    d = (paths().data / "export").resolve()
    f = (d / name).resolve()
    if f.parent != d or f.suffix not in (".vil", ".md") or not f.is_file():
        raise HTTPException(status_code=404, detail="File not found")
    media = "application/json" if f.suffix == ".vil" else "text/markdown; charset=utf-8"
    return FileResponse(f, media_type=media, filename=f.name)


# --------------------------------------------------------------------------- Frontend

STATIC = Path(
    os.environ.get("PARTITUR_STATIC", Path(__file__).resolve().parents[3] / "frontend" / "dist")
)
if STATIC.is_dir():
    app.mount("/assets", StaticFiles(directory=STATIC / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str) -> FileResponse:
        if path == "api" or path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Unknown API path")
        f = STATIC / path
        if path and f.is_file() and STATIC in f.resolve().parents:
            return FileResponse(f)
        return FileResponse(STATIC / "index.html")
