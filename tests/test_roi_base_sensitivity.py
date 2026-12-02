import pytest

from scripts.audit_roi_base_sensitivity import compare_candidate_spectra, resolve_acquisition_date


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



def test_resolve_acquisition_date_uses_nested_sample_path_before_primary_config():
    config = {
        "experimental_design": {"acquisition_date_to_dpi": {"20210331": 19, "20210401": 20}},
        "hsi": {"selected_archive_inventory": {"date_folder": "20210401"}},
    }
    date_folder, dpi, source = resolve_acquisition_date(
        "data/hsi_reconnaissance/20210331/14_G/14_G.hdr", config
    )
    assert (date_folder, dpi, source) == ("20210331", 19, "sample_path_parent")


def test_resolve_acquisition_date_falls_back_for_flat_primary_sample_path():
    config = {
        "experimental_design": {"acquisition_date_to_dpi": {"20210401": 20}},
        "hsi": {"selected_archive_inventory": {"date_folder": "20210401"}},
    }
    date_folder, dpi, source = resolve_acquisition_date(
        "data/hsi_sample/14_G.hdr", config
    )
    assert (date_folder, dpi, source) == ("20210401", 20, "configured_primary_archive_fallback")


def test_resolve_acquisition_date_accepts_explicit_override():
    config = {
        "experimental_design": {"acquisition_date_to_dpi": {"20210331": 19, "20210401": 20}},
        "hsi": {"selected_archive_inventory": {"date_folder": "20210401"}},
    }
    date_folder, dpi, source = resolve_acquisition_date(
        "data/hsi_sample/14_G.hdr", config, override="20210331"
    )
    assert (date_folder, dpi, source) == ("20210331", 19, "explicit_cli_override")


def test_resolve_acquisition_date_rejects_unmapped_date():
    config = {
        "experimental_design": {"acquisition_date_to_dpi": {"20210401": 20}},
        "hsi": {"selected_archive_inventory": {"date_folder": "20210401"}},
    }
    with pytest.raises(ValueError, match="No verified DPI mapping"):
        resolve_acquisition_date("data/hsi_sample/14_G.hdr", config, override="20210331")
