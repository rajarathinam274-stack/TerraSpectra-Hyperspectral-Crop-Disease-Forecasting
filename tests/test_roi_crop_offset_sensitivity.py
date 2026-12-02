import numpy as np
import pytest

from scripts.audit_roi_crop_offset_sensitivity import (
    derive_offset_candidates,
    rank_candidate_mappings,
    resolve_reframed_shape,
    score_roi_candidate,
)


def test_derive_offset_candidates_covers_all_nonnegative_crop_origins():
    rows, columns = derive_offset_candidates((420, 320, 256), (420, 306))
    assert list(rows) == [0]
    assert list(columns) == list(range(15))


def test_derive_offset_candidates_rejects_crop_larger_than_source():
    with pytest.raises(ValueError, match="cannot exceed"):
        derive_offset_candidates((20, 30, 4), (21, 10))


def test_offset_sweep_ranks_true_bright_roi_mapping_first():
    image = np.zeros((20, 30), dtype=np.float32)
    raw_coordinates = np.array(
        [[r + 1, c + 1] for r in range(5, 9) for c in range(1, 7)],
        dtype=np.int64,
    )
    mapped = raw_coordinates - 1 + np.array([0, 7])
    image[mapped[:, 0], mapped[:, 1]] = 100.0
    result = rank_candidate_mappings(
        image,
        {"leaf1": raw_coordinates},
        reframed_shape=(20, 10),
        row_offsets=[0],
        column_offsets=range(11),
        coordinate_bases=(1,),
        inner_dilation_iterations=1,
        outer_dilation_iterations=2,
    )
    ranked = sorted(
        [item for item in result if item["diagnostic_candidate"]],
        key=lambda item: (
            item["minimum_leaf_roi_minus_ring_intensity"],
            item["mean_leaf_roi_minus_ring_intensity"],
        ),
        reverse=True,
    )
    assert ranked[0]["column_offset_candidate"] == 7
    assert ranked[0]["diagnostic_contrast_rank"] == 1
    assert ranked[0]["candidate_valid"] is True
    assert ranked[0]["mean_leaf_roi_minus_ring_intensity"] > 0


def test_out_of_bounds_candidates_are_not_scored_as_valid():
    image = np.zeros((5, 5), dtype=np.float32)
    coords = np.array([[1, 1], [2, 6]], dtype=np.int64)
    result = score_roi_candidate(
        image, {"leaf1": coords}, (5, 5), 1, 0, 0,
        inner_dilation_iterations=1, outer_dilation_iterations=2,
    )
    assert result["source_bounds_valid"] is False
    assert result["diagnostic_candidate"] is False
    assert result["candidate_valid"] is False
    assert result["mean_leaf_roi_minus_ring_intensity"] is None


def test_reframed_bounds_violations_are_reported_not_silently_dropped():
    image = np.ones((10, 12), dtype=np.float32)
    coords = np.array([[1, 1], [2, 11]], dtype=np.int64)
    result = score_roi_candidate(
        image, {"leaf1": coords}, (10, 10), 1, 0, 0,
        inner_dilation_iterations=1, outer_dilation_iterations=2,
    )
    assert result["source_bounds_valid"] is True
    assert result["data_valid"] is True
    assert result["source_data_valid"] is True
    assert result["diagnostic_candidate"] is True
    assert result["reframed_bounds_valid"] is False
    assert result["candidate_valid"] is False
    assert result["reframed_bounds_violation_count"] == 1
    assert result["automatic_selection"] == "not_performed"


def test_invalid_roi_pixels_are_not_silently_dropped():
    image = np.ones((8, 8), dtype=np.float32)
    image[0, 0] = np.nan
    coords = np.array([[1, 1], [2, 2]], dtype=np.int64)
    result = score_roi_candidate(
        image, {"leaf1": coords}, (8, 8), 1, 0, 0,
        inner_dilation_iterations=1, outer_dilation_iterations=2,
    )
    assert result["source_bounds_valid"] is True
    assert result["data_valid"] is False
    assert result["diagnostic_candidate"] is False
    assert result["candidate_valid"] is False



def test_frame_invalid_candidates_receive_diagnostic_rank_but_are_not_valid():
    image = np.ones((10, 12), dtype=np.float32)
    coords = np.array([[1, 1], [2, 11]], dtype=np.int64)
    result = rank_candidate_mappings(
        image, {"leaf1": coords}, (10, 10),
        row_offsets=[0], column_offsets=[0], coordinate_bases=(1,),
        inner_dilation_iterations=1, outer_dilation_iterations=2,
    )
    assert len(result) == 1
    assert result[0]["diagnostic_candidate"] is True
    assert result[0]["diagnostic_contrast_rank"] == 1
    assert result[0]["reframed_bounds_valid"] is False
    assert result[0]["candidate_valid"] is False



def test_resolve_reframed_shape_uses_paper_reported_configuration():
    shape, source = resolve_reframed_shape(
        {"paper_reported_reframed_shape": [420, 306]}
    )
    assert shape == (420, 306)
    assert source == "paper_reported_config"


def test_resolve_reframed_shape_accepts_explicit_candidate_override():
    shape, source = resolve_reframed_shape(
        {"paper_reported_reframed_shape": [420, 306]},
        override=[420, 307],
    )
    assert shape == (420, 307)
    assert source == "explicit_cli_candidate_override"


def test_resolve_reframed_shape_rejects_nonpositive_override():
    with pytest.raises(ValueError, match="positive"):
        resolve_reframed_shape(
            {"paper_reported_reframed_shape": [420, 306]},
            override=[420, 0],
        )
