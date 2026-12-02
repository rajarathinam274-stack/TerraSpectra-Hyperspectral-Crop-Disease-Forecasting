"""Audit one ENVI sample's header and candidate ROI coordinate registrations."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import yaml
from PIL import Image
try:
    from .extract_leaf_spectra import load_leaf_coordinates
    from .hsi_io import compare_sensor_profile, inspect_envi_header, open_envi_memmap
except ImportError:
    from extract_leaf_spectra import load_leaf_coordinates
    from hsi_io import compare_sensor_profile, inspect_envi_header, open_envi_memmap

def coordinate_candidate_audit(mapped_coordinates, cube_shape, coordinate_base, parse_audit=None):
    coords = np.asarray(mapped_coordinates, dtype=np.int64)
    if coords.ndim != 2 or coords.shape[1] != 2 or not len(coords):
        raise ValueError("Coordinates must be a non-empty N x 2 array.")
    rows, columns = int(cube_shape[0]), int(cube_shape[1])
    inside = ((coords[:, 0] >= 0) & (coords[:, 0] < rows) &
              (coords[:, 1] >= 0) & (coords[:, 1] < columns))
    raw = coords + int(coordinate_base)
    result = {
        "coordinate_base_candidate": int(coordinate_base),
        "unique_pixel_count": int(len(coords)),
        "all_coordinates_within_cube": bool(inside.all()),
        "out_of_bounds_count": int((~inside).sum()),
        "mapped_row_range_zero_based": [int(coords[:, 0].min()), int(coords[:, 0].max())],
        "mapped_column_range_zero_based": [int(coords[:, 1].min()), int(coords[:, 1].max())],
        "source_row_range": [int(raw[:, 0].min()), int(raw[:, 0].max())],
        "source_column_range": [int(raw[:, 1].min()), int(raw[:, 1].max())],
    }
    if parse_audit is not None:
        result["coordinate_parse_audit"] = parse_audit
    return result

def compare_jpg_spatial_axes(jpg_size_width_height, cube_shape_rows_columns):
    width, height = map(int, jpg_size_width_height)
    rows, columns = map(int, cube_shape_rows_columns[:2])
    array_shape = (height, width)
    return {
        "jpg_size_width_height": [width, height],
        "jpg_array_shape_height_width": list(array_shape),
        "cube_shape_rows_columns": [rows, columns],
        "jpg_array_matches_cube_axes": array_shape == (rows, columns),
        "jpg_array_axes_swapped_relative_to_cube": array_shape == (columns, rows),
    }


def estimate_jpg_cube_transform(cube_band, jpg_gray, max_shift=2, ignore_value=None):
    """Estimate transpose/flip and small translation by pixelwise Pearson correlation."""
    cube = np.asarray(cube_band, dtype=np.float64)
    jpg = np.asarray(jpg_gray, dtype=np.float64)
    if cube.ndim != 2 or jpg.ndim != 2:
        raise ValueError("cube_band and jpg_gray must both be 2D arrays.")
    if jpg.shape == cube.shape:
        orientation = "same"
        base_image = jpg
        transforms = {
            "same": base_image,
            "same_flip_rows": base_image[::-1, :],
            "same_flip_columns": base_image[:, ::-1],
            "same_flip_both": base_image[::-1, ::-1],
        }
    elif jpg.T.shape == cube.shape:
        orientation = "transposed"
        base_image = jpg.T
        transforms = {
            "transpose": base_image,
            "transpose_flip_rows": base_image[::-1, :],
            "transpose_flip_columns": base_image[:, ::-1],
            "transpose_flip_both": base_image[::-1, ::-1],
        }
    else:
        raise ValueError(
            f"JPG array shape {jpg.shape} is incompatible with cube band shape {cube.shape}."
        )
    max_shift = int(max_shift)
    if max_shift < 0:
        raise ValueError("max_shift must be non-negative.")

    transform_scores = []
    for name, candidate in transforms.items():
        best = None
        for row_shift in range(-max_shift, max_shift + 1):
            for column_shift in range(-max_shift, max_shift + 1):
                r0 = max(0, row_shift)
                r1 = min(cube.shape[0], candidate.shape[0] + row_shift)
                c0 = max(0, column_shift)
                c1 = min(cube.shape[1], candidate.shape[1] + column_shift)
                if r1 <= r0 or c1 <= c0:
                    continue
                a = cube[r0:r1, c0:c1]
                b = candidate[
                    r0 - row_shift:r1 - row_shift,
                    c0 - column_shift:c1 - column_shift,
                ]
                valid = np.isfinite(a) & np.isfinite(b)
                if ignore_value is not None:
                    valid &= a != float(ignore_value)
                count = int(valid.sum())
                if count < 1000:
                    continue
                av = a[valid]
                bv = b[valid]
                if np.std(av) == 0 or np.std(bv) == 0:
                    continue
                correlation = float(np.corrcoef(av, bv)[0, 1])
                score = {
                    "transform": name,
                    "row_shift": int(row_shift),
                    "column_shift": int(column_shift),
                    "pearson_r": correlation,
                    "valid_pixel_count": count,
                }
                if best is None or score["pearson_r"] > best["pearson_r"]:
                    best = score
        if best is not None:
            transform_scores.append(best)

    transform_scores.sort(key=lambda item: item["pearson_r"], reverse=True)
    if not transform_scores:
        raise ValueError("Could not estimate a valid cube/JPG spatial transform.")
    best = transform_scores[0]
    runner_up = transform_scores[1] if len(transform_scores) > 1 else None
    return {
        "best_transform": best["transform"],
        "best_row_shift": best["row_shift"],
        "best_column_shift": best["column_shift"],
        "best_pearson_r": best["pearson_r"],
        "runner_up_transform": None if runner_up is None else runner_up["transform"],
        "runner_up_pearson_r": None if runner_up is None else runner_up["pearson_r"],
        "correlation_margin": None if runner_up is None else best["pearson_r"] - runner_up["pearson_r"],
        "valid_pixel_count": best["valid_pixel_count"],
        "search_max_shift_pixels": max_shift,
        "input_orientation": orientation,
        "transform_scores": transform_scores,
        "automatic_scope": "JPG display orientation only; not ROI base or crop-origin selection",
    }


def cube_yx_to_jpg_xy(coordinates_yx, jpg_size_width_height, cube_shape_rows_columns,
                      transform="transpose", row_shift=0, column_shift=0):
    """Map ENVI cube (row, column) coordinates to JPG (x, y) using an estimated transform."""
    coords = np.asarray(coordinates_yx, dtype=np.int64)
    if coords.ndim != 2 or coords.shape[1] != 2:
        raise ValueError("coordinates_yx must be an N x 2 array.")
    width, height = map(int, jpg_size_width_height)
    rows, columns = map(int, cube_shape_rows_columns[:2])
    jpg_array_shape = (height, width)
    r = coords[:, 0]
    c = coords[:, 1]
    dr = int(row_shift)
    dc = int(column_shift)
    if jpg_array_shape == (columns, rows):
        if transform == "transpose":
            xy = np.column_stack((c - dc, r - dr))
        elif transform == "transpose_flip_rows":
            xy = np.column_stack((width - 1 - r + dr, c - dc))
        elif transform == "transpose_flip_columns":
            xy = np.column_stack((r - dr, height - 1 - c + dc))
        elif transform == "transpose_flip_both":
            xy = np.column_stack((width - 1 - r + dr, height - 1 - c + dc))
        else:
            raise ValueError(f"Unsupported transposed JPG transform: {transform}")
    elif jpg_array_shape == (rows, columns):
        if transform == "same":
            xy = np.column_stack((c - dc, r - dr))
        elif transform == "same_flip_rows":
            xy = np.column_stack((c - dc, height - 1 - r + dr))
        elif transform == "same_flip_columns":
            xy = np.column_stack((width - 1 - c + dc, r - dr))
        elif transform == "same_flip_both":
            xy = np.column_stack((width - 1 - c + dc, height - 1 - r + dr))
        else:
            raise ValueError(f"Unsupported same-axis JPG transform: {transform}")
    else:
        raise ValueError(
            f"JPG array shape {jpg_array_shape} is incompatible with cube spatial shape {(rows, columns)}."
        )
    inside = (
        (xy[:, 0] >= 0) & (xy[:, 0] < width)
        & (xy[:, 1] >= 0) & (xy[:, 1] < height)
    )
    if not np.all(inside):
        raise ValueError(f"{int((~inside).sum())} mapped coordinates fall outside the JPG dimensions.")
    return xy

def nearest_wavelength_index(wavelengths_nm, target_nm):
    values = np.asarray(wavelengths_nm, dtype=np.float64).reshape(-1)
    if not len(values) or not np.all(np.isfinite(values)):
        raise ValueError("A finite wavelength vector is required for the registration overlay.")
    return int(np.argmin(np.abs(values - float(target_nm))))

def audit_sample(header_path, image_path, coordinates_dir, modality, config_path,
                 output_json, output_overlay, target_wavelength_nm=994.0,
                 output_jpg_overlay=None):
    header_path, image_path, coordinates_dir = Path(header_path), Path(image_path), Path(coordinates_dir)
    with Path(config_path).open("r", encoding="utf-8") as handle:
        config = yaml.safe_load(handle)
    header_report = inspect_envi_header(header_path, image_path)
    sensor_check = compare_sensor_profile(header_report, modality)
    _, cube = open_envi_memmap(header_path, image_path, interleave="bip")
    cube_shape = tuple(int(v) for v in cube.shape)
    if len(cube_shape) != 3 or list(cube_shape) != header_report["shape_rows_columns_bands"]:
        raise ValueError("Spectral Python cube shape differs from inspected ENVI header shape")
    expected_exact_bytes = (int(header_report["header_offset"]) +
                            int(np.prod(cube_shape)) * int(header_report["dtype_itemsize_bytes"]))
    actual_bytes = int(image_path.stat().st_size)
    wavelengths_nm = header_report.get("wavelengths_nm")
    band_index = nearest_wavelength_index(wavelengths_nm, target_wavelength_nm)
    selected_wavelength = float(wavelengths_nm[band_index])
    band = np.asarray(cube[:, :, band_index], dtype=np.float32)
    coordinate_files = sorted(coordinates_dir.glob(f"{header_path.stem}_leaf*.csv"))
    if not coordinate_files:
        raise FileNotFoundError(f"No leaf coordinate CSVs found for {header_path.stem}")
    candidate_reports, coordinates_by_base = {"0": [], "1": []}, {"0": [], "1": []}
    for coordinate_file in coordinate_files:
        leaf_id = coordinate_file.stem.removeprefix(f"{header_path.stem}_")
        for base in (0, 1):
            coords, parse_audit = load_leaf_coordinates(coordinate_file, base)
            candidate = coordinate_candidate_audit(coords, cube_shape, base, parse_audit)
            candidate["leaf_id"] = leaf_id
            candidate["coordinate_file"] = coordinate_file.name
            candidate_reports[str(base)].append(candidate)
            coordinates_by_base[str(base)].append((leaf_id, coords))
    jpg_path = header_path.with_suffix(".jpg")
    jpg_orientation, jpg_array, jpg_gray, jpg_size = None, None, None, None
    jpg_transform_report = None
    if jpg_path.is_file():
        with Image.open(jpg_path) as jpg:
            jpg_orientation = compare_jpg_spatial_axes(jpg.size, cube_shape)
            jpg_size = jpg.size
            jpg_array = np.asarray(jpg.convert("RGB"))
            jpg_gray = np.asarray(jpg.convert("L"))
        ignore_raw = (header_report.get("metadata") or {}).get("data ignore value")
        ignore_value = None if ignore_raw is None else float(ignore_raw)
        jpg_transform_report = estimate_jpg_cube_transform(
            band, jpg_gray, max_shift=2, ignore_value=ignore_value
        )

    profile = config.get("hsi", {}).get("sensor_profiles", {}).get(modality.upper(), {})
    reframed_shape = profile.get("paper_reported_reframed_shape")
    crop_difference = ([int(cube_shape[i]) - int(reframed_shape[i]) for i in range(2)]
                       if reframed_shape else None)
    fig, axes = plt.subplots(1, 2, figsize=(14, 6), constrained_layout=True)
    for ax, base in zip(axes, (0, 1)):
        ax.imshow(band, cmap="gray")
        for leaf_id, coords in coordinates_by_base[str(base)]:
            ax.scatter(coords[:, 1], coords[:, 0], s=0.25, label=leaf_id)
        ax.set_xlim(0, cube_shape[1] - 1)
        ax.set_ylim(cube_shape[0] - 1, 0)
        ax.set_xlabel("Cube column (x)")
        ax.set_ylabel("Cube row (y)")
        ax.set_title(f"Source-frame zero-offset baseline — candidate base {base}")
        ax.legend(markerscale=8)
    output_overlay = Path(output_overlay)
    output_overlay.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_overlay, dpi=160)
    plt.close(fig)

    jpg_overlay_path = None
    if output_jpg_overlay is not None:
        if jpg_array is None or jpg_size is None:
            raise FileNotFoundError(f"Reconstructed JPG is required for the requested overlay: {jpg_path}")
        jpg_width, jpg_height = map(int, jpg_size)
        jpg_fig, jpg_axes = plt.subplots(1, 2, figsize=(14, 6), constrained_layout=True)
        for ax, base in zip(jpg_axes, (0, 1)):
            ax.imshow(jpg_array)
            for leaf_id, coords in coordinates_by_base[str(base)]:
                xy = cube_yx_to_jpg_xy(
                    coords, jpg_size, cube_shape,
                    transform=jpg_transform_report["best_transform"],
                    row_shift=jpg_transform_report["best_row_shift"],
                    column_shift=jpg_transform_report["best_column_shift"],
                )
                ax.scatter(xy[:, 0], xy[:, 1], s=0.25, label=leaf_id)
            ax.set_xlim(0, jpg_width - 1)
            ax.set_ylim(jpg_height - 1, 0)
            ax.set_xlabel("JPG column (x)")
            ax.set_ylabel("JPG row (y)")
            ax.set_title(f"JPG source-frame zero-offset baseline — candidate base {base}")
            ax.legend(markerscale=8)
        jpg_overlay_path = Path(output_jpg_overlay)
        jpg_overlay_path.parent.mkdir(parents=True, exist_ok=True)
        jpg_fig.savefig(jpg_overlay_path, dpi=160)
        plt.close(jpg_fig)

    all_in_bounds = all(x["all_coordinates_within_cube"]
                        for group in candidate_reports.values() for x in group)
    report = {
        "sample_id": header_path.stem,
        "modality": modality.upper(),
        "header_report": header_report,
        "paper_sensor_profile_check": sensor_check,
        "binary_size_exact_match": actual_bytes == expected_exact_bytes,
        "binary_expected_exact_bytes": expected_exact_bytes,
        "binary_actual_bytes": actual_bytes,
        "wavelengths_strictly_increasing": bool(np.all(np.diff(np.asarray(wavelengths_nm, dtype=float)) > 0)),
        "selected_overlay_band_index": band_index,
        "selected_overlay_wavelength_nm": selected_wavelength,
        "coordinate_files": [p.name for p in coordinate_files],
        "coordinate_frame_used_for_baseline_overlay": "source_image_zero_offset",
        "row_offset_applied_for_baseline_overlay": 0,
        "column_offset_applied_for_baseline_overlay": 0,
        "coordinate_base_candidates": candidate_reports,
        "all_candidate_coordinates_within_cube": all_in_bounds,
        "jpg_orientation": jpg_orientation,
        "jpg_orientation_transform_estimate": jpg_transform_report,
        "paper_reported_reframed_shape_rows_columns": reframed_shape,
        "cube_minus_paper_reframed_shape": crop_difference,
        "overlay_path": str(output_overlay),
        "jpg_overlay_path": None if jpg_overlay_path is None else str(jpg_overlay_path),
        "jpg_overlay_coordinate_transform": ({
            "transform": jpg_transform_report["best_transform"],
            "row_shift": jpg_transform_report["best_row_shift"],
            "column_shift": jpg_transform_report["best_column_shift"],
            "pearson_r": jpg_transform_report["best_pearson_r"],
            "formula": "estimated transpose/flip mapping from cube 994 nm band to reconstructed JPG; see jpg_orientation_transform_estimate",
        }) if jpg_overlay_path is not None and jpg_transform_report is not None else None,
        "coordinate_base_decision": "not_automatically_selected",
        "coordinate_frame_decision": "not_automatically_selected",
        "manual_review_required": True,
        "interpretation": [
            "CSV columns are interpreted as vertical row y then horizontal column x, consistent with the dataset paper.",
            "Both zero-based and one-based candidates are reported; a one-pixel shift can leave both candidates within bounds.",
            "The overlay is drawn on ENVI cube row/column axes, not on the reconstructed JPG.",
            "Estimate JPG transpose/flip orientation from pixelwise correlation between the selected ENVI band and reconstructed JPG; apply that transform only for display, never to cube ROI coordinates.",
            "The JPG transform is sample-level spatial display evidence; it does not independently establish coordinate index base or reframed-image crop offsets.",
            "The paper-reported reframed dimensions may differ from stored cube dimensions. Confirm crop origin/offset and pixel-index base before cohort extraction.",
        ],
        "scientific_scope": "Header/binary structure and candidate coordinate alignment for one SWIR sample only; not full-dataset ROI validation, reflectance calibration, disease-label validation or model evaluation.",
    }
    output_json = Path(output_json)
    output_json.parent.mkdir(parents=True, exist_ok=True)
    output_json.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--header", type=Path, required=True)
    parser.add_argument("--image", type=Path, required=True)
    parser.add_argument("--coordinates-dir", type=Path, required=True)
    parser.add_argument("--modality", choices=["VNIR", "SWIR"], required=True)
    parser.add_argument("--config", type=Path, default=Path("config/dataset.yaml"))
    parser.add_argument("--output-json", type=Path, required=True)
    parser.add_argument("--output-overlay", type=Path, required=True)
    parser.add_argument("--output-jpg-overlay", type=Path, default=None)
    parser.add_argument("--target-wavelength-nm", type=float, default=994.0)
    args = parser.parse_args()
    report = audit_sample(args.header, args.image, args.coordinates_dir, args.modality,
                          args.config, args.output_json, args.output_overlay,
                          args.target_wavelength_nm, args.output_jpg_overlay)
    print(json.dumps({
        "sample_id": report["sample_id"],
        "cube_shape": report["header_report"]["shape_rows_columns_bands"],
        "binary_size_exact_match": report["binary_size_exact_match"],
        "sensor_profile_status": report["paper_sensor_profile_check"]["status"],
        "coordinate_files": len(report["coordinate_files"]),
        "all_candidate_coordinates_within_cube": report["all_candidate_coordinates_within_cube"],
        "manual_review_required": report["manual_review_required"],
        "output_json": str(args.output_json),
        "output_overlay": str(args.output_overlay),
        "output_jpg_overlay": report["jpg_overlay_path"],
    }, indent=2))

if __name__ == "__main__":
    main()
