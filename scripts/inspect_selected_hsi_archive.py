"""Download one pinned HSI archive and inventory its ZIP members without extraction."""
from __future__ import annotations

import hashlib
import json
import tempfile
import time
import zipfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
import re
import stat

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



def selected_sample(config: dict, archive_selection: dict) -> dict:
    sample = config.get("hsi", {}).get("selected_sample")
    if not sample:
        raise ValueError("No hsi.selected_sample configured")
    required = {"archive_member_directory", "sample_id", "max_total_bytes"}
    missing = required - set(sample)
    if missing:
        raise ValueError("Missing selected sample fields: " + ", ".join(sorted(missing)))
    member_dir = PurePosixPath(str(sample["archive_member_directory"]))
    if member_dir.is_absolute() or any(part in {"", ".", ".."} for part in member_dir.parts):
        raise ValueError("Selected sample directory must be a safe relative ZIP path")
    if len(member_dir.parts) != 2 or member_dir.parts[0] != str(archive_selection.get("date_folder", "")):
        raise ValueError("Selected sample directory must be exactly <pinned-date-folder>/<pot_side>")
    sample_id = str(sample["sample_id"])
    if not re.fullmatch(r"[0-9]+_[GD]", sample_id) or member_dir.name != sample_id:
        raise ValueError("Selected sample_id must match its pot-side directory, e.g. 14_G")
    if int(sample["max_total_bytes"]) <= 0:
        raise ValueError("selected_sample.max_total_bytes must be positive")
    return sample


def extract_selected_sample(archive_path: Path, sample: dict, output_dir: Path) -> dict:
    """Extract one allow-listed pot-side sample and hash every extracted member."""
    member_dir = PurePosixPath(str(sample["archive_member_directory"]))
    sample_id = str(sample["sample_id"])
    allowed: dict[str, list[zipfile.ZipInfo]] = {".hdr": [], ".hyspex": [], ".jpg": [], ".csv": []}
    with zipfile.ZipFile(archive_path, "r") as archive:
        for info in archive.infolist():
            if info.is_dir() or PurePosixPath(info.filename).parent != member_dir:
                continue
            name = PurePosixPath(info.filename).name
            suffix = PurePosixPath(name).suffix.lower()
            if suffix not in allowed:
                continue
            if suffix == ".csv" and not re.fullmatch(re.escape(sample_id) + r"_leaf[0-9]+\.csv", name):
                continue
            if suffix != ".csv" and name != sample_id + suffix:
                continue
            unix_mode = (info.external_attr >> 16) & 0o170000
            if unix_mode == stat.S_IFLNK:
                raise ValueError(f"Refusing symlink member: {info.filename}")
            allowed[suffix].append(info)

        for suffix in (".hdr", ".hyspex", ".jpg"):
            if len(allowed[suffix]) != 1:
                raise ValueError(f"Expected exactly one {suffix} for {sample_id}; found {len(allowed[suffix])}")
        if not allowed[".csv"]:
            raise ValueError(f"No leaf-coordinate CSV files found for {sample_id}")
        selected = [*allowed[".hdr"], *allowed[".hyspex"], *allowed[".jpg"], *sorted(allowed[".csv"], key=lambda x: x.filename)]
        total_expected = sum(info.file_size for info in selected)
        if total_expected > int(sample["max_total_bytes"]):
            raise ValueError(f"Selected sample exceeds configured extraction limit: {total_expected} bytes")
        if output_dir.exists() and any(output_dir.iterdir()):
            raise FileExistsError(f"Sample output directory must be empty: {output_dir}")
        output_dir.mkdir(parents=True, exist_ok=True)
        records = []
        for info in selected:
            filename = PurePosixPath(info.filename).name
            destination = output_dir / filename
            digest = hashlib.sha256()
            written = 0
            with archive.open(info, "r") as source, destination.open("wb") as target:
                for chunk in iter(lambda: source.read(CHUNK_SIZE), b""):
                    target.write(chunk)
                    digest.update(chunk)
                    written += len(chunk)
            if written != info.file_size:
                raise IOError(f"Extracted byte count mismatch for {info.filename}: {written} != {info.file_size}")
            records.append({
                "archive_member": info.filename,
                "filename": filename,
                "bytes": written,
                "crc32": f"{info.CRC:08x}",
                "sha256": digest.hexdigest(),
            })
    return {
        "sample_id": sample_id,
        "archive_member_directory": str(member_dir),
        "extracted_file_count": len(records),
        "total_extracted_bytes": sum(item["bytes"] for item in records),
        "roi_csv_count": len(allowed[".csv"]),
        "files": records,
        "scientific_scope": "Selected sample bytes extracted from the checksum-verified archive; extraction alone does not validate header semantics, coordinate frame, ROI registration or reflectance calibration.",
    }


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
    sample_selection = selected_sample(config, selection)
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
        sample_manifest = extract_selected_sample(
            archive_path,
            sample_selection,
            ROOT / "data" / "hsi_sample",
        )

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
        "full_archive_extracted": False,
        "selected_sample_extraction_performed": True,
        "selected_sample": sample_selection,
        "sample_extracted_file_count": sample_manifest["extracted_file_count"],
        "raw_archive_retained": False,
        "scientific_scope": "ZIP inventory plus one allow-listed pot-side sample extraction; no spectral values, symptom labels, ROI registration or model metrics validated.",
    })
    (output_dir / "zip_inventory.json").write_text(json.dumps(zip_summary, indent=2), encoding="utf-8")
    manifest = {
        "dataset_persistent_id": dataset["persistent_id"],
        "dataset_version": payload.get("data", {}).get("latestVersion", {}).get("versionNumber"),
        "selected_archive": selection,
        "download_verification": download,
        "inventory_file": "data/hsi_inventory/zip_inventory.json",
        "archive_deleted_after_inventory_and_sample_extraction": True,
        "sample_extraction": sample_manifest,
        "created_utc": datetime.now(timezone.utc).isoformat(),
    }
    (output_dir / "archive_download_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Archive verified and inventoried: {selection['filename']} ({download['bytes']:,} bytes)")
    print(f"ZIP members: {zip_summary['file_count']}; extension counts: {zip_summary['extension_counts']}")
    print(f"Selected sample extracted: {sample_manifest['sample_id']} ({sample_manifest['total_extracted_bytes']:,} bytes; {sample_manifest['roi_csv_count']} ROI CSVs)")
    print("Raw archive was deleted; only inventory JSON and the selected sample remain.")


if __name__ == "__main__":
    main()
