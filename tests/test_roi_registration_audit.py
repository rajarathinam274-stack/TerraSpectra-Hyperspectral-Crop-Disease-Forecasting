import numpy as np

from scripts.audit_roi_registration import (
    compare_jpg_spatial_axes,
    coordinate_candidate_audit,
    cube_yx_to_jpg_xy,
    estimate_jpg_cube_transform,
    nearest_wavelength_index,
)


def test_coordinate_candidate_audit_maps_and_checks_bounds():
    raw = np.array([[1, 1], [2, 3], [4, 5]], dtype=np.int64)
    mapped = raw - 1
    result = coordinate_candidate_audit(mapped, (4, 5, 2), 1)
    assert result["coordinate_base_candidate"] == 1
    assert result["all_coordinates_within_cube"] is True
    assert result["out_of_bounds_count"] == 0
    assert result["source_row_range"] == [1, 4]
    assert result["source_column_range"] == [1, 5]


def test_coordinate_candidate_audit_flags_out_of_bounds():
    mapped = np.array([[0, 0], [3, 4], [4, 1]], dtype=np.int64)
    result = coordinate_candidate_audit(mapped, (4, 5, 2), 0)
    assert result["all_coordinates_within_cube"] is False
    assert result["out_of_bounds_count"] == 1


def test_jpg_spatial_axes_detect_transposed_reconstruction():
    result = compare_jpg_spatial_axes((420, 320), (420, 320))
    assert result["jpg_array_shape_height_width"] == [320, 420]
    assert result["jpg_array_matches_cube_axes"] is False
    assert result["jpg_array_axes_swapped_relative_to_cube"] is True


def test_nearest_wavelength_index():
    assert nearest_wavelength_index([900, 994.2, 1100], 994.0) == 1



def test_cube_coordinates_map_to_transposed_jpg_axes():
    coords = np.array([[127, 1], [140, 307]], dtype=np.int64)
    mapped = cube_yx_to_jpg_xy(
        coords, (420, 320), (420, 320), transform="transpose"
    )
    assert mapped.tolist() == [[1, 127], [307, 140]]


def test_cube_coordinates_map_to_transposed_and_column_flipped_jpg_axes():
    coords = np.array([[127, 1], [140, 307]], dtype=np.int64)
    mapped = cube_yx_to_jpg_xy(
        coords, (420, 320), (420, 320), transform="transpose_flip_columns"
    )
    assert mapped.tolist() == [[127, 318], [140, 12]]


def test_cube_coordinates_map_to_same_orientation_jpg_axes():
    coords = np.array([[127, 1], [140, 307]], dtype=np.int64)
    mapped = cube_yx_to_jpg_xy(
        coords, (320, 420), (420, 320), transform="same"
    )
    assert mapped.tolist() == [[1, 127], [307, 140]]


def test_estimate_jpg_cube_transform_detects_transpose_and_column_flip():
    rng = np.random.default_rng(7)
    cube_band = rng.normal(size=(40, 30))
    # Construct JPG so JPG.T[:, ::-1] is exactly the cube band.
    jpg_gray = cube_band[:, ::-1].T
    result = estimate_jpg_cube_transform(cube_band, jpg_gray, max_shift=1)
    assert result["best_transform"] == "transpose_flip_columns"
    assert result["best_row_shift"] == 0
    assert result["best_column_shift"] == 0
    assert result["best_pearson_r"] > 0.999999


def test_cube_coordinates_reject_incompatible_jpg_dimensions():
    coords = np.array([[127, 1]], dtype=np.int64)
    try:
        cube_yx_to_jpg_xy(coords, (400, 300), (420, 320))
    except ValueError as exc:
        assert "incompatible" in str(exc)
    else:
        raise AssertionError("Expected incompatible spatial dimensions to be rejected")
