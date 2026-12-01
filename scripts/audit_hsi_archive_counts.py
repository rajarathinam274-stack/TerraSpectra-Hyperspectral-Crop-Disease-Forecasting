"""Reconcile ZIP leaf-coordinate file counts with the source SWIR acquisition table."""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path, PurePosixPath

import yaml

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "config" / "dataset.yaml"
INVENTORY_PATH = ROOT / "data" / "hsi_inventory" / "zip_inventory.json"
SWIR_TABLE_PATH = ROOT / "data" / "metadata" / "SWIR_data.csv"
OUTPUT_PATH = ROOT / "data" / "hsi_inventory" / "sample_count_reconciliation.json"


def parse_count(value: str) -> tuple[str, int | None]:
    value = value.strip()
    if not value:
        return "no_acquisition", None
    if value.upper() in {"NA", "N/A"}:
        return "technical_missing", None
    if not re.fullmatch(r"\d+", value):
        raise ValueError(f"Unexpected acquisition count cell: {value!r}")
    return "observed_count", int(value)


def parse_swir_count_table(path: Path) -> dict[tuple[str, str], dict]:
    """Parse the publisher's two-header-row, CP1252, semicolon SWIR table."""
    with path.open("r", encoding="cp1252", newline="") as handle:
        rows = list(csv.reader(handle, delimiter=";"))

    header_index = next(
        (i for i, row in enumerate(rows) if any("Date (dpi)" in cell for cell in row)),
        None,
    )
    if header_index is None or header_index + 2 >= len(rows):
        raise ValueError("Could not locate the SWIR Date (dpi) and pot table headers")

    dpi_header = rows[header_index]
    side_header = rows[header_index + 1]
    dpi_columns = []
    for col in range(3, len(dpi_header), 2):
        raw_dpi = dpi_header[col].strip() if col < len(dpi_header) else ""
        if not raw_dpi:
            continue
        try:
            dpi = int(raw_dpi)
        except ValueError as error:
            raise ValueError(f"Invalid DPI header at column {col}: {raw_dpi!r}") from error
        if col + 1 >= len(side_header):
            raise ValueError("SWIR side header is missing a paired G/D column")
        side_a = side_header[col].strip().split()[0].split(".")[0]
        side_b = side_header[col + 1].strip().split()[0].split(".")[0]
        if (side_a, side_b) != ("G", "D"):
            raise ValueError(f"Expected G/D pair at DPI {dpi}, found {(side_a, side_b)}")
        dpi_columns.append((dpi, col, col + 1))

    records: dict[tuple[str, str], dict] = {}
    for row in rows[header_index + 2:]:
        if len(row) < 3 or not re.fullmatch(r"\d{1,2}", row[0].strip()):
            continue
        pot_id = row[0].strip().zfill(2)
        for dpi, g_col, d_col in dpi_columns:
            for side, col in (("G", g_col), ("D", d_col)):
                raw = row[col] if col < len(row) else ""
                status, count = parse_count(raw)
                key = (pot_id, side, dpi)
                if key in records:
                    raise ValueError(f"Duplicate pot/side/DPI record: {key}")
                records[key] = {
                    "pot_id": pot_id,
                    "side": side,
                    "dpi": dpi,
                    "genotype": row[1].strip(),
                    "treatment_assignment": row[2].strip(),
                    "status": status,
                    "leaf_count": count,
                }
    if not records:
        raise ValueError("No pot/DPI/side acquisition records parsed from SWIR table")
    return records


def inventory_leaf_csv_counts(inventory: dict, date_folder: str) -> tuple[dict[str, int], set[str]]:
    counts: dict[str, int] = {}
    folders: set[str] = set()
    for entry in inventory.get("entries", []):
        path = PurePosixPath(entry["path"])
        if len(path.parts) != 3 or path.parts[0] != date_folder:
            continue
        folder = path.parts[1]
        if not re.fullmatch(r"\d{2}_[GD]", folder):
            continue
        folders.add(folder)
        if re.fullmatch(re.escape(folder) + r"_leaf\d+\.csv", path.name):
            counts[folder] = counts.get(folder, 0) + 1
    return counts, folders


