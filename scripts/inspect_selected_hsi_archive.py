"""Download one pinned HSI archive and inventory its ZIP members without extraction."""
from __future__ import annotations

import hashlib
import json
import tempfile
import time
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
DOWNLOAD_ATTEMPTS = 4
RETRY_BACKOFF_SECONDS = 10
PROGRESS_INTERVAL_BYTES = 256 * 1024 * 1024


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


def file_digests(path: Path) -> dict:
    """Hash a completed file once so resumed downloads stay verifiable."""
    md5 = hashlib.md5(usedforsecurity=False)
    sha256 = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(CHUNK_SIZE), b""):
            md5.update(chunk)
            sha256.update(chunk)
    return {"md5": md5.hexdigest(), "sha256": sha256.hexdigest()}


def download_once(url: str, destination: Path, expected_bytes: int | None = None) -> None:
    """Fetch the archive, resuming a partial file with an HTTP Range request."""
    offset = destination.stat().st_size if destination.exists() else 0
    if expected_bytes is not None:
        if offset == expected_bytes:
            print("Archive already complete on disk; skipping transfer", flush=True)
            return
        if offset > expected_bytes:
            # A previous attempt left more bytes than the pinned size: start over.
            offset = 0
            destination.unlink(missing_ok=True)
    headers = {"Range": f"bytes={offset}-"} if offset else {}
    with requests.get(url, headers=headers, timeout=TIMEOUT, stream=True) as response:
        response.raise_for_status()
        mode = "ab"
        if offset and response.status_code != 206:
            # Server ignored the range request: restart from the beginning.
            offset = 0
            mode = "wb"
        written = offset
        next_report = offset + PROGRESS_INTERVAL_BYTES
        print(f"Downloading {url} from byte {offset:,}", flush=True)
        with destination.open(mode) as handle:
            for chunk in response.iter_content(chunk_size=CHUNK_SIZE):
                if not chunk:
                    continue
                handle.write(chunk)
                written += len(chunk)
                if written >= next_report:
                    print(f"  ... {written:,} bytes written", flush=True)
                    next_report += PROGRESS_INTERVAL_BYTES
    if expected_bytes is not None and written < expected_bytes:
        raise IOError(f"Connection closed early at {written:,} of {expected_bytes:,} bytes")


def stream_download(
    url: str,
    destination: Path,
    expected_bytes: int | None = None,
    attempts: int = DOWNLOAD_ATTEMPTS,
) -> dict:
    """Download with bounded retries and resumption; return size and digests."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(1, attempts + 1):
        try:
            download_once(url, destination, expected_bytes)
            break
        except (requests.RequestException, OSError) as error:
            if attempt == attempts:
                raise
            delay = RETRY_BACKOFF_SECONDS * attempt
            kept = destination.stat().st_size if destination.exists() else 0
            print(
                f"Download attempt {attempt}/{attempts} failed ({error}); "
                f"retrying in {delay}s with {kept:,} bytes retained",
                flush=True,
            )
            time.sleep(delay)
    digests = file_digests(destination)
    return {"bytes": destination.stat().st_size, "md5": digests["md5"], "sha256": digests["sha256"]}


def verify_integrity(result: dict, expected_size: int, expected_md5: str) -> None:
    if result["bytes"] != int(expected_size):
        raise IOError(f"Archive size mismatch: expected {expected_size}, got {result['bytes']}")
    if result["md5"].lower() != str(expected_md5).lower():
        raise IOError(f"Archive MD5 mismatch: expected {expected_md5}, got {result['md5']}")


def download_and_verify(
    url: str,
    destination: Path,
    expected_size: int,
    expected_md5: str,
    attempts: int = 3,
) -> dict:
    """Re-download a corrupt transfer instead of failing on a single bad stream."""
    last_error: Exception | None = None
    for attempt in range(1, attempts + 1):
        result = stream_download(url, destination, expected_bytes=int(expected_size))
        try:
            verify_integrity(result, expected_size, expected_md5)
            return result
        except IOError as error:
            last_error = error
            destination.unlink(missing_ok=True)
            if attempt < attempts:
                print(
                    f"Integrity check {attempt}/{attempts} failed ({error}); discarding the file and "
                    "downloading it again",
                    flush=True,
                )
    raise last_error  # type: ignore[misc]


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


def fetch_dataset_metadata(api: str, persistent_id: str, attempts: int = DOWNLOAD_ATTEMPTS) -> dict:
    """Read the dataset record, retrying transient Dataverse/API failures."""
    for attempt in range(1, attempts + 1):
        try:
            response = requests.get(
                f"{api}/datasets/:persistentId/",
                params={"persistentId": persistent_id},
                headers={"Accept": "application/json"},
                timeout=TIMEOUT,
            )
            response.raise_for_status()
            return response.json()
        except (requests.RequestException, ValueError) as error:
            if attempt == attempts:
                raise
            delay = RETRY_BACKOFF_SECONDS * attempt
            print(f"Dataverse metadata attempt {attempt}/{attempts} failed ({error}); retrying in {delay}s", flush=True)
            time.sleep(delay)


def main() -> None:
    config = load_config()
    dataset = config["dataset"]
    selection = selected_archive(config)
    api = dataset["dataverse_api"].rstrip("/")
    payload = fetch_dataset_metadata(api, dataset["persistent_id"])
    find_file_record(payload, selection)

    output_dir = ROOT / "data" / "hsi_inventory"
    output_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="terraspectra-hsi-") as temp:
        archive_path = Path(temp) / selection["filename"]
        download_url = f"{api}/access/datafile/{selection['file_id']}"
        download = download_and_verify(
            download_url,
            archive_path,
            int(selection["filesize"]),
            selection["md5"],
        )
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
        "dataset_version": payload.get("data", {}).get("latestVersion", {}).get("versionNumber"),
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
