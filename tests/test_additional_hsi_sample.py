from copy import deepcopy
import pytest
from scripts.inspect_additional_hsi_sample import build_reconciliation_config, select_additional_archive


def sample_config():
    return {
        "dataset": {"doi": "10.57745/WVP0FJ"},
        "experimental_design": {"acquisition_date_to_dpi": {"20210331": 19}},
        "hsi": {"additional_reconnaissance_archives": {"20210331": {
            "filename": "20210331.zip",
            "directory_label": "Data/SWIR",
            "file_id": 398066,
            "filesize": 1774392303,
            "md5": "6d9c76ce74a77f2f0460fa15eeee4971",
            "date_folder": "20210331",
            "date_to_dpi_mapping_status": "verified_from_paper_experimental_timetable_and_annotation_DPI_row",
            "sample": {"archive_member_directory": "20210331/14_G", "sample_id": "14_G", "max_total_bytes": 150000000},
        }}},
    }


def test_select_additional_archive_returns_pinned_archive_and_validated_sample():
    selection, sample = select_additional_archive(sample_config(), "20210331")
    assert selection["file_id"] == 398066
    assert selection["filename"] == "20210331.zip"
    assert sample["archive_member_directory"] == "20210331/14_G"
    assert sample["sample_id"] == "14_G"


def test_build_reconciliation_config_does_not_mutate_primary_selection():
    config = sample_config()
    config["hsi"]["selected_archive_inventory"] = {"file_id": 398067}
    selection, _ = select_additional_archive(config, "20210331")
    derived = build_reconciliation_config(config, selection)
    assert derived["hsi"]["selected_archive_inventory"]["file_id"] == 398066
    assert config["hsi"]["selected_archive_inventory"]["file_id"] == 398067


def test_select_additional_archive_rejects_unknown_key():
    with pytest.raises(KeyError, match="Unknown additional"):
        select_additional_archive(sample_config(), "20990101")
