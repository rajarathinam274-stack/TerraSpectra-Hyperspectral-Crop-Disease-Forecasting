"""Curated, evidence-backed content for the TerraSpectra research console.

Every statement here is sourced from a repository note or a CI run. When a
value is sample-level only or provisional, the accompanying ``caveat`` field
says so; the console renders those caveats next to the value.
"""
from __future__ import annotations

from typing import Any
from urllib.parse import urlsplit

from .status import REPO_URL

# ---------------------------------------------------------------------------
# Evidence gates
# ---------------------------------------------------------------------------
# status: "verified" (reproduced and recorded), "open" (in progress / not yet
# evidenced), "blocked" (cannot proceed until another gate closes).

GATES: list[dict[str, Any]] = [
    {
        "id": "annotations-acquired",
        "title": "Annotation CSVs acquired and checksum-verified",
        "area": "Dataset",
        "status": "verified",
        "summary": "The three version-1 annotation tables were downloaded and matched against both Dataverse-advertised and publisher-pinned MD5 values.",
        "detail": "Data_description.csv, VNIR_data.csv and SWIR_data.csv are pinned in config/dataset.yaml. The downloader records file inventory, checksum method and SHA-256 hashes.",
        "evidence": [
            {"label": "docs/day17_metadata_acquisition.md", "href": "#docs/day17_metadata_acquisition", "kind": "note"},
            {"label": "docs/day2_annotation_semantics.md", "href": "#docs/day2_annotation_semantics", "kind": "note"},
            {"label": "config/dataset.yaml", "href": f"{REPO_URL}/blob/main/config/dataset.yaml", "kind": "code"},
        ],
        "caveat": "Checksum match proves byte integrity, not semantic interpretation.",
    },
    {
        "id": "annotation-schema",
        "title": "Annotation schema and pot/side/leaf inventory",
        "area": "Dataset",
        "status": "verified",
        "summary": "279 unique pot-side-leaf keys over 48 pots, with 12 inoculated and 12 control pots per genotype; D and G side codes confirmed.",
        "detail": "The tables are semicolon-delimited CP1252 files with header rows and footnotes, parsed by a dataset-specific parser. Leading-zero pot IDs are preserved as strings.",
        "evidence": [
            {"label": "docs/day2_annotation_semantics.md", "href": "#docs/day2_annotation_semantics", "kind": "note"},
            {"label": "tests/test_dataset_csv_parsing.py", "href": f"{REPO_URL}/blob/main/tests/test_dataset_csv_parsing.py", "kind": "code"},
        ],
        "caveat": "The static treatment column is not a date-specific symptom label.",
    },
    {
        "id": "date-dpi",
        "title": "Calendar date → DPI timetable reconciled",
        "area": "Design",
        "status": "verified",
        "summary": "18 acquisition dates mapped from −1 to 20 DPI from the paper timetable and the actual SWIR acquisition table.",
        "detail": "Four scheduled days were never acquired: 13–15 March and 21 March, i.e. DPI 1, 2, 3 and 9.",
        "evidence": [
            {"label": "docs/day19_acquisition_timetable.md", "href": "#docs/day19_acquisition_timetable", "kind": "note"},
            {"label": "config/dataset.yaml", "href": f"{REPO_URL}/blob/main/config/dataset.yaml", "kind": "code"},
        ],
        "caveat": "Inoculation is fixed at 2021-03-12; DPI alone is not a symptom label.",
    },
    {
        "id": "swir-archive",
        "title": "Pinned SWIR archive byte and MD5 integrity",
        "area": "Imagery",
        "status": "verified",
        "summary": "Two 1.77 GB SWIR archives (20210401, 20210331) matched the Dataverse file record, advertised byte size and publisher MD5; SHA-256 was recorded.",
        "detail": "The full archive is deleted after inventory and allow-listed sample extraction. Only the single 14_G pot-side folder is retained as an artifact.",
        "evidence": [
            {"label": "docs/day18_selective_hsi_inventory.md", "href": "#docs/day18_selective_hsi_inventory", "kind": "note"},
            {"label": "docs/day21_cross_date_roi_validation.md", "href": "#docs/day21_cross_date_roi_validation", "kind": "note"},
            {"label": "Day 21 workflow run", "href": f"{REPO_URL}/actions/runs/46903258866", "kind": "run"},
        ],
        "caveat": "Archive integrity does not validate ENVI semantics or registration.",
    },
    {
        "id": "envi-header",
        "title": "ENVI header and binary consistency",
        "area": "Imagery",
        "status": "verified",
        "summary": "420 × 320 × 256 uint16 BIL little-endian cube with a 1,974,272-byte header offset; the binary is exactly 70,787,072 bytes.",
        "detail": "Size equation offset + rows × columns × bands × 2 reproduces the file size exactly. Wavelengths span 964.181280–2494.388419 nm in 256 strictly increasing bands at both 19 and 20 DPI.",
        "evidence": [
            {"label": "docs/day20_sample_hsi_audit.md", "href": "#docs/day20_sample_hsi_audit", "kind": "note"},
            {"label": "docs/day21_cross_date_roi_validation.md", "href": "#docs/day21_cross_date_roi_validation", "kind": "note"},
        ],
        "caveat": "Structure is verified; calibrated reflectance is not.",
    },
    {
        "id": "count-reconciliation",
        "title": "Archive ↔ SWIR table count reconciliation",
        "area": "Imagery",
        "status": "verified",
        "summary": "All 36 observed pot/side cells at 19 DPI matched the source SWIR table; zero discrepancies across 102 leaf-coordinate CSVs.",
        "detail": "60 no-acquisition cells correctly had no folder. Reconciliation validates file counts, not pixel registration or biological identity.",
        "evidence": [
            {"label": "docs/day21_cross_date_roi_validation.md", "href": "#docs/day21_cross_date_roi_validation", "kind": "note"},
        ],
        "caveat": "Counts agree; coordinates are still unregistered.",
    },
    {
        "id": "jpg-transform",
        "title": "Reconstructed-JPG display transform",
        "area": "Imagery",
        "status": "verified",
        "summary": "The JPG is transposed and column-flipped relative to the cube: Pearson r = 0.999119 (19 DPI) and 0.999101 (20 DPI).",
        "detail": "Best transform transpose_flip_columns with zero row/column shift over 134,400 valid pixels; the runner-up transpose family reached r = 0.858615.",
        "evidence": [
            {"label": "docs/day20_sample_hsi_audit.md", "href": "#docs/day20_sample_hsi_audit", "kind": "note"},
            {"label": "docs/day21_cross_date_roi_validation.md", "href": "#docs/day21_cross_date_roi_validation", "kind": "note"},
        ],
        "caveat": "Display-only finding; it must not be applied to ENVI coordinates.",
    },
    {
        "id": "test-suite",
        "title": "Synthetic test suite and layered CI",
        "area": "Engineering",
        "status": "verified",
        "summary": "144 test functions across the core suite, the Streamlit smoke test and the console tests, plus 10 focused CI workflows.",
        "detail": "The Day 15 workflow installs requirements, runs the full suite, compiles every module, smoke-tests all CLI entry points and uploads a resolved environment snapshot.",
        "evidence": [
            {"label": "Day 15 workflow run", "href": f"{REPO_URL}/actions/runs/45426718311", "kind": "run"},
            {"label": "docs/day15_handover.md", "href": "#docs/day15_handover", "kind": "note"},
        ],
        "caveat": "Synthetic tests validate software contracts, not biology.",
    },
    {
        "id": "inference-contract",
        "title": "Guarded, date-specific inference contract",
        "area": "Engineering",
        "status": "verified",
        "summary": "scripts/predict.py rejects wrong dates, mixed dates, duplicate pots, missing bands, reserved columns and rows without usable spectra.",
        "detail": "The contract is exercised by the console with a clearly-labelled synthetic bundle; no real model artifact exists yet.",
        "evidence": [
            {"label": "docs/day12_demo_pipeline.md", "href": "#docs/day12_demo_pipeline", "kind": "note"},
            {"label": "tests/test_predict.py", "href": f"{REPO_URL}/blob/main/tests/test_predict.py", "kind": "code"},
        ],
        "caveat": "Tested against generated data only.",
    },
    {
        "id": "reproducibility",
        "title": "Reproducibility and handover package",
        "area": "Engineering",
        "status": "verified",
        "summary": "Python 3.11 is declared, dependencies are pinned per run through the CI environment artifact, and the handover records every open gate.",
        "detail": "requirements.txt is direct dependencies, not a lockfile; the Day 15 workflow captures the resolved environment for each commit.",
        "evidence": [
            {"label": "docs/day15_handover.md", "href": "#docs/day15_handover", "kind": "note"},
            {"label": ".python-version", "href": f"{REPO_URL}/blob/main/.python-version", "kind": "code"},
        ],
        "caveat": "The resolved environment is per-run, not cross-platform.",
    },
    {
        "id": "coordinate-base",
        "title": "ROI coordinate index base",
        "area": "Registration",
        "status": "open",
        "summary": "One-based indexing is plausible from MATLAB R2021a processing provenance, but no coordinate-export source has been found.",
        "detail": "Base remains null in the configuration. The CLI requires an explicit 0 or 1, so no run can silently assume a default.",
        "evidence": [
            {"label": "docs/day4_roi_extraction.md", "href": "#docs/day4_roi_extraction", "kind": "note"},
            {"label": "docs/day21_cross_date_roi_validation.md", "href": "#docs/day21_cross_date_roi_validation", "kind": "note"},
        ],
        "caveat": "Base 1 is a candidate, not a decision.",
    },
    {
        "id": "crop-origin",
        "title": "SWIR reframed shape and crop origin",
        "area": "Registration",
        "status": "blocked",
        "summary": "The 420 × 306 publisher shape leaves zero frame-valid mappings; the exploratory 420 × 307 shape leaves 14, so no unique origin is identified.",
        "detail": "The 994 nm contrast ranking selects offset 13 at 20 DPI and offset 0 at 19 DPI, so the single-band score is not a stable selector. No base, frame or offset is selected.",
        "evidence": [
            {"label": "docs/day20_sample_hsi_audit.md", "href": "#docs/day20_sample_hsi_audit", "kind": "note"},
            {"label": "docs/day21_cross_date_roi_validation.md", "href": "#docs/day21_cross_date_roi_validation", "kind": "note"},
            {"label": "Day 21 workflow run", "href": f"{REPO_URL}/actions/runs/46903258866", "kind": "run"},
        ],
        "caveat": "The 420 × 307 shape is exploratory, not publisher-reported.",
    },
    {
        "id": "reflectance",
        "title": "Spectralon reflectance calibration",
        "area": "Calibration",
        "status": "open",
        "summary": "A bright, uniform candidate patch is consistent with the SRS99 standard, but the panel mask and per-line axis are unvalidated.",
        "detail": "Candidate patch: cube rows 375:405, columns 60:250 (zero-based, half-open), 5,700 pixels, median per-band spatial CV 6.56%. All extracted spectra therefore remain dark-current-corrected intensity.",
        "evidence": [
            {"label": "docs/day3_hsi_ingestion_calibration.md", "href": "#docs/day3_hsi_ingestion_calibration", "kind": "note"},
            {"label": "docs/day20_sample_hsi_audit.md", "href": "#docs/day20_sample_hsi_audit", "kind": "note"},
        ],
        "caveat": "No certified standard curve or reflectance claim yet.",
    },
    {
        "id": "vnir-verification",
        "title": "VNIR archive verification",
        "area": "Imagery",
        "status": "open",
        "summary": "The 216-band VNIR-1800 modality has not been downloaded or inspected in this repository; all real-data inspection so far is SWIR-only.",
        "detail": "VNIR/Dataverse inventory counts disagree with SWIR in 12 cells and still require image-level reconciliation.",
        "evidence": [
            {"label": "docs/day17_metadata_acquisition.md", "href": "#docs/day17_metadata_acquisition", "kind": "note"},
            {"label": "docs/day9_sensor_comparison.md", "href": "#docs/day9_sensor_comparison", "kind": "note"},
        ],
        "caveat": "No VNIR spectrum has been validated in this repository.",
    },
    {
        "id": "pot-date-table",
        "title": "Real pot-date spectral table",
        "area": "Data product",
        "status": "blocked",
        "summary": "No real pot-date spectral cohort exists, because ROI registration and reflectance calibration are unresolved.",
        "detail": "Generating it early would bake an unverified coordinate convention into every downstream model input.",
        "evidence": [
            {"label": "docs/day4_roi_extraction.md", "href": "#docs/day4_roi_extraction", "kind": "note"},
            {"label": "docs/day21_cross_date_roi_validation.md", "href": "#docs/day21_cross_date_roi_validation", "kind": "note"},
        ],
        "caveat": "Blocked by registration, not by software.",
    },
    {
        "id": "model-metrics",
        "title": "Real-data model evaluation",
        "area": "Science",
        "status": "open",
        "summary": "No accuracy, macro-F1, wavelength ranking or sensor-comparison metric is claimed for real data.",
        "detail": "The grouped baseline, nested-selection and sensor-comparison pipelines exist and are covered by synthetic tests; they have no verified real cohort to run on.",
        "evidence": [
            {"label": "docs/day6_logistic_regression_baseline.md", "href": "#docs/day6_logistic_regression_baseline", "kind": "note"},
            {"label": "docs/day8_nested_model_selection.md", "href": "#docs/day8_nested_model_selection", "kind": "note"},
            {"label": "docs/day9_sensor_comparison.md", "href": "#docs/day9_sensor_comparison", "kind": "note"},
        ],
        "caveat": "Any future number must use pot-grouped, training-fold-only preprocessing.",
    },
    {
        "id": "forecasting",
        "title": "Genuine future disease-state forecasting",
        "area": "Science",
        "status": "blocked",
        "summary": "NO-GO with the documented annotations: no independently assessed future symptom-status table with an assessment timestamp.",
        "detail": "The audit utility fails closed unless a stable pot ID, observation date, future symptom label, later assessment date, documented method and symptom-negative origin are all present.",
        "evidence": [
            {"label": "docs/day11_forecasting_feasibility.md", "href": "#docs/day11_forecasting_feasibility", "kind": "note"},
            {"label": "scripts/audit_forecasting_feasibility.py", "href": f"{REPO_URL}/blob/main/scripts/audit_forecasting_feasibility.py", "kind": "code"},
        ],
        "caveat": "Do not synthesise onset labels from cohort-level statements.",
    },
]

