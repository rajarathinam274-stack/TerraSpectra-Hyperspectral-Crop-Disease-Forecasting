import numpy as np

from scripts.audit_roi_registration import (
    compare_jpg_spatial_axes,
    coordinate_candidate_audit,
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
