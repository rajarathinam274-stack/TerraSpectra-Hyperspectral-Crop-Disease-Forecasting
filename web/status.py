"""Derive project status for the TerraSpectra research console.

Everything exposed here comes from repository artefacts:

* ``config/dataset.yaml`` — experimental design, sensors, acquisition dates,
  pinned SWIR archive identity;
* ``docs/*.md`` — research notes, work logs and validation reports;
* ``tests/`` — static count of test functions;
* ``.github/workflows/`` — CI workflow inventory.

No real-data scientific result is asserted by this module.
"""
from __future__ import annotations

import re
import subprocess
from functools import lru_cache
from pathlib import Path
from typing import Any, Iterable

import yaml

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "config" / "dataset.yaml"
DOCS_DIR = ROOT / "docs"
TESTS_DIR = ROOT / "tests"
DEMO_DIR = ROOT / "demo"
WEB_TESTS_DIR = ROOT / "web" / "tests"
WORKFLOW_DIR = ROOT / ".github" / "workflows"
REPO_URL = (
    "https://github.com/rajarathinam274-stack/"
    "TerraSpectra-Hyperspectral-Crop-Disease-Forecasting"
)
DATASET_DOI = "10.57745/WVP0FJ"

# Day-range phases used to group the roadmap and the documentation reader.
PHASES: list[dict[str, Any]] = [
    {"id": "foundation", "label": "Foundation", "range": (1, 5), "blurb": "Provenance, annotation semantics, HSI ingestion, ROI extraction, EDA."},
    {"id": "modelling", "label": "Modelling", "range": (6, 10), "blurb": "Pot-grouped baselines, nested selection, sensor comparison, early detection."},
    {"id": "rigour", "label": "Scientific rigour", "range": (11, 15), "blurb": "Forecasting audit, guarded inference, robustness, handover."},
    {"id": "real-data", "label": "Real-data validation", "range": (16, 25), "blurb": "Selective SWIR archives, sample audits, cross-date registration, console."},
]


def phase_for_day(day: int | None) -> dict[str, Any]:
    """Return the roadmap phase that owns a day number."""
    if day is None:
        return {"id": "reference", "label": "Reference", "blurb": "Project-wide reference material."}
    for phase in PHASES:
        low, high = phase["range"]
        if low <= day <= high:
            return {key: phase[key] for key in ("id", "label", "blurb")}
    return {"id": "reference", "label": "Reference", "blurb": "Project-wide reference material."}


@lru_cache(maxsize=1)
def load_config() -> dict[str, Any]:
    """Load the dataset configuration that drives the dataset views."""
    with CONFIG_PATH.open(encoding="utf-8") as handle:
        data = yaml.safe_load(handle)
    if not isinstance(data, dict):
        raise ValueError("config/dataset.yaml must contain a mapping")
    return data


def _git(*args: str) -> str | None:
    try:
        result = subprocess.run(
            ["git", *args],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    value = result.stdout.strip()
    return value or None if result.returncode == 0 else None


def count_test_functions() -> int:
    """Count ``def test_`` functions across the suite (static count)."""
    files: Iterable[Path] = list(TESTS_DIR.glob("*.py"))
    files = [*files, *DEMO_DIR.glob("*smoke*.py"), *WEB_TESTS_DIR.glob("*.py")]
    return sum(len(re.findall(r"^def test_", path.read_text(encoding="utf-8"), re.MULTILINE)) for path in files)


def _plain(text: str) -> str:
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"[`*_#]", "", text)
    return re.sub(r"\s+", " ", text).strip()


