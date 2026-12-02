"""Extract sample-level spectra under both ROI index-base candidates.

This is a sensitivity audit, not a coordinate-base selector or model dataset.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

try:
    from .extract_leaf_spectra import extract_image_rois
    from .hsi_io import inspect_envi_header
except ImportError:
    from extract_leaf_spectra import extract_image_rois
    from hsi_io import inspect_envi_header


BAND_PATTERN = re.compile(r"^band_\d{3}$")


def _band_columns(record):
    return sorted(key for key in record if BAND_PATTERN.fullmatch(key))


def compare_candidate_spectra(base0_records, base1_records):
    """Compare per-leaf spectra from the two one-pixel-shifted coordinate candidates."""
    by_leaf = {}
    for base, records in ((0, base0_records), (1, base1_records)):
        mapping = {}
        for record in records:
            leaf = record["leaf_id_within_image"]
            if leaf in mapping:
                raise ValueError(f"Duplicate leaf record for coordinate base {base}: {leaf}")
            mapping[leaf] = record
        by_leaf[base] = mapping

    if set(by_leaf[0]) != set(by_leaf[1]):
        raise ValueError("Coordinate-base candidates do not contain the same leaf IDs.")

    comparisons = []
    for leaf in sorted(by_leaf[0]):
        record0, record1 = by_leaf[0][leaf], by_leaf[1][leaf]
        columns0, columns1 = _band_columns(record0), _band_columns(record1)
        if not columns0 or columns0 != columns1:
            raise ValueError(f"Spectral band columns differ for {leaf}.")
        spectrum0 = np.asarray([record0[key] for key in columns0], dtype=np.float64)
        spectrum1 = np.asarray([record1[key] for key in columns1], dtype=np.float64)
        finite = np.isfinite(spectrum0) & np.isfinite(spectrum1)
        if finite.sum() < 2:
            raise ValueError(f"Insufficient paired finite bands for {leaf}.")
        a, b = spectrum0[finite], spectrum1[finite]
        correlation = float(np.corrcoef(a, b)[0, 1]) if np.std(a) > 0 and np.std(b) > 0 else None
        mean_absolute_difference = float(np.mean(np.abs(a - b)))
        mean_relative_absolute_difference_percent = float(
            100.0 * np.mean(np.abs(a - b) / np.maximum(np.abs(a), 1e-9))
        )
        comparisons.append({
            "leaf_id_within_image": leaf,
            "paired_finite_bands": int(finite.sum()),
            "base0_mean_intensity": float(np.mean(a)),
            "base1_mean_intensity": float(np.mean(b)),
            "mean_absolute_band_difference": mean_absolute_difference,
            "mean_relative_absolute_band_difference_percent": mean_relative_absolute_difference_percent,
            "spectral_pearson_correlation": correlation,
        })
    return comparisons


def resolve_acquisition_date(header_path, config, override=None):
    """Resolve DPI from an explicit date or the actual sample path before primary config fallback."""
    dpi_map = config["experimental_design"]["acquisition_date_to_dpi"]
    if override is not None:
        date_folder = str(override)
        source = "explicit_cli_override"
    else:
        path = Path(header_path)
        path_candidate = path.parent.parent.name
        if re.fullmatch(r"\d{8}", path_candidate):
            date_folder = path_candidate
            source = "sample_path_parent"
        else:
            date_folder = str(config["hsi"]["selected_archive_inventory"]["date_folder"])
            source = "configured_primary_archive_fallback"
    if date_folder not in dpi_map:
        raise ValueError(f"No verified DPI mapping is configured for {date_folder}.")
    return date_folder, int(dpi_map[date_folder]), source


def run_sensitivity_audit(header_path, image_path, coordinates_dir, modality,
                          config_path, output_csv, output_json, date_folder_override=None):
    header_path = Path(header_path)
    image_path = Path(image_path)
    coordinates_dir = Path(coordinates_dir)
    with Path(config_path).open("r", encoding="utf-8") as handle:
        config = yaml.safe_load(handle) or {}

    date_folder, dpi, date_folder_source = resolve_acquisition_date(
        header_path, config, date_folder_override
    )

    header_report = inspect_envi_header(header_path, image_path)
    expected_bytes = int(header_report["expected_minimum_binary_size_bytes"])
    actual_bytes = int(header_report["binary_size_bytes"])
    exact_binary_match = actual_bytes == expected_bytes
    if not exact_binary_match:
        raise ValueError(
            f"Binary size does not exactly match ENVI header: expected {expected_bytes}, got {actual_bytes}."
        )
    wavelengths_nm = header_report.get("wavelengths_nm")
    if wavelengths_nm is None or len(wavelengths_nm) != header_report["shape_rows_columns_bands"][2]:
        raise ValueError("A complete wavelength axis matching the ENVI band count is required.")
    if not np.all(np.diff(np.asarray(wavelengths_nm, dtype=float)) > 0):
        raise ValueError("Wavelength axis must be strictly increasing.")

    records_by_base, audits_by_base = {}, {}
    for base in (0, 1):
        records, audits = extract_image_rois(
            header_path,
            coordinate_base=base,
            modality=modality,
            coordinate_frame="source_image",
            row_offset=0,
            col_offset=0,
            image_path=image_path,
            root=coordinates_dir,
        )
        if not records:
            raise RuntimeError(f"No leaf spectra extracted for coordinate-base candidate {base}.")
        for record in records:
            record["date_folder_yyyymmdd_candidate"] = date_folder
            record["dpi_candidate"] = dpi
            record["coordinate_base_candidate"] = base
            record["coordinate_frame_candidate"] = "source_image_zero_offset_candidate"
            record["coordinate_base_decision"] = "not_selected"
            record["coordinate_frame_decision"] = "not_selected"
        records_by_base[base] = records
        audits_by_base[str(base)] = audits

    comparisons = compare_candidate_spectra(records_by_base[0], records_by_base[1])
    all_records = records_by_base[0] + records_by_base[1]
    output_csv, output_json = Path(output_csv), Path(output_json)
    output_csv.parent.mkdir(parents=True, exist_ok=True)
    output_json.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(all_records).to_csv(output_csv, index=False)

    report = {
        "sample_id": header_path.stem,
        "modality": modality.upper(),
        "date_folder_yyyymmdd_candidate": date_folder,
        "dpi_candidate": dpi,
        "date_folder_source": date_folder_source,
        "header_binary_validation": {
            "shape_rows_columns_bands": header_report["shape_rows_columns_bands"],
            "dtype": header_report["dtype"],
            "interleave": header_report["interleave"],
            "header_offset": header_report["header_offset"],
            "expected_binary_bytes": expected_bytes,
            "actual_binary_bytes": actual_bytes,
            "exact_binary_size_match": exact_binary_match,
        },
        "wavelengths_nm": [float(value) for value in wavelengths_nm],
        "spectra_domain": "dark_current_corrected_intensity_not_reflectance",
        "candidate_assumptions": {
            "coordinate_base_candidates": [0, 1],
            "coordinate_frame_candidate": "source_image (ENVI cube row/column axes)",
            "row_offset_candidate": 0,
            "column_offset_candidate": 0,
            "coordinate_base_decision": "not_selected",
            "coordinate_frame_decision": "not_selected",
            "crop_offset_decision": "not_selected",
        },
        "leaf_extraction_audits_by_base": audits_by_base,
        "base_sensitivity": comparisons,
        "output_csv": str(output_csv),
        "scientific_scope": (
            "One real SWIR pot-side image, three coordinate-defined leaf ROIs, and two index-base "
            "candidates only. This is a coordinate-sensitivity diagnostic, not a validated cohort "
            "spectra table, reflectance product, disease classifier, or forecasting result."
        ),
    }
    output_json.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--header", type=Path, required=True)
    parser.add_argument("--image", type=Path, required=True)
    parser.add_argument("--coordinates-dir", type=Path, required=True)
    parser.add_argument("--modality", choices=["VNIR", "SWIR"], required=True)
    parser.add_argument("--config", type=Path, default=Path("config/dataset.yaml"))
    parser.add_argument("--output-csv", type=Path, required=True)
    parser.add_argument("--output-json", type=Path, required=True)
    parser.add_argument(
        "--date-folder", default=None,
        help="Explicit YYYYMMDD acquisition folder; otherwise derive from sample path before primary-config fallback.",
    )
    args = parser.parse_args()
    report = run_sensitivity_audit(
        args.header, args.image, args.coordinates_dir, args.modality,
        args.config, args.output_csv, args.output_json, args.date_folder
    )
    print(json.dumps({
        "sample_id": report["sample_id"],
        "modality": report["modality"],
        "date_folder_yyyymmdd_candidate": report["date_folder_yyyymmdd_candidate"],
        "dpi_candidate": report["dpi_candidate"],
        "leaf_sensitivity_rows": len(report["base_sensitivity"]),
        "coordinate_base_decision": report["candidate_assumptions"]["coordinate_base_decision"],
        "output_csv": report["output_csv"],
        "output_json": str(args.output_json),
    }, indent=2))


if __name__ == "__main__":
    main()
