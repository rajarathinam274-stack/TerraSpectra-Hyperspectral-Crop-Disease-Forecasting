"""Audit candidate reframed-image ROI crop offsets against the real SWIR cube.

The source paper states that images were reframed before pixel-coordinate extraction.
This script ranks candidate index-base/crop-offset combinations by local contrast
at a documented SWIR visualization band. It never selects a coordinate convention.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
import yaml
from scipy.ndimage import binary_dilation

try:
    from .extract_leaf_spectra import load_leaf_coordinates
    from .hsi_io import inspect_envi_header, open_envi_memmap
except ImportError:
    from extract_leaf_spectra import load_leaf_coordinates
    from hsi_io import inspect_envi_header, open_envi_memmap


def derive_offset_candidates(cube_shape, reframed_shape):
    """Return every non-negative crop origin compatible with the two spatial shapes."""
    cube_dims = tuple(int(v) for v in cube_shape[:2])
    crop_dims = tuple(int(v) for v in reframed_shape[:2])
    if len(cube_dims) != 2 or len(crop_dims) != 2:
        raise ValueError("Cube and reframed shapes must each contain rows and columns.")
    differences = tuple(cube_dims[i] - crop_dims[i] for i in range(2))
    if any(value < 0 for value in differences):
        raise ValueError(
            f"Reframed shape {crop_dims} cannot exceed source cube shape {cube_dims}."
        )
    return tuple(range(value + 1) for value in differences)


def score_roi_candidate(image_band, coordinates_by_leaf, reframed_shape,
                        coordinate_base, row_offset, column_offset,
                        dilation_iterations=2):
    """Score one candidate mapping using ROI-minus-local-ring intensity per leaf."""
    image = np.asarray(image_band, dtype=np.float64)
    if int(dilation_iterations) < 1:
        raise ValueError("dilation_iterations must be at least 1.")
    if image.ndim != 2:
        raise ValueError("image_band must be a 2D rows-by-columns array.")
    rows, columns = image.shape
    crop_rows, crop_columns = map(int, reframed_shape)
    leaf_results = []
    source_bounds_valid = True
    reframed_bounds_violations = 0

    for leaf_id in sorted(coordinates_by_leaf):
        raw = np.asarray(coordinates_by_leaf[leaf_id], dtype=np.int64)
        if raw.ndim != 2 or raw.shape[1] != 2 or not len(raw):
            raise ValueError(f"{leaf_id}: coordinates must be a non-empty N x 2 array.")

        crop_coords = raw - int(coordinate_base)
        crop_inside = (
            (crop_coords[:, 0] >= 0) & (crop_coords[:, 0] < crop_rows)
            & (crop_coords[:, 1] >= 0) & (crop_coords[:, 1] < crop_columns)
        )
        crop_violations = int((~crop_inside).sum())
        reframed_bounds_violations += crop_violations

        mapped = crop_coords + np.array([int(row_offset), int(column_offset)])
        source_inside = (
            (mapped[:, 0] >= 0) & (mapped[:, 0] < rows)
            & (mapped[:, 1] >= 0) & (mapped[:, 1] < columns)
        )
        if not np.all(source_inside):
            source_bounds_valid = False
            leaf_results.append({
                "leaf_id": leaf_id,
                "unique_roi_pixels": int(len(raw)),
                "source_out_of_bounds_pixels": int((~source_inside).sum()),
                "reframed_out_of_bounds_pixels": crop_violations,
                "roi_mean_intensity": None,
                "local_ring_mean_intensity": None,
                "roi_minus_ring_contrast": None,
            })
            continue

        mask = np.zeros((rows, columns), dtype=bool)
        mask[mapped[:, 0], mapped[:, 1]] = True
        ring = binary_dilation(mask, iterations=int(dilation_iterations)) & ~mask
        roi_values = image[mask]
        ring_values = image[ring]
        roi_values = roi_values[np.isfinite(roi_values)]
        ring_values = ring_values[np.isfinite(ring_values)]
        if not len(roi_values) or not len(ring_values):
            source_bounds_valid = False
            leaf_results.append({
                "leaf_id": leaf_id,
                "unique_roi_pixels": int(mask.sum()),
                "source_out_of_bounds_pixels": 0,
                "reframed_out_of_bounds_pixels": crop_violations,
                "roi_mean_intensity": None,
                "local_ring_mean_intensity": None,
                "roi_minus_ring_contrast": None,
            })
            continue

        roi_mean = float(np.mean(roi_values))
        ring_mean = float(np.mean(ring_values))
        leaf_results.append({
            "leaf_id": leaf_id,
            "unique_roi_pixels": int(mask.sum()),
            "source_out_of_bounds_pixels": 0,
            "reframed_out_of_bounds_pixels": crop_violations,
            "roi_mean_intensity": roi_mean,
            "local_ring_mean_intensity": ring_mean,
            "roi_minus_ring_contrast": roi_mean - ring_mean,
        })

    contrasts = [
        item["roi_minus_ring_contrast"]
        for item in leaf_results
        if item["roi_minus_ring_contrast"] is not None
    ]
    valid = source_bounds_valid and len(contrasts) == len(coordinates_by_leaf)
    return {
        "coordinate_base_candidate": int(coordinate_base),
        "row_offset_candidate": int(row_offset),
        "column_offset_candidate": int(column_offset),
        "source_bounds_valid": bool(valid),
        "reframed_bounds_violation_count": int(reframed_bounds_violations),
        "mean_leaf_roi_minus_ring_intensity": (
            float(np.mean(contrasts)) if valid else None
        ),
        "minimum_leaf_roi_minus_ring_intensity": (
            float(np.min(contrasts)) if valid else None
        ),
        "all_leaf_contrasts_positive": (
            bool(all(value > 0 for value in contrasts)) if valid else False
        ),
        "leaf_results": leaf_results,
        "automatic_selection": "not_performed",
    }


def rank_candidate_mappings(image_band, coordinates_by_leaf, reframed_shape,
                            row_offsets, column_offsets, coordinate_bases=(0, 1),
                            dilation_iterations=2):
    """Evaluate and rank all valid base/offset candidates without choosing one."""
    results = []
    for base in coordinate_bases:
        for row_offset in row_offsets:
            for column_offset in column_offsets:
                results.append(score_roi_candidate(
                    image_band, coordinates_by_leaf, reframed_shape,
                    base, row_offset, column_offset, dilation_iterations
                ))
    valid = [item for item in results if item["source_bounds_valid"]]
    valid.sort(
        key=lambda item: item["mean_leaf_roi_minus_ring_intensity"],
        reverse=True,
    )
    for rank, item in enumerate(valid, start=1):
        item["contrast_rank"] = rank
    for item in results:
        item.setdefault("contrast_rank", None)
    return results


def run_crop_offset_audit(header_path, image_path, coordinates_dir, modality,
                          config_path, output_csv, output_json,
                          target_wavelength_nm=994.0, dilation_iterations=2):
    header_path = Path(header_path)
    image_path = Path(image_path)
    coordinates_dir = Path(coordinates_dir)
    with Path(config_path).open("r", encoding="utf-8") as handle:
        config = yaml.safe_load(handle) or {}

    profile = config["hsi"]["sensor_profiles"][modality.upper()]
    reframed_shape = profile.get("paper_reported_reframed_shape")
    if not reframed_shape or len(reframed_shape) != 2:
        raise ValueError("A paper_reported_reframed_shape is required for crop-offset auditing.")

    header_report = inspect_envi_header(header_path, image_path)
    expected_bytes = int(header_report["expected_minimum_binary_size_bytes"])
    actual_bytes = int(header_report["binary_size_bytes"])
    if actual_bytes != expected_bytes:
        raise ValueError(
            f"Binary size mismatch: expected {expected_bytes}, received {actual_bytes}."
        )
    wavelength_values = header_report.get("wavelengths_nm")
    if not wavelength_values:
        raise ValueError("A wavelength axis is required for the target-band audit.")
    wavelengths = np.asarray(wavelength_values, dtype=np.float64)
    if not len(wavelengths) or not np.all(np.isfinite(wavelengths)):
        raise ValueError("A finite wavelength axis is required.")
    band_index = int(np.argmin(np.abs(wavelengths - float(target_wavelength_nm))))
    actual_wavelength = float(wavelengths[band_index])

    spy_image, cube = open_envi_memmap(header_path, image_path, interleave="bip")
    cube_shape = tuple(int(value) for value in cube.shape)
    if list(cube_shape) != header_report["shape_rows_columns_bands"]:
        raise ValueError("Opened cube shape differs from the inspected ENVI header.")
    image_band = np.asarray(cube[:, :, band_index], dtype=np.float32)

    coordinate_files = sorted(
        coordinates_dir.glob(f"{header_path.stem}_leaf*.csv")
    )
    if not coordinate_files:
        raise FileNotFoundError(f"No leaf coordinate CSVs found for {header_path.stem}.")

    coordinates_by_leaf = {}
    parse_audits = {}
    for path in coordinate_files:
        leaf_id = path.stem.removeprefix(f"{header_path.stem}_")
        # Base 0 here preserves the raw integer coordinate values for candidate testing.
        coordinates, audit = load_leaf_coordinates(path, coordinate_base=0)
        coordinates_by_leaf[leaf_id] = coordinates
        parse_audits[leaf_id] = audit

    row_offsets, column_offsets = derive_offset_candidates(
        cube_shape, reframed_shape
    )
    candidates = rank_candidate_mappings(
        image_band,
        coordinates_by_leaf,
        reframed_shape,
        row_offsets,
        column_offsets,
        coordinate_bases=(0, 1),
        dilation_iterations=dilation_iterations,
    )

    output_csv = Path(output_csv)
    output_json = Path(output_json)
    output_csv.parent.mkdir(parents=True, exist_ok=True)
    output_json.parent.mkdir(parents=True, exist_ok=True)

    flat_rows = []
    for candidate in candidates:
        for leaf in candidate["leaf_results"]:
            flat_rows.append({
                "coordinate_base_candidate": candidate["coordinate_base_candidate"],
                "row_offset_candidate": candidate["row_offset_candidate"],
                "column_offset_candidate": candidate["column_offset_candidate"],
                "contrast_rank": candidate["contrast_rank"],
                "source_bounds_valid": candidate["source_bounds_valid"],
                "reframed_bounds_violation_count": candidate["reframed_bounds_violation_count"],
                **leaf,
            })
    pd.DataFrame(flat_rows).to_csv(output_csv, index=False)

    report = {
        "sample_id": header_path.stem,
        "modality": modality.upper(),
        "cube_shape_rows_columns": list(cube_shape[:2]),
        "paper_reported_reframed_shape_rows_columns_assumption": [
            int(value) for value in reframed_shape
        ],
        "shape_interpretation_note": (
            "The configured paper-reported shape is treated as rows x columns for "
            "candidate generation; the source paper does not publish crop-origin offsets."
        ),
        "target_wavelength_nm": float(target_wavelength_nm),
        "selected_band_index": band_index,
        "actual_band_wavelength_nm": actual_wavelength,
        "spectra_domain": "dark_current_corrected_intensity_visualization_band",
        "coordinate_files": [path.name for path in coordinate_files],
        "coordinate_parse_audits": parse_audits,
        "candidate_offset_ranges": {
            "row_offsets": list(row_offsets),
            "column_offsets": list(column_offsets),
            "coordinate_bases": [0, 1],
        },
        "candidates": candidates,
        "coordinate_base_decision": "not_selected",
        "coordinate_frame_decision": "reframed_image_candidate_based_on_paper_method",
        "crop_offset_decision": "not_selected",
        "ranking_interpretation": (
            "Higher ROI-minus-local-ring intensity contrast indicates better spatial "
            "alignment with bright leaf tissue in this visualization band. This is a "
            "sample-level heuristic, not proof of coordinate convention or cohort-wide registration."
        ),
        "scientific_scope": (
            "One real SWIR pot-side sample only. No coordinate base or crop offset is "
            "automatically selected; no reflectance calibration, disease label, model, "
            "or forecasting result is produced."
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
    parser.add_argument("--target-wavelength-nm", type=float, default=994.0)
    parser.add_argument("--dilation-iterations", type=int, default=2)
    args = parser.parse_args()
    report = run_crop_offset_audit(
        args.header, args.image, args.coordinates_dir, args.modality,
        args.config, args.output_csv, args.output_json,
        args.target_wavelength_nm, args.dilation_iterations
    )
    valid = [item for item in report["candidates"] if item["source_bounds_valid"]]
    print(json.dumps({
        "sample_id": report["sample_id"],
        "candidate_count": len(report["candidates"]),
        "valid_candidate_count": len(valid),
        "coordinate_base_decision": report["coordinate_base_decision"],
        "crop_offset_decision": report["crop_offset_decision"],
        "output_csv": str(args.output_csv),
        "output_json": str(args.output_json),
    }, indent=2))


if __name__ == "__main__":
    main()
