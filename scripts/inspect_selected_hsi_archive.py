"""Download one pinned HSI archive and inventory its ZIP members without extraction."""
from __future__ import annotations

import hashlib
import json
import tempfile
import zipfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import requests
import yaml

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "config" / "dataset.yaml"
TIMEOUT = (15, 120)
CHUNK_SIZE = 1024 * 1024


def load_config() -> dict:
    with CONFIG_PATH.open("r", encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def selected_archive(config: dict) -> dict:
    selection = config.get("hsi", {}).get("selected_archive_inventory")
    if not selection:
        raise ValueError("No hsi.selected_archive_inventory configured")
    required = {"file_id", "filename", "directory_label", "filesize", "md5"}
    missing = required - set(selection)
    if missing:
        raise ValueError("Missing selected archive fields: " + ", ".join(sorted(missing)))
    return selection


def find_file_record(payload: dict, selection: dict) -> dict:
    files = payload.get("data", {}).get("latestVersion", {}).get("files", [])
    matches = []
    for item in files:
        data_file = item.get("dataFile", {})
        if data_file.get("id") == selection["file_id"]:
            matches.append((item, data_file))
    if len(matches) != 1:
        raise RuntimeError(f"Expected exactly one Dataverse file ID match, found {len(matches)}")
    item, data_file = matches[0]
    checks = {
        "filename": data_file.get("filename"),
        "directory_label": item.get("directoryLabel", ""),
        "filesize": data_file.get("filesize"),
    }
    for field, actual in checks.items():
        if actual != selection[field]:
            raise RuntimeError(f"Pinned archive metadata drift for {field}: expected {selection[field]!r}, got {actual!r}")
    checksum = data_file.get("checksum", {})
    if str(checksum.get("type", "")).upper() != "MD5" or str(checksum.get("value", "")).lower() != str(selection["md5"]).lower():
        raise RuntimeError("Dataverse MD5 does not match the pinned archive MD5")
    return data_file


def stream_download(url: str, destination: Path) -> dict:
    md5 = hashlib.md5(usedforsecurity=False)
    sha256 = hashlib.sha256()
    size = 0
    with requests.get(url, timeout=TIMEOUT, stream=True) as response:
        response.raise_for_status()
        with destination.open("wb") as handle:
            for chunk in response.iter_content(chunk_size=CHUNK_SIZE):
                if not chunk:
                    continue
                handle.write(chunk)
                md5.update(chunk)
                sha256.update(chunk)
                size += len(chunk)
    return {"bytes": size, "md5": md5.hexdigest(), "sha256": sha256.hexdigest()}


def verify_integrity(result: dict, expected_size: int, expected_md5: str) -> None:
    if result["bytes"] != int(expected_size):
        raise IOError(f"Archive size mismatch: expected {expected_size}, got {result['bytes']}")
    if result["md5"].lower() != str(expected_md5).lower():
        raise IOError(f"Archive MD5 mismatch: expected {expected_md5}, got {result['md5']}")


def inventory_zip(path: Path) -> dict:
    entries = []
    extension_counts = Counter()
    total_uncompressed = 0
    total_compressed = 0
    with zipfile.ZipFile(path, "r") as archive:
        for info in archive.infolist():
            if info.is_dir():
                continue
            name = info.filename
            suffix = Path(name).suffix.lower() or "<none>"
            extension_counts[suffix] += 1
            total_uncompressed += info.file_size
            total_compressed += info.compress_size
            entries.append({
                "path": name,
                "bytes": info.file_size,
                "compressed_bytes": info.compress_size,
                "crc32": f"{info.CRC:08x}",
            })
    return {
        "file_count": len(entries),
        "total_uncompressed_bytes": total_uncompressed,
        "total_compressed_bytes": total_compressed,
        "extension_counts": dict(sorted(extension_counts.items())),
        "entries": entries,
    }


def main() -> None:
    config = load_config()
    dataset = config["dataset"]
    selection = selected_archive(config)
    api = dataset["dataverse_api"].rstrip("/")
    payload = requests.get(
        f"{api}/datasets/:persistentId/",
        params={"persistentId": dataset["persistent_id"]},
        headers={"Accept": "application/json"},
        timeout=TIMEOUT,
    )
    payload.raise_for_status()
    find_file_record(payload.json(), selection)

    output_dir = ROOT / "data" / "hsi_inventory"
    output_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="terraspectra-hsi-") as temp:
        archive_path = Path(temp) / selection["filename"]
        download_url = f"{api}/access/datafile/{selection['file_id']}"
        download = stream_download(download_url, archive_path)
        verify_integrity(download, selection["filesize"], selection["md5"])
        zip_summary = inventory_zip(archive_path)

    zip_summary.update({
        "source_file_id": selection["file_id"],
        "source_filename": selection["filename"],
        "directory_label": selection["directory_label"],
        "archive_md5": download["md5"],
        "archive_sha256": download["sha256"],
        "archive_bytes": download["bytes"],
        "date_folder": selection.get("date_folder"),
        "date_to_dpi_mapping_status": selection.get("date_to_dpi_mapping_status"),
        "inventory_created_utc": datetime.now(timezone.utc).isoformat(),
        "extraction_performed": False,
        "raw_archive_retained": False,
        "scientific_scope": "ZIP member inventory only; no spectra, symptom labels, ROI registration or model metrics validated.",
    })
    (output_dir / "zip_inventory.json").write_text(json.dumps(zip_summary, indent=2), encoding="utf-8")
    manifest = {
        "dataset_persistent_id": dataset["persistent_id"],
        "dataset_version": payload.json().get("data", {}).get("latestVersion", {}).get("versionNumber"),
        "selected_archive": selection,
        "download_verification": download,
        "inventory_file": "data/hsi_inventory/zip_inventory.json",
        "archive_deleted_after_inventory": True,
        "created_utc": datetime.now(timezone.utc).isoformat(),
    }
    (output_dir / "archive_download_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Archive verified and inventoried: {selection['filename']} ({download['bytes']:,} bytes)")
    print(f"ZIP members: {zip_summary['file_count']}; extension counts: {zip_summary['extension_counts']}")
    print("Raw archive was deleted; only inventory JSON outputs remain.")


if __name__ == "__main__":
    main()