# ---------------------------------------------------------------------------
# Claim boundaries
# ---------------------------------------------------------------------------

CLAIMS: list[dict[str, Any]] = [
    {
        "id": "treatment",
        "label": "Treatment-assignment classification",
        "verdict": "allowed-target",
        "meaning": "Predicts the inoculation/control assignment made at pot level at one observed date.",
        "guardrail": "Not symptom detection, not forecasting, and not an agronomic recommendation.",
    },
    {
        "id": "observed",
        "label": "Observed symptom classification",
        "verdict": "blocked",
        "meaning": "Predicts an independently assessed infection status or severity at the same observation time.",
        "guardrail": "Requires verified outcome annotations that are not present in the documented tables.",
    },
    {
        "id": "forecast",
        "label": "Future disease-state forecasting",
        "verdict": "no-go",
        "meaning": "Predicts a separately assessed future symptom state for a stable biological unit.",
        "guardrail": "NO-GO until a future-outcome table with assessment timestamps exists.",
    },
]

KPIS: list[dict[str, Any]] = [
    {"value": "18", "label": "acquisition dates", "detail": "−1 → 20 DPI"},
    {"value": "48", "label": "pots", "detail": "24 per genotype"},
    {"value": "2", "label": "sensors", "detail": "216 VNIR + 256 SWIR bands"},
    {"value": "0", "label": "real-data metrics", "detail": "none claimed"},
]

