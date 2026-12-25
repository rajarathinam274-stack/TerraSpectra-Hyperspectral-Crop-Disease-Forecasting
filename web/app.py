"""TerraSpectra research console — FastAPI application.

Run locally::

    python -m uvicorn web.app:app --host 0.0.0.0 --port 8000

The console presents repository-derived project status, the SWIR registration
evidence, the research notes and the guarded inference contract. It never
trains a model, never fabricates a real-data metric and never forecasts.
"""
from __future__ import annotations

import sys
import tempfile
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from . import __version__, content, status
from .synthetic import SCENARIOS, write_fixtures

ROOT = status.ROOT
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from predict import PredictionValidationError, run_inference  # noqa: E402

STATIC_DIR = Path(__file__).resolve().parent / "static"
MAX_UPLOAD_BYTES = 25 * 1024 * 1024
PREVIEW_ROWS = 40
DOWNLOAD_TTL_SECONDS = 3600
_DOWNLOADS: dict[str, tuple[float, bytes]] = {}

app = FastAPI(
    title="TerraSpectra research console",
    version=__version__,
    description=(
        "Presentation and guarded-inference layer for the TerraSpectra wheat "
        "Septoria hyperspectral research scaffold. No real-data model result "
        "is claimed."
    ),
    docs_url=None,
    redoc_url=None,
    openapi_url="/api/openapi.json",
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _clean(value: Any) -> Any:
    """Make a pandas/numpy value JSON-safe."""
    if value is None:
        return None
    if isinstance(value, float) and pd.isna(value):
        return None
    if hasattr(value, "item"):
        try:
            value = value.item()
        except (ValueError, AttributeError):
            pass
    if isinstance(value, float) and pd.isna(value):
        return None
    return value


def _frame_payload(frame: pd.DataFrame, limit: int = PREVIEW_ROWS) -> dict[str, Any]:
    preview = frame.head(limit)
    rows = [
        {str(column): _clean(value) for column, value in record.items()}
        for record in preview.to_dict(orient="records")
    ]
    probability_columns = [str(column) for column in frame.columns if str(column).startswith("probability_")]
    return {
        "columns": [str(column) for column in frame.columns],
        "rows": rows,
        "row_count": int(len(frame)),
        "truncated": bool(len(frame) > limit),
        "probability_columns": [
            {"column": column, "label": column.removeprefix("probability_").replace("_", " ")}
            for column in probability_columns
        ],
    }


def _store_csv(frame: pd.DataFrame) -> str:
    now = time.monotonic()
    for token in [key for key, (created, _) in _DOWNLOADS.items() if now - created > DOWNLOAD_TTL_SECONDS]:
        _DOWNLOADS.pop(token, None)
    while len(_DOWNLOADS) >= 64:
        _DOWNLOADS.pop(next(iter(_DOWNLOADS)))
    token = uuid.uuid4().hex
    _DOWNLOADS[token] = (now, frame.to_csv(index=False).encode("utf-8"))
    return token


def _run_guard(input_path: Path, model_path: Path, date_column: str) -> tuple[dict[str, Any], pd.DataFrame | None]:
    output_path = input_path.parent / "predictions.csv"
    try:
        summary = run_inference(input_path, model_path, output_path, date_column=date_column)
    except PredictionValidationError as exc:
        return {"status": "blocked", "error": str(exc), "summary": None}, None
    frame = pd.read_csv(output_path, encoding="utf-8-sig")
    return {"status": "ok", "error": None, "summary": summary}, frame


def _inference_payload(
    outcome: dict[str, Any],
    frame: pd.DataFrame | None,
    *,
    source: str,
    scenario: dict[str, Any] | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "status": outcome["status"],
        "source": source,
        "error": outcome["error"],
        "summary": outcome["summary"],
        "scenario": scenario,
        "synthetic": source == "synthetic-demo",
        "interpretation": (outcome["summary"] or {}).get("interpretation"),
    }
    if frame is not None:
        payload.update(_frame_payload(frame))
        payload["download_token"] = _store_csv(frame)
    return payload


# ---------------------------------------------------------------------------
# Status API
# ---------------------------------------------------------------------------


def _roadmap() -> list[dict[str, Any]]:
    docs = status.docs_index()
    by_day: dict[int, list[dict[str, Any]]] = {}
    for doc in docs:
        if doc["day"] is not None:
            by_day.setdefault(doc["day"], []).append(doc)

    roadmap: list[dict[str, Any]] = []
    for day in range(1, 23):
        candidates = by_day.get(day, [])
        primary = next((doc for doc in candidates if doc["kind"] != "work-log"), None)
        if primary is None and candidates:
            primary = candidates[0]
        override = content.ROADMAP_NOTES.get(day, {})
        if day == 22 and primary is None:
            primary = {
                "slug": "day22_web_console",
                "title": "Day 22 — Research console and hosted UI",
                "summary": "Single hosted surface for status, evidence, dataset design, registration lab, guarded inference and notes.",
            }
        if primary is None:
            continue
        phase = status.phase_for_day(day)
        state = override.get("status", "complete" if candidates else "active")
        roadmap.append(
            {
                "day": day,
                "title": primary["title"],
                "slug": primary["slug"],
                "summary": override.get("note") or primary.get("summary", ""),
                "phase": phase,
                "status": state,
                "notes": [doc["slug"] for doc in candidates],
            }
        )
    return roadmap


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "service": "terraspectra-console",
        "version": __version__,
        "commit": status.meta()["commit"],
    }


