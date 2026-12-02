"""Acquire one additional dated SWIR sample and run archive/count reconciliation."""
from __future__ import annotations
import argparse
import copy
import json
import tempfile
from datetime import datetime, timezone
from pathlib import Path
import yaml
try:
    from .audit_hsi_archive_counts import parse_swir_count_table, reconcile_archive_counts
    from .inspect_selected_hsi_archive import (
        download_and_verify, extract_selected_sample, fetch_dataset_metadata,
        find_file_record, inventory_zip, selected_sample,
    )
except ImportError:
    # Support both package imports in tests and direct execution as a script.
    from audit_hsi_archive_counts import parse_swir_count_table, reconcile_archive_counts
    from inspect_selected_hsi_archive import (
        download_and_verify, extract_selected_sample, fetch_dataset_metadata,
        find_file_record, inventory_zip, selected_sample,
    )
ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "config" / "dataset.yaml"


def load_config() -> dict:
    with CONFIG_PATH.open("r", encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def select_additional_archive(config: dict, archive_key: str) -> tuple[dict, dict]:
    records = config.get("hsi", {}).get("additional_reconnaissance_archives", {})
    if archive_key not in records:
        raise KeyError(f"Unknown additional reconnaissance archive: {archive_key}")
    record = records[archive_key]
    selection = {key: value for key, value in record.items() if key != "sample"}
    required = {"file_id", "filename", "directory_label", "filesize", "md5", "date_folder", "date_to_dpi_mapping_status"}
    missing = required - set(selection)
    if missing:
        raise ValueError("Missing pinned archive fields: " + ", ".join(sorted(missing)))
    if selection["directory_label"] != "Data/SWIR":
        raise ValueError("This workflow only supports pinned SWIR archives.")
    if not str(selection["date_to_dpi_mapping_status"]).startswith("verified"):
        raise ValueError("Archive calendar-date-to-DPI mapping must be verified.")
    sample = record.get("sample")
    if not sample:
        raise ValueError("An allow-listed sample selection is required.")
    sample_config = copy.deepcopy(config)
    sample_config.setdefault("hsi", {})["selected_sample"] = sample
    return selection, selected_sample(sample_config, selection)


def build_reconciliation_config(config: dict, selection: dict) -> dict:
    """Return a copy configured for the selected archive without mutating the main config."""
    result = copy.deepcopy(config)
    result.setdefault("hsi", {})["selected_archive_inventory"] = copy.deepcopy(selection)
    return result


def run_additional_sample_audit(config: dict, archive_key: str, output_root: Path) -> dict:
    selection, sample = select_additional_archive(config, archive_key)
    dataset = config["dataset"]
    api = dataset["dataverse_api"].rstrip("/")
    payload = fetch_dataset_metadata(api, dataset["persistent_id"])
    find_file_record(payload, selection)
    output_root = Path(output_root)
    output_root.mkdir(parents=True, exist_ok=True)
    sample_dir = output_root / sample["sample_id"]
    with tempfile.TemporaryDirectory(prefix="terraspectra-additional-swir-") as temp:
        archive_path = Path(temp) / selection["filename"]
        download = download_and_verify(
            f"{api}/access/datafile/{selection['file_id']}",
            archive_path, int(selection["filesize"]), selection["md5"],
        )
        zip_summary = inventory_zip(archive_path)
        sample_manifest = extract_selected_sample(archive_path, sample, sample_dir)
    date_folder = str(selection["date_folder"])
    zip_summary.update({
        "source_file_id": selection["file_id"],
        "source_filename": selection["filename"],
        "directory_label": selection["directory_label"],
        "archive_md5": download["md5"],
        "archive_sha256": download["sha256"],
        "archive_bytes": download["bytes"],
        "date_folder": date_folder,
        "date_to_dpi_mapping_status": selection["date_to_dpi_mapping_status"],
        "inventory_created_utc": datetime.now(timezone.utc).isoformat(),
        "full_archive_extracted": False,
        "selected_sample_extraction_performed": True,
        "selected_sample": sample,
        "sample_extracted_file_count": sample_manifest["extracted_file_count"],
        "raw_archive_retained": False,
        "scientific_scope": "One additional dated SWIR archive checksum-verified and inventoried; one allow-listed pot-side sample extracted. This does not establish cohort-wide ROI registration, reflectance calibration, disease labels or model performance.",
    })
    swir_table = parse_swir_count_table(ROOT / "data" / "metadata" / "SWIR_data.csv")
    reconciliation = reconcile_archive_counts(
        build_reconciliation_config(config, selection), zip_summary, swir_table
    )
    (output_root / "zip_inventory.json").write_text(json.dumps(zip_summary, indent=2), encoding="utf-8")
    (output_root / "sample_count_reconciliation.json").write_text(json.dumps(reconciliation, indent=2), encoding="utf-8")
    manifest = {
        "dataset_persistent_id": dataset["persistent_id"],
        "dataset_version": payload.get("data", {}).get("latestVersion", {}).get("versionNumber"),
        "selected_archive": selection,
        "download_verification": download,
        "sample_extraction": sample_manifest,
        "sample_count_reconciliation_status": reconciliation["status"],
        "sample_count_reconciliation_discrepancies": reconciliation["discrepancy_count"],
        "raw_archive_deleted_after_inventory_and_extraction": True,
        "created_utc": datetime.now(timezone.utc).isoformat(),
    }
    (output_root / "archive_download_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return {
        "archive_filename": selection["filename"],
        "archive_bytes": download["bytes"],
        "archive_md5": download["md5"],
        "archive_sha256": download["sha256"],
        "sample_id": sample["sample_id"],
        "sample_directory": str(sample_dir),
        "sample_file_count": sample_manifest["extracted_file_count"],
        "sample_roi_csv_count": sample_manifest["roi_csv_count"],
        "dpi": reconciliation["dpi"],
        "count_reconciliation_status": reconciliation["status"],
        "count_reconciliation_discrepancies": reconciliation["discrepancy_count"],
        "output_directory": str(output_root),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive-key", default="20210331")
    parser.add_argument("--output-root", type=Path, default=Path("data/hsi_reconnaissance/20210331"))
    args = parser.parse_args()
    print(json.dumps(run_additional_sample_audit(load_config(), args.archive_key, args.output_root), indent=2))


if __name__ == "__main__":
    main()