# ---------------------------------------------------------------------------
# SWIR ROI registration lab
# ---------------------------------------------------------------------------

CUBE: dict[str, Any] = {
    "shape": [420, 320, 256],
    "dtype": "uint16",
    "interleave": "BIL",
    "byte_order": "little-endian",
    "header_offset_bytes": 1974272,
    "binary_bytes": 70787072,
    "band_count": 256,
    "wavelength_range_nm": [964.181280, 2494.388419],
    "selected_band_nm": 994.185342,
    "samples": ["20210401/14_G (20 DPI)", "20210331/14_G (19 DPI)"],
    "acquisition_time": "2021-03-31 09:10:32 (19 DPI sample header)",
    "jpg_transform": {
        "best": "transpose_flip_columns",
        "pearson_r": 0.9991190494,
        "pearson_r_other_date": 0.999101,
        "runner_up": "transpose",
        "runner_up_r": 0.8586147040,
        "pixels": 134400,
        "mapping": "x_JPG = row_cube; y_JPG = 319 − column_cube",
        "caveat": "Display transform only — never applied to ENVI coordinates.",
    },
    "leaf_pixels": {
        "date": "20210331 (19 DPI)",
        "counts": [
            {"leaf": 1, "pixels": 2627},
            {"leaf": 2, "pixels": 2292},
            {"leaf": 3, "pixels": 2141},
        ],
        "note": "No duplicate coordinate pairs; 2,717 / 2,329 / 2,260 unique pairs on the 20 DPI sample.",
    },
    "white_reference": {
        "patch": "rows 375:405, columns 60:250",
        "pixels": 5700,
        "median_spatial_cv_percent": 6.56,
        "status": "candidate only",
    },
}