@app.get("/api/overview")
def overview() -> dict[str, Any]:
    meta = status.meta()
    gates = content.GATES
    summary = {
        key: sum(1 for gate in gates if gate["status"] == key)
        for key in ("verified", "open", "blocked")
    }
    summary["total"] = len(gates)

    archives = status.archives()
    verified_archives = sum(1 for archive in archives if archive["verified"])
    timeline = status.timeline()

    kpis = [
        {"value": f"{timeline['count']}", "label": "acquisition dates", "detail": "−1 → 20 DPI"},
        {"value": f"{status.design()['pot_count']}", "label": "pots", "detail": f"{status.design()['pots_per_genotype']} per genotype"},
        {
            "value": f"{sum(sensor['bands'] or 0 for sensor in status.sensors())}",
            "label": "spectral bands",
            "detail": "216 VNIR + 256 SWIR",
        },
        {"value": "0", "label": "real-data metrics", "detail": "none claimed"},
        {"value": f"{meta['test_functions']}", "label": "test functions", "detail": "synthetic contracts"},
    ]

    return {
        "meta": {
            **meta,
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "version": __version__,
        },
        "project": {
            "name": "TerraSpectra",
            "tagline": "Hyperspectral wheat Septoria research console",
            "headline": "Reading Septoria before the symptoms show.",
            "subhead": (
                "A research scaffold that audits a public hyperspectral wheat dataset end to end — "
                "provenance, annotation semantics, ENVI structure, ROI registration and a guarded "
                "inference contract — and states plainly which scientific claims are still blocked."
            ),
            "status_label": "Scaffold complete · scientific gates open",
            "scope": "Controlled growth chamber · Zymoseptoria tritici · HySpex VNIR-1800 + SWIR-384",
            "citation": status.citation(),
        },
        "kpis": kpis,
        "gates": gates,
        "gate_summary": summary,
        "claims": content.CLAIMS,
        "design": status.design(),
        "sensors": status.sensors(),
        "timeline": timeline,
        "archives": archives,
        "archive_summary": {"total": len(archives), "verified": verified_archives},
        "cube": content.CUBE,
        "roi": content.ROI_SWEEP,
        "roadmap": _roadmap(),
        "boundaries": content.BOUNDARIES,
        "evidence_runs": content.EVIDENCE_RUNS,
        "inference": {
            "scenarios": SCENARIOS,
            "date_column": "date_folder_yyyymmdd_candidate",
            "group_column": "pot_id_candidate",
            "contract": [
                "One row per independent pot — aggregate sides and leaves first.",
                "Every spectral feature named in the bundle must be present.",
                "One acquisition date, identical to the model's training date.",
                "Biological group ids must be present, non-blank and unique.",
                "Reserved prediction columns and the target column are rejected.",
                "Rows with no usable spectral values are rejected.",
                "Preprocessing is never refitted during inference.",
                "Every output carries its target semantics and scope.",
            ],
            "synthetic_banner": (
                "The demo bundle is a logistic regression fitted on generated spectra. "
                "It exists to exercise the guard rails, not to demonstrate biology."
            ),
        },
    }


