from copy import deepcopy

import pytest

from scripts.roi_panel_manifest import build_roi_panel_manifest


def config():
    return {
        "experimental_design": {
            "acquisition_date_to_dpi": {"20210331": 19, "20210401": 20}
        },
        "hsi": {
            "additional_reconnaissance_archives": {
                "20210331": {
                    "file_id": 398066, "filename": "20210331.zip",
                    "directory_label": "Data/SWIR", "filesize": 1774392303,
                    "md5": "6d9c76ce74a77f2f0460fa15eeee4971",
                    "date_folder": "20210331",
                }
            },
            "selected_archive_inventory": {
                "file_id": 398067, "filename": "20210401.zip",
                "directory_label": "Data/SWIR", "filesize": 1773701391,
                "md5": "eceb22056ce83599add42305920c1500",
                "date_folder": "20210401",
            },
        },
    }


def test_manifest_contains_exact_eight_date_sample_pairs():
    records = build_roi_panel_manifest(config())
    assert len(records) == 8
    assert {(r["date_folder"], r["sample"]["sample_id"]) for r in records} == {
        (date, sample)
        for date in ("20210331", "20210401")
        for sample in ("14_G", "18_G", "20_G", "22_G")
    }


def test_manifest_pins_archive_provenance_and_safe_sample_paths():
    for record in build_roi_panel_manifest(config()):
        assert record["archive"]["directory_label"] == "Data/SWIR"
        assert record["sample"]["archive_member_directory"] == (
            f'{record["date_folder"]}/{record["sample"]["sample_id"]}'
        )
        assert record["dpi"] == (19 if record["date_folder"] == "20210331" else 20)


@pytest.mark.parametrize("mutation", ["file_id", "md5", "directory_label", "date_folder", "dpi"])
def test_manifest_fails_closed_on_provenance_drift(mutation):
    cfg = config()
    if mutation == "file_id":
        cfg["hsi"]["selected_archive_inventory"]["file_id"] = 999
    elif mutation == "md5":
        cfg["hsi"]["selected_archive_inventory"]["md5"] = "0" * 32
    elif mutation == "directory_label":
        cfg["hsi"]["selected_archive_inventory"]["directory_label"] = "Data/VNIR"
    elif mutation == "date_folder":
        cfg["hsi"]["selected_archive_inventory"]["date_folder"] = "20210331"
    else:
        del cfg["experimental_design"]["acquisition_date_to_dpi"]["20210401"]
    with pytest.raises(ValueError):
        build_roi_panel_manifest(cfg)


def test_manifest_does_not_mutate_configuration():
    cfg = config()
    before = deepcopy(cfg)
    build_roi_panel_manifest(cfg)
    assert cfg == before
