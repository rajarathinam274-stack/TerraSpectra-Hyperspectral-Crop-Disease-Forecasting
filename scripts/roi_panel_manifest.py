"""Build a fail-closed, allow-listed manifest for the eight SWIR ROI acquisitions.

This module validates provenance and sample paths only. It does not download data,
choose ROI geometry, or assert that registration has been established.
"""
from __future__ import annotations

from copy import deepcopy
from pathlib import PurePosixPath
import re

EXPECTED_PANEL = {
    "20210331": {"14_G", "18_G", "20_G", "22_G"},
    "20210401": {"14_G", "18_G", "20_G", "22_G"},
}


def build_roi_panel_manifest(config: dict) -> list[dict]:
    """Return eight pinned archive/sample records or fail closed.

    Archive metadata is taken from the two already-pinned config records.
    Sample identities are an explicit allow-list, never inferred from ZIP paths.
    """
    hsi = config.get("hsi", {})
    archives = {
        "20210331": hsi.get("additional_reconnaissance_archives", {}).get("20210331"),
        "20210401": hsi.get("selected_archive_inventory"),
    }
    expected_ids = {"20210331": 398066, "20210401": 398067}
    expected_md5 = {
        "20210331": "6d9c76ce74a77f2f0460fa15eeee4971",
        "20210401": "eceb22056ce83599add42305920c1500",
    }
    date_to_dpi = config.get("experimental_design", {}).get("acquisition_date_to_dpi", {})
    records: list[dict] = []

    for date_folder, sample_ids in EXPECTED_PANEL.items():
        archive = archives[date_folder]
        if not isinstance(archive, dict):
            raise ValueError(f"Missing pinned SWIR archive configuration for {date_folder}")
        required = {"file_id", "filename", "directory_label", "filesize", "md5", "date_folder"}
        missing = required - set(archive)
        if missing:
            raise ValueError(f"{date_folder}: missing archive fields: {', '.join(sorted(missing))}")
        if archive["file_id"] != expected_ids[date_folder]:
            raise ValueError(f"{date_folder}: unexpected Dataverse file ID")
        if str(archive["md5"]).lower() != expected_md5[date_folder]:
            raise ValueError(f"{date_folder}: unexpected pinned MD5")
        if archive["directory_label"] != "Data/SWIR" or archive["date_folder"] != date_folder:
            raise ValueError(f"{date_folder}: archive modality/date provenance mismatch")
        dpi = date_to_dpi.get(date_folder)
        if dpi not in (19, 20):
            raise ValueError(f"{date_folder}: acquisition date-to-DPI mapping is not verified")
        if int(archive["filesize"]) <= 0:
            raise ValueError(f"{date_folder}: invalid archive byte size")

        for sample_id in sorted(sample_ids, key=lambda value: int(value.split("_")[0])):
            if not re.fullmatch(r"(14|18|20|22)_G", sample_id):
                raise ValueError(f"Sample is outside the approved panel: {sample_id}")
            member = PurePosixPath(date_folder) / sample_id
            sample = {
                "archive_member_directory": str(member),
                "sample_id": sample_id,
                "max_total_bytes": 150_000_000,
            }
            records.append({
                "date_folder": date_folder,
                "dpi": dpi,
                "archive": {key: archive[key] for key in sorted(required)},
                "sample": sample,
                "scientific_scope": "allow-listed acquisition for spatial-registration validation only; treatment assignment is not a disease outcome",
            })

    if len(records) != 8:
        raise AssertionError(f"Internal panel error: expected 8 records, got {len(records)}")
    return records