def reconcile_archive_counts(config: dict, inventory: dict, swir_table: dict) -> dict:
    selection = config.get("hsi", {}).get("selected_archive_inventory", {})
    date_folder = str(inventory.get("date_folder", ""))
    if not date_folder or date_folder != str(selection.get("date_folder", "")):
        raise ValueError("Inventory date folder does not match the pinned archive selection")
    if inventory.get("source_file_id") != selection.get("file_id"):
        raise ValueError("Inventory Dataverse file ID does not match the pinned archive")
    if inventory.get("directory_label") != "Data/SWIR":
        raise ValueError("This reconciliation expects a SWIR archive inventory")
    mapping_status = str(selection.get("date_to_dpi_mapping_status", ""))
    if not mapping_status.startswith("verified"):
        raise ValueError("Calendar-date-to-DPI mapping is not marked verified in config")
    dpi = config.get("experimental_design", {}).get("acquisition_date_to_dpi", {}).get(date_folder)
    if dpi is None:
        raise ValueError(f"No verified DPI mapping configured for {date_folder}")

    counts, folders = inventory_leaf_csv_counts(inventory, date_folder)
    discrepancies = []
    compared = 0
    observed = 0
    matched_observed = 0
    no_acquisition = 0
    technical_missing = 0
    matched_nonacquisition = 0
    expected_folders = set()

    for (pot_id, side, record_dpi), record in sorted(swir_table.items()):
        if record_dpi != int(dpi):
            continue
        compared += 1
        folder = f"{pot_id}_{side}"
        if record["status"] == "observed_count":
            observed += 1
            expected_folders.add(folder)
            actual = counts.get(folder, 0)
            if folder in folders and actual == record["leaf_count"]:
                matched_observed += 1
            else:
                discrepancies.append({
                    "pot_id": pot_id, "side": side, "dpi": int(dpi),
                    "expected_status": "observed_count",
                    "expected_leaf_count": record["leaf_count"],
                    "inventory_folder_present": folder in folders,
                    "inventory_leaf_csv_count": actual,
                })
        elif record["status"] == "no_acquisition":
            no_acquisition += 1
            if folder in folders:
                discrepancies.append({
                    "pot_id": pot_id, "side": side, "dpi": int(dpi),
                    "expected_status": "no_acquisition",
                    "inventory_folder_present": True,
                    "inventory_leaf_csv_count": counts.get(folder, 0),
                })
            else:
                matched_nonacquisition += 1
        elif record["status"] == "technical_missing":
            technical_missing += 1
            if folder in folders:
                discrepancies.append({
                    "pot_id": pot_id, "side": side, "dpi": int(dpi),
                    "expected_status": "technical_missing",
                    "inventory_folder_present": True,
                    "inventory_leaf_csv_count": counts.get(folder, 0),
                })
            else:
                matched_nonacquisition += 1

    unexpected_folders = sorted(folders - expected_folders)
    if unexpected_folders:
        discrepancies.append({"unexpected_inventory_folders": unexpected_folders})

    return {
        "dataset_doi": config["dataset"]["doi"],
        "modality": "SWIR",
        "source_file_id": inventory["source_file_id"],
        "source_filename": inventory["source_filename"],
        "date_folder": date_folder,
        "dpi": int(dpi),
        "calendar_to_dpi_mapping_status": mapping_status,
        "table_cells_compared": compared,
        "observed_count_cells": observed,
        "matched_observed_count_cells": matched_observed,
        "no_acquisition_cells": no_acquisition,
        "technical_missing_cells": technical_missing,
        "matched_nonacquisition_cells": matched_nonacquisition,
        "inventory_pot_side_folders": len(folders),
        "inventory_leaf_coordinate_csv_total": sum(counts.values()),
        "discrepancy_count": len(discrepancies),
        "discrepancies": discrepancies,
        "status": "matched" if not discrepancies else "mismatch",
        "scientific_scope": "Archive leaf-coordinate CSV file counts reconciled against the source SWIR pot/DPI/side count table. This does not validate CSV coordinate values, ROI registration, disease status, reflectance calibration or spectral values.",
    }


def main() -> None:
    with CONFIG_PATH.open("r", encoding="utf-8") as handle:
        config = yaml.safe_load(handle)
    inventory = json.loads(INVENTORY_PATH.read_text(encoding="utf-8"))
    table = parse_swir_count_table(SWIR_TABLE_PATH)
    result = reconcile_archive_counts(config, inventory, table)
    OUTPUT_PATH.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(
        f"SWIR archive count reconciliation: {result['status']} — "
        f"{result['matched_observed_count_cells']}/{result['observed_count_cells']} "
        f"observed cells matched; {result['discrepancy_count']} discrepancies"
    )


if __name__ == "__main__":
    main()