def _doc_metadata(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    title = next(
        (line.lstrip("#").strip() for line in lines if re.match(r"^#{1,3}\s", line)),
        path.stem.replace("_", " ").title(),
    )
    match = re.search(r"day0*(\d+)", path.stem)
    day = int(match.group(1)) if match else None
    summary = ""
    in_code = False
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("```"):
            in_code = not in_code
            continue
        if in_code or not stripped or stripped.startswith(("#", "|", "---", "**Date", "**Status")):
            continue
        if stripped.startswith(("-", "1.", "2.", "3.", ">", "[![")):
            continue
        summary = _plain(stripped)
        break
    words = len(re.findall(r"\w+", text))
    return {
        "slug": path.stem,
        "title": title,
        "day": day,
        "phase": phase_for_day(day),
        "summary": summary[:260],
        "lines": len(lines),
        "words": words,
        "kind": "work-log" if path.stem.endswith("work_log") else "note",
        "url": f"{REPO_URL}/blob/main/docs/{path.name}",
    }


@lru_cache(maxsize=1)
def docs_index() -> list[dict[str, Any]]:
    """List every research note with derived metadata."""
    docs = [_doc_metadata(path) for path in sorted(DOCS_DIR.glob("*.md"))]
    docs.sort(key=lambda item: (item["day"] is None, item["day"] or 0, item["kind"] == "work-log"))
    return docs


def read_doc(slug: str) -> dict[str, Any] | None:
    """Return one research note by slug, or ``None`` when it does not exist."""
    if not re.fullmatch(r"[A-Za-z0-9_\-]+", slug):
        return None
    path = DOCS_DIR / f"{slug}.md"
    if not path.is_file():
        return None
    metadata = _doc_metadata(path)
    metadata["markdown"] = path.read_text(encoding="utf-8")
    return metadata


@lru_cache(maxsize=1)
def workflow_inventory() -> list[dict[str, Any]]:
    """Inventory CI workflows and their human-readable names."""
    workflows: list[dict[str, Any]] = []
    for path in sorted(WORKFLOW_DIR.glob("*.yml")):
        name = path.stem
        try:
            with path.open(encoding="utf-8") as handle:
                data = yaml.safe_load(handle) or {}
            name = str(data.get("name", name))
        except (yaml.YAMLError, OSError):
            pass
        workflows.append({"file": path.name, "name": name})
    return workflows


def meta() -> dict[str, Any]:
    """Small, frequently changing engineering facts."""
    return {
        "commit": _git("rev-parse", "--short", "HEAD") or "unknown",
        "branch": _git("rev-parse", "--abbrev-ref", "HEAD") or "unknown",
        "committed_at": _git("log", "-1", "--format=%cI"),
        "repo_url": REPO_URL,
        "doi": DATASET_DOI,
        "python_version": (ROOT / ".python-version").read_text(encoding="utf-8").strip(),
        "test_functions": count_test_functions(),
        "workflows": workflow_inventory(),
        "docs_count": len(docs_index()),
        "cases": "tests/ · demo/ · web/tests/",
    }


def design() -> dict[str, Any]:
    """Experimental design facts from the verified configuration."""
    config = load_config()
    design_config = config.get("experimental_design", {})
    pots = int(design_config.get("pot_count", 0))
    per_genotype = int(design_config.get("pots_per_genotype", 0))
    genotypes = [str(item) for item in design_config.get("genotypes", [])]
    infected = int(design_config.get("infected_pots_per_genotype", 0))
    control = int(design_config.get("non_infected_pots_per_genotype", 0))
    return {
        "pot_count": pots,
        "genotypes": genotypes,
        "pots_per_genotype": per_genotype,
        "infected_per_genotype": infected,
        "control_per_genotype": control,
        "plants_per_pot": design_config.get("plants_per_pot"),
        "plants_per_side": design_config.get("plants_per_side"),
        "sides": [
            {"code": code, "meaning": meaning}
            for code, meaning in (design_config.get("side_codes") or {}).items()
        ],
        "grouping_unit": design_config.get("conservative_validation_group", "pot_id"),
        "treatment_unit": design_config.get("treatment_assignment_unit", "pot"),
        "inoculation_date": design_config.get("inoculation_date"),
        "inoculation_status": design_config.get("inoculation_date_status"),
        "folder_pattern": design_config.get("pot_side_pattern"),
        "note": (
            "Treatment was assigned per pot. The console does not infer a pot's "
            "treatment or genotype from its number; only the design totals are shown."
        ),
        # The pot identity grid is intentionally anonymous: the per-pot treatment
        # map is not published in the verified annotation subset used here.
        "pot_ids": [f"{number:02d}" for number in range(1, pots + 1)],
    }


def sensors() -> list[dict[str, Any]]:
    """Sensor profiles with provenance-level acquisition counts."""
    config = load_config()
    profiles = (config.get("hsi") or {}).get("sensor_profiles") or {}
    provenance = {
        "VNIR": {"images": 1175, "leaves": 3326},
        "SWIR": {"images": 1175, "leaves": 3326},
    }
    cards: list[dict[str, Any]] = []
    for modality, profile in profiles.items():
        low, high = profile.get("expected_wavelength_range_nm", [None, None])
        nominal = profile.get("paper_reported_nominal_shape") or []
        reframed = profile.get("paper_reported_reframed_shape") or []
        cards.append(
            {
                "modality": modality,
                "sensor": profile.get("sensor", modality),
                "bands": profile.get("expected_bands"),
                "wavelength_nm": [low, high],
                "nominal_shape": nominal,
                "reframed_shape": reframed,
                "axis_note": profile.get("paper_reported_reframed_shape_axis_order"),
                "images": provenance.get(modality, {}).get("images"),
                "leaves": provenance.get(modality, {}).get("leaves"),
                "verified_in_repo": modality == "SWIR",
                "verification_note": (
                    "Two 14_G SWIR samples inspected at 19 and 20 DPI."
                    if modality == "SWIR"
                    else "No VNIR archive has been downloaded or inspected in this repository."
                ),
            }
        )
    overlap = sorted(
        {
            profile.get("expected_wavelength_range_nm", [0, 0])[1]
            for profile in profiles.values()
        }
    )
    return cards


def timeline() -> dict[str, Any]:
    """Acquisition calendar reconciled against days post-inoculation."""
    config = load_config()
    design_config = config.get("experimental_design", {})
    mapping = design_config.get("acquisition_date_to_dpi") or {}
    dates = [
        {
            "date": str(date),
            "iso": f"{str(date)[0:4]}-{str(date)[4:6]}-{str(date)[6:8]}",
            "dpi": int(dpi),
        }
        for date, dpi in sorted(mapping.items(), key=lambda item: str(item[0]))
    ]
    no_acquisition_dpi = [int(item) for item in design_config.get("no_acquisition_dpi", [])]
    no_acquisition_dates = [str(item) for item in design_config.get("no_acquisition_dates", [])]
    # Candidate days 0..20 that were never acquired.
    start, end = min(item["dpi"] for item in dates), max(item["dpi"] for item in dates)
    return {
        "dates": dates,
        "count": len(dates),
        "no_acquisition_dpi": sorted(no_acquisition_dpi),
        "no_acquisition_dates": sorted(no_acquisition_dates),
        "dpi_window": [start, end],
        "inoculation_date": design_config.get("inoculation_date"),
        "inoculation_status": design_config.get("inoculation_date_status"),
        "source": "docs/day19_acquisition_timetable.md",
    }


def archives() -> list[dict[str, Any]]:
    """Pinned SWIR archives with verification outcomes recorded in the notes."""
    config = load_config()
    hsi = config.get("hsi") or {}
    verified = {
        "20210401.zip": {
            "dpi": 20,
            "sha256": "5688cf1fb4300ba2b24fe933b93e6ac9de6a917accdbee00d7772227b798ec0d",
            "sample": "20210401/14_G",
            "sample_bytes": None,
            "artifact_bytes": None,
            "verified": True,
            "run_url": f"{REPO_URL}/actions/runs/46906490791",
            "note": "Header, binary, reconstructed JPG and three leaf-coordinate CSVs extracted.",
        },
        "20210331.zip": {
            "dpi": 19,
            "sha256": "71711957f0231be99ca05459ffec98f34f8ea13517fe7bcbcce87a5780a38e08",
            "sample": "20210331/14_G",
            "sample_bytes": 70914237,
            "artifact_bytes": 52285934,
            "verified": True,
            "run_url": f"{REPO_URL}/actions/runs/46903258866",
            "note": "36 of 36 observed pot/side cells reconciled, 102 leaf CSVs, zero discrepancies.",
        },
    }
    primary = hsi.get("selected_archive_inventory") or {}
    extra = hsi.get("additional_reconnaissance_archives") or {}
    entries: list[dict[str, Any]] = []
    candidates: list[dict[str, Any]] = []
    if primary:
        candidates.append(primary)
    for value in extra.values():
        if isinstance(value, dict):
            candidates.append(value)
    for item in candidates:
        filename = str(item.get("filename", ""))
        facts = verified.get(filename, {})
        entries.append(
            {
                "filename": filename,
                "file_id": item.get("file_id"),
                "directory": item.get("directory_label"),
                "bytes": item.get("filesize"),
                "md5": item.get("md5"),
                "sha256": facts.get("sha256"),
                "date": str(item.get("date_folder", filename.removesuffix(".zip"))),
                "dpi": facts.get("dpi"),
                "sample": facts.get("sample") or (item.get("sample") or {}).get("sample_id"),
                "sample_bytes": facts.get("sample_bytes"),
                "artifact_bytes": facts.get("artifact_bytes"),
                "verified": bool(facts.get("verified")),
                "run_url": facts.get("run_url"),
                "note": facts.get("note", item.get("rationale", "")),
            }
        )
    entries.sort(key=lambda item: item["date"], reverse=True)
    return entries


def citation() -> dict[str, Any]:
    return {
        "dataset_doi": DATASET_DOI,
        "dataset_doi_url": f"https://doi.org/{DATASET_DOI}",
        "paper": (
            "Latchoumane et al., “Early detection of Zymoseptoria tritici infection on "
            "wheat leaves using hyperspectral imaging data”, Data in Brief 59 (2025), 111404."
        ),
        "paper_url": "https://doi.org/10.1016/j.dib.2025.111404",
        "license": "Etalab Open License 2.0 (dataset); research code in this repository.",
        "pathogen": "Zymoseptoria tritici",
        "crop": "Durum wheat (Triticum turgidum)",
        "environment": "Controlled growth chamber — not a field trial.",
    }
