"""Explicitly synthetic inference fixtures for the TerraSpectra console.

These helpers exist so the console can exercise the *real* guarded inference
code path (``scripts/predict.py``) without a real trained model. The bundle is
fitted on generated spectra and must never be interpreted biologically.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

DATE_COLUMN = "date_folder_yyyymmdd_candidate"
GROUP_COLUMN = "pot_id_candidate"
TARGET_COLUMN = "Treatment"
SELECTED_DATE = "20210401"
TARGET_SEMANTICS = "treatment_assignment"
BAND_COUNT = 24
FEATURE_COLUMNS = [f"band_{index:03d}" for index in range(BAND_COUNT)]
CLASSES = ("Non-infected", "Infected")
SEED = 20261225

SCENARIOS: list[dict[str, Any]] = [
    {
        "id": "valid",
        "title": "Clean synthetic run",
        "badge": "passes",
        "description": "24 aggregated pots, one row per pot, single verified-looking acquisition date and all 24 bands present.",
        "expectation": "Inference completes and writes predictions with target semantics attached.",
        "rule": None,
    },
    {
        "id": "duplicate_pot",
        "title": "Duplicate pot",
        "badge": "blocked",
        "description": "Repeats one pot so a pot contributes two rows.",
        "expectation": "Rejected: leaves or sides must be aggregated to one row per pot before inference.",
        "rule": "one row per independent pot",
    },
    {
        "id": "wrong_date",
        "title": "Wrong acquisition date",
        "badge": "blocked",
        "description": "Moves every row to 20210331 while the bundle was fitted for 20210401.",
        "expectation": "Rejected: a date-specific model must not be used across dates.",
        "rule": "exact training date",
    },
    {
        "id": "missing_band",
        "title": "Missing spectral band",
        "badge": "blocked",
        "description": "Drops band_011 from the input table.",
        "expectation": "Rejected: every training feature must be present by exact name.",
        "rule": "exact feature columns",
    },
    {
        "id": "reserved_column",
        "title": "Reserved output column",
        "badge": "blocked",
        "description": "Adds a probability_Infected column to the input.",
        "expectation": "Rejected: input may not pre-empt prediction output columns.",
        "rule": "no reserved output columns",
    },
    {
        "id": "blank_pot",
        "title": "Blank pot identifier",
        "badge": "blocked",
        "description": "Blanks the pot identifier for one row.",
        "expectation": "Rejected: every inference unit needs a non-empty biological group identifier.",
        "rule": "non-empty group ids",
    },
    {
        "id": "empty_table",
        "title": "Empty table",
        "badge": "blocked",
        "description": "Sends the header row only.",
        "expectation": "Rejected: an empty inference table is not a valid prediction request.",
        "rule": "non-empty input",
    },
]


def _spectra(rng: np.random.Generator, infected: np.ndarray, rows: int) -> np.ndarray:
    """Generate smooth pseudo-spectra with a small class-linked shoulder."""
    index = np.arange(BAND_COUNT)
    baseline = 0.10 + 0.34 * (index / (BAND_COUNT - 1)) ** 0.85
    shoulder = 0.05 * np.exp(-0.5 * ((index - 13) / 2.1) ** 2)
    values = np.empty((rows, BAND_COUNT))
    for row in range(rows):
        curve = baseline + (shoulder if infected[row] else -0.4 * shoulder)
        curve = curve + rng.normal(0, 0.004, BAND_COUNT)
        values[row] = np.clip(curve, 0.01, 0.95)
    return values


def build_training_frame(rows_per_class: int = 24) -> pd.DataFrame:
    """Build the synthetic regression frame used to fit the demo bundle."""
    rng = np.random.default_rng(SEED)
    infected = np.array([1] * rows_per_class + [0] * rows_per_class)
    values = _spectra(rng, infected, infected.size)
    frame = pd.DataFrame(values, columns=FEATURE_COLUMNS)
    frame[GROUP_COLUMN] = [f"{index:02d}" for index in range(1, infected.size + 1)]
    frame[DATE_COLUMN] = SELECTED_DATE
    frame[TARGET_COLUMN] = np.where(infected == 1, CLASSES[1], CLASSES[0])
    return frame


def build_bundle() -> dict[str, Any]:
    """Fit a small synthetic pipeline in the shape train_baseline.py produces."""
    frame = build_training_frame()
    pipeline = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
            ("classifier", LogisticRegression(max_iter=1000, random_state=SEED)),
        ]
    )
    pipeline.fit(frame[FEATURE_COLUMNS], frame[TARGET_COLUMN])
    return {
        "pipeline": pipeline,
        "feature_columns": list(FEATURE_COLUMNS),
        "target_column": TARGET_COLUMN,
        "target_semantics": TARGET_SEMANTICS,
        "selected_date": SELECTED_DATE,
        "group_column": GROUP_COLUMN,
        "synthetic": True,
    }


def build_input_frame(scenario: str = "valid") -> pd.DataFrame:
    """Build an inference payload, optionally with one deliberate contract fault."""
    rng = np.random.default_rng(SEED + 7)
    rows = 24
    # The demo alternates classes to exercise both probability columns.
    infected = np.array([1 if index % 2 else 0 for index in range(rows)])
    frame = pd.DataFrame(
        _spectra(rng, infected, rows),
        columns=FEATURE_COLUMNS,
    )
    frame[GROUP_COLUMN] = [f"{index:02d}" for index in range(1, rows + 1)]
    frame[DATE_COLUMN] = SELECTED_DATE
    frame = frame[[GROUP_COLUMN, DATE_COLUMN, *FEATURE_COLUMNS]]

    if scenario == "valid":
        return frame
    if scenario == "duplicate_pot":
        return pd.concat([frame, frame.iloc[[3]]], ignore_index=True)
    if scenario == "wrong_date":
        frame[DATE_COLUMN] = "20210331"
        return frame
    if scenario == "missing_band":
        return frame.drop(columns=["band_011"])
    if scenario == "reserved_column":
        frame["probability_Infected"] = 0.5
        return frame
    if scenario == "blank_pot":
        frame.loc[5, GROUP_COLUMN] = ""
        return frame
    if scenario == "empty_table":
        return frame.iloc[0:0].copy()
    raise ValueError(f"Unknown synthetic scenario: {scenario!r}")


def write_fixtures(directory: Path, scenario: str = "valid") -> tuple[Path, Path]:
    """Write the synthetic model bundle and input CSV into ``directory``."""
    directory.mkdir(parents=True, exist_ok=True)
    model_path = directory / "synthetic_model.joblib"
    input_path = directory / "synthetic_pot_date_spectra.csv"
    joblib.dump(build_bundle(), model_path)
    build_input_frame(scenario).to_csv(input_path, index=False)
    return model_path, input_path