ROI_SWEEP: dict[str, Any] = {
    "selected_band_nm": 994.185342,
    "ranking_rule": "worst-leaf ROI minus annular-background contrast, then mean contrast",
    "dates": [
        {
            "date": "20210401",
            "dpi": 20,
            "label": "20 DPI · final acquisition",
            "shapes": [
                {
                    "shape": "420 × 306",
                    "label": "publisher-reported reframed shape",
                    "total": 30,
                    "diagnostic": 27,
                    "frame_valid": 0,
                    "valid_offsets": [],
                    "violations": {"base1": 15, "base0": 37},
                    "contrast": None,
                    "rank1": None,
                    "note": "Zero frame-valid mappings: 15 one-based points have column coordinate 307.",
                },
                {
                    "shape": "420 × 307",
                    "label": "exploratory override",
                    "total": 28,
                    "diagnostic": 27,
                    "frame_valid": 14,
                    "valid_offsets": list(range(14)),
                    "violations": {"base1": 0, "base0": None},
                    "contrast": {"min": 6.96, "max": 17.04, "positive_all_leaves": 14},
                    "rank1": {
                        "base": 1,
                        "row_offset": 0,
                        "column_offset": 13,
                        "worst_leaf_contrast": 17.0378,
                        "mean_leaf_contrast": 262.7988,
                    },
                    "note": "All 14 candidates are positive, but geometric validity alone does not select an origin.",
                },
            ],
        },
        {
            "date": "20210331",
            "dpi": 19,
            "label": "19 DPI · adjacent acquisition",
            "shapes": [
                {
                    "shape": "420 × 306",
                    "label": "publisher-reported reframed shape",
                    "total": 30,
                    "diagnostic": 27,
                    "frame_valid": 0,
                    "valid_offsets": [],
                    "violations": {"base1": 15, "base0": 37},
                    "contrast": None,
                    "rank1": None,
                    "note": "Same geometric result as 20 DPI.",
                },
                {
                    "shape": "420 × 307",
                    "label": "exploratory override",
                    "total": 28,
                    "diagnostic": 27,
                    "frame_valid": 14,
                    "valid_offsets": list(range(14)),
                    "violations": {"base1": 0, "base0": None},
                    "contrast": {"min": -35.89, "max": -30.99, "positive_all_leaves": 0},
                    "rank1": {
                        "base": 1,
                        "row_offset": 0,
                        "column_offset": 0,
                        "worst_leaf_contrast": -30.99,
                        "mean_leaf_contrast": None,
                    },
                    "note": "Every candidate has negative worst-leaf contrast; the highest is at offset 0, not 13.",
                },
            ],
        },
    ],
    "verdict": (
        "No coordinate base, frame or crop origin is selected. The single-band contrast "
        "ranking disagrees between dates, so it cannot choose the crop origin."
    ),
    "next_panel": [
        "Resolve the 306/307 discrepancy directly from the paper's reframing step.",
        "Add a second pot-side sample and a physically motivated registration score.",
        "Validate against an annotated reflectance target before any batch extraction.",
    ],
}

