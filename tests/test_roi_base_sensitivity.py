import pytest

from scripts.audit_roi_base_sensitivity import compare_candidate_spectra


def test_compare_candidate_spectra_reports_one_pixel_shift_sensitivity():
    base0 = [
        {"leaf_id_within_image": "leaf1", "band_000": 10.0, "band_001": 20.0, "band_002": 30.0}
    ]
    base1 = [
        {"leaf_id_within_image": "leaf1", "band_000": 11.0, "band_001": 22.0, "band_002": 33.0}
    ]
    result = compare_candidate_spectra(base0, base1)[0]
    assert result["paired_finite_bands"] == 3
    assert result["mean_absolute_band_difference"] == pytest.approx(2.0)
    assert result["mean_relative_absolute_band_difference_percent"] == pytest.approx(10.0)
    assert result["spectral_pearson_correlation"] == pytest.approx(1.0)


def test_compare_candidate_spectra_rejects_different_leaf_sets():
    base0 = [{"leaf_id_within_image": "leaf1", "band_000": 10.0, "band_001": 20.0}]
    base1 = [{"leaf_id_within_image": "leaf2", "band_000": 10.0, "band_001": 20.0}]
    with pytest.raises(ValueError, match="same leaf IDs"):
        compare_candidate_spectra(base0, base1)


def test_compare_candidate_spectra_rejects_different_band_columns():
    base0 = [{"leaf_id_within_image": "leaf1", "band_000": 10.0, "band_001": 20.0}]
    base1 = [{"leaf_id_within_image": "leaf1", "band_000": 10.0, "band_002": 20.0}]
    with pytest.raises(ValueError, match="band columns differ"):
        compare_candidate_spectra(base0, base1)
