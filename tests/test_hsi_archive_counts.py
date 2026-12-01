import csv
from pathlib import Path

import pytest

from scripts.audit_hsi_archive_counts import (
    parse_swir_count_table,
    reconcile_archive_counts,
)


def write_swir_table(path: Path) -> None:
    rows = [
        ["Table: SWIR counts"],
        ["", "", "Date (dpi) [1]", "20", ""],
        ["Pot [2]", "Genotype [3]", "Treatment [4]", "G [5]", "D [6]"],
        ["01", "EPO_67", "Infected", "2", "1"],
        ["02", "EPO_67", "Non-infected", "", "NA"],
    ]
    with path.open("w", encoding="cp1252", newline="") as handle:
        csv.writer(handle, delimiter=";").writerows(rows)


def test_parse_swir_table_preserves_count_and_missing_statuses(tmp_path):
    path = tmp_path / "SWIR_data.csv"
    write_swir_table(path)
    table = parse_swir_count_table(path)

    assert table[("01", "G", 20)]["leaf_count"] == 2
    assert table[("01", "D", 20)]["leaf_count"] == 1
    assert table[("02", "G", 20)]["status"] == "no_acquisition"
    assert table[("02", "D", 20)]["status"] == "technical_missing"


def test_reconcile_archive_counts_matches_all_table_cells():
    config = {
        "dataset": {"doi": "10.57745/WVP0FJ"},
        "experimental_design": {"acquisition_date_to_dpi": {"20210401": 20}},
        "hsi": {"selected_archive_inventory": {
            "file_id": 398067,
            "date_folder": "20210401",
            "date_to_dpi_mapping_status": "verified_from_paper_timetable",
        }},
    }
    inventory = {
        "source_file_id": 398067,
        "source_filename": "20210401.zip",
        "directory_label": "Data/SWIR",
        "date_folder": "20210401",
        "entries": [
            {"path": "20210401/01_G/01_G.hdr"},
            {"path": "20210401/01_G/01_G_leaf1.csv"},
            {"path": "20210401/01_G/01_G_leaf2.csv"},
            {"path": "20210401/01_D/01_D.hdr"},
            {"path": "20210401/01_D/01_D_leaf1.csv"},
        ],
    }
    table = {
        ("01", "G", 20): {"pot_id": "01", "side": "G", "dpi": 20, "status": "observed_count", "leaf_count": 2},
        ("01", "D", 20): {"pot_id": "01", "side": "D", "dpi": 20, "status": "observed_count", "leaf_count": 1},
        ("02", "G", 20): {"pot_id": "02", "side": "G", "dpi": 20, "status": "no_acquisition", "leaf_count": None},
        ("02", "D", 20): {"pot_id": "02", "side": "D", "dpi": 20, "status": "technical_missing", "leaf_count": None},
    }

    result = reconcile_archive_counts(config, inventory, table)

    assert result["status"] == "matched"
    assert result["table_cells_compared"] == 4
    assert result["matched_observed_count_cells"] == 2
    assert result["matched_nonacquisition_cells"] == 2
    assert result["inventory_leaf_coordinate_csv_total"] == 3
    assert result["discrepancy_count"] == 0


def test_reconcile_archive_counts_reports_leaf_csv_mismatch():
    config = {
        "dataset": {"doi": "10.57745/WVP0FJ"},
        "experimental_design": {"acquisition_date_to_dpi": {"20210401": 20}},
        "hsi": {"selected_archive_inventory": {
            "file_id": 398067,
            "date_folder": "20210401",
            "date_to_dpi_mapping_status": "verified_from_paper_timetable",
        }},
    }
    inventory = {
        "source_file_id": 398067,
        "source_filename": "20210401.zip",
        "directory_label": "Data/SWIR",
        "date_folder": "20210401",
        "entries": [{"path": "20210401/01_G/01_G_leaf1.csv"}],
    }
    table = {
        ("01", "G", 20): {"pot_id": "01", "side": "G", "dpi": 20, "status": "observed_count", "leaf_count": 2},
    }

    result = reconcile_archive_counts(config, inventory, table)

    assert result["status"] == "mismatch"
    assert result["discrepancy_count"] == 1
    assert result["discrepancies"][0]["inventory_leaf_csv_count"] == 1


def test_reconcile_requires_verified_calendar_mapping():
    config = {
        "dataset": {"doi": "10.57745/WVP0FJ"},
        "experimental_design": {"acquisition_date_to_dpi": {"20210401": 20}},
        "hsi": {"selected_archive_inventory": {
            "file_id": 398067,
            "date_folder": "20210401",
            "date_to_dpi_mapping_status": "provisional",
        }},
    }
    inventory = {
        "source_file_id": 398067,
        "source_filename": "20210401.zip",
        "directory_label": "Data/SWIR",
        "date_folder": "20210401",
        "entries": [],
    }
    with pytest.raises(ValueError, match="not marked verified"):
        reconcile_archive_counts(config, inventory, {})