@app.get("/api/docs")
def docs() -> dict[str, Any]:
    return {"docs": status.docs_index()}


@app.get("/api/docs/{slug}")
def doc(slug: str) -> dict[str, Any]:
    record = status.read_doc(slug)
    if record is None:
        raise HTTPException(status_code=404, detail=f"Unknown note: {slug}")
    return record


# ---------------------------------------------------------------------------
# Inference API
# ---------------------------------------------------------------------------


@app.get("/api/inference/demo")
def inference_demo(scenario: str = Query("valid")) -> dict[str, Any]:
    definition = next((item for item in SCENARIOS if item["id"] == scenario), None)
    if definition is None:
        raise HTTPException(status_code=404, detail=f"Unknown scenario: {scenario}")

    with tempfile.TemporaryDirectory(prefix="terraspectra-console-") as temp_dir:
        directory = Path(temp_dir)
        model_path, input_path = write_fixtures(directory, scenario)
        outcome, frame = _run_guard(
            input_path, model_path, "date_folder_yyyymmdd_candidate"
        )
        payload = _inference_payload(
            outcome, frame, source="synthetic-demo", scenario=definition
        )
    payload["synthetic_notice"] = (
        "Synthetic fixture: generated spectra, generated labels. No biological result."
    )
    return payload


@app.post("/api/inference/run")
async def inference_run(
    csv: UploadFile = File(...),
    model: UploadFile = File(...),
    date_column: str = Form("date_folder_yyyymmdd_candidate"),
) -> JSONResponse:
    for upload, suffix, label in ((csv, ".csv", "CSV"), (model, ".joblib", "model bundle")):
        if not (upload.filename or "").lower().endswith(suffix):
            raise HTTPException(
                status_code=400,
                detail=f"Expected a {suffix} {label}, received {upload.filename!r}.",
            )

    csv_bytes = await csv.read()
    model_bytes = await model.read()
    for payload, label in ((csv_bytes, "CSV"), (model_bytes, "model bundle")):
        if len(payload) > MAX_UPLOAD_BYTES:
            raise HTTPException(
                status_code=413,
                detail=f"{label} exceeds the {MAX_UPLOAD_BYTES // (1024 * 1024)} MB console limit.",
            )

    with tempfile.TemporaryDirectory(prefix="terraspectra-console-") as temp_dir:
        directory = Path(temp_dir)
        input_path = directory / "input.csv"
        model_path = directory / "model.joblib"
        input_path.write_bytes(csv_bytes)
        model_path.write_bytes(model_bytes)
        outcome, frame = _run_guard(input_path, model_path, date_column.strip() or "date_folder_yyyymmdd_candidate")
        payload = _inference_payload(outcome, frame, source="upload")
    payload["synthetic_notice"] = (
        "Uploaded artefacts are used as-is. Joblib deserialisation can execute code: "
        "only load bundles produced by this project or another trusted source."
    )
    return JSONResponse(payload)


@app.get("/api/inference/download/{token}")
def inference_download(token: str) -> Response:
    record = _DOWNLOADS.get(token)
    if record is None:
        raise HTTPException(status_code=404, detail="Prediction export expired or unknown.")
    created, data = record
    if time.monotonic() - created > DOWNLOAD_TTL_SECONDS:
        _DOWNLOADS.pop(token, None)
        raise HTTPException(status_code=410, detail="Prediction export expired.")
    return Response(
        content=data,
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="terraspectra_predictions.csv"'},
    )


# ---------------------------------------------------------------------------
# Static console
# ---------------------------------------------------------------------------

app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="console")