# ---------------------------------------------------------------------------
# Roadmap extras
# ---------------------------------------------------------------------------

ROADMAP_NOTES: dict[int, dict[str, str]] = {
    11: {"status": "decision", "note": "Forecasting feasibility audit returned NO-GO."},
    16: {"status": "complete", "note": "Guarded Streamlit demo (legacy UI)."},
    22: {"status": "active", "note": "Research console: status, evidence and guarded inference in one hosted UI."},
}

BOUNDARIES: list[str] = [
    "Controlled growth-chamber results are not field validation.",
    "Pot is the grouping unit: both sides and every date from a pot stay in one partition.",
    "Imputation, scaling and feature selection must be fitted inside training folds.",
    "Treatment assignment is not observed disease status and not a forecast target.",
    "No accuracy, macro-F1 or wavelength ranking is claimed for real data.",
    "Report macro-F1, balanced accuracy, class-wise precision/recall and uncertainty.",
]

EVIDENCE_RUNS: list[dict[str, Any]] = [
    {
        "label": "Day 15 — reproducibility and handover",
        "href": f"{REPO_URL}/actions/runs/45426718311",
        "detail": "79 tests, compilation, 11 CLI smoke checks, environment artifact",
    },
    {
        "label": "Day 20 — real SWIR sample audit",
        "href": f"{REPO_URL}/actions/runs/46898214352",
        "detail": "Header, binary, JPG overlay and crop-origin sweeps at 20 DPI",
    },
    {
        "label": "Day 20 extension — 420 × 307 contrast sweep",
        "href": f"{REPO_URL}/actions/runs/46906490791",
        "detail": "All 14 geometric candidates positive at 20 DPI",
    },
    {
        "label": "Day 21 — cross-date ROI validation",
        "href": f"{REPO_URL}/actions/runs/46903258866",
        "detail": "19 DPI archive, 36/36 reconciliation, negative contrast at all candidates",
    },
]


def _validate_links() -> None:
    """Fail fast during development if an internal doc link has no target."""
    from .status import docs_index  # local import keeps module import graph simple

    slugs = {doc["slug"] for doc in docs_index()}
    for gate in GATES:
        for item in gate["evidence"]:
            href = item["href"]
            if href.startswith("#docs/"):
                slug = href.removeprefix("#docs/")
                if slug not in slugs:
                    raise AssertionError(f"Gate {gate['id']} links to missing note {slug}")
            elif item["kind"] == "run" and not href.startswith("https://github.com/"):
                raise AssertionError(f"Gate {gate['id']} has a malformed run link")
            elif item["kind"] == "code":
                path = urlsplit(href).path
                if "/blob/main/" in path:
                    relative = path.split("/blob/main/", 1)[1]
                    from .status import ROOT

                    if not (ROOT / relative).exists():
                        raise AssertionError(f"Gate {gate['id']} links to missing file {relative}")
