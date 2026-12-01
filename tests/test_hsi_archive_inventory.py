import hashlib
from pathlib import Path
import zipfile

import pytest

from scripts import inspect_selected_hsi_archive as inventory_module
from scripts.inspect_selected_hsi_archive import (
    download_and_verify,
    download_once,
    fetch_dataset_metadata,
    inventory_zip,
    selected_archive,
    stream_download,
    verify_integrity,
)


class FakeResponse:
    """Minimal stand-in for requests.Response used by the download helpers."""

    def __init__(self, status_code, payload, chunk_size=4):
        self.status_code = status_code
        self._payload = payload
        self._chunk_size = chunk_size

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        return False

    def raise_for_status(self):
        return None

    def iter_content(self, chunk_size=1):
        for start in range(0, len(self._payload), self._chunk_size):
            yield self._payload[start:start + self._chunk_size]


def test_selected_archive_reads_root_hsi_section():
    config = {"hsi": {"selected_archive_inventory": {
        "file_id": 398067, "filename": "20210401.zip", "directory_label": "Data/SWIR",
        "filesize": 1773701391, "md5": "eceb22056ce83599add42305920c1500"
    }}}
    assert selected_archive(config)["filename"] == "20210401.zip"


def test_archive_integrity_requires_size_and_md5():
    result = {"bytes": 10, "md5": "abc123"}
    verify_integrity(result, 10, "abc123")
    with pytest.raises(IOError, match="size mismatch"):
        verify_integrity(result, 11, "abc123")
    with pytest.raises(IOError, match="MD5 mismatch"):
        verify_integrity(result, 10, "different")


def test_zip_inventory_counts_extensions_and_bytes(tmp_path):
    path = tmp_path / "sample.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("pot_01/image.hdr", "header")
        archive.writestr("pot_01/image.hyspex", b"12345")
        archive.writestr("pot_01/leaf.csv", "row,col\\n1,2\\n")
        archive.writestr("pot_01/reconstructed.jpg", b"jpg")
    inventory = inventory_zip(path)
    assert inventory["file_count"] == 4
    assert inventory["extension_counts"] == {".csv": 1, ".hdr": 1, ".hyspex": 1, ".jpg": 1}
    assert inventory["total_uncompressed_bytes"] > 0
    assert {entry["path"] for entry in inventory["entries"]} == {
        "pot_01/image.hdr", "pot_01/image.hyspex", "pot_01/leaf.csv", "pot_01/reconstructed.jpg"
    }


def test_download_once_resumes_partial_file_with_range_request(tmp_path, monkeypatch):
    path = tmp_path / "archive.zip"
    path.write_bytes(b"0123")
    remainder = b"456789"
    captured = {}

    def fake_get(url, headers=None, timeout=None, stream=None):
        captured["url"] = url
        captured["headers"] = headers
        return FakeResponse(206, remainder)

    monkeypatch.setattr(inventory_module.requests, "get", fake_get)
    download_once("https://example.test/archive.zip", path, expected_bytes=len(b"0123456789"))

    assert captured["headers"] == {"Range": "bytes=4-"}
    assert path.read_bytes() == b"0123456789"


def test_download_once_restarts_when_server_ignores_range(tmp_path, monkeypatch):
    path = tmp_path / "archive.zip"
    path.write_bytes(b"stale")

    monkeypatch.setattr(
        inventory_module.requests,
        "get",
        lambda url, headers=None, timeout=None, stream=None: FakeResponse(200, b"fresh-bytes"),
    )
    download_once("https://example.test/archive.zip", path, expected_bytes=len(b"fresh-bytes"))

    assert path.read_bytes() == b"fresh-bytes"


def test_download_once_rejects_truncated_stream(tmp_path, monkeypatch):
    path = tmp_path / "archive.zip"

    monkeypatch.setattr(
        inventory_module.requests,
        "get",
        lambda url, headers=None, timeout=None, stream=None: FakeResponse(200, b"abc"),
    )
    with pytest.raises(IOError, match="closed early"):
        download_once("https://example.test/archive.zip", path, expected_bytes=10)


def test_stream_download_retries_then_hashes_completed_file(tmp_path, monkeypatch):
    path = tmp_path / "archive.zip"
    payload = b"verified-archive-bytes"
    attempts = []

    def flaky_download(url, destination, expected_bytes=None):
        attempts.append(url)
        if len(attempts) < 3:
            raise IOError("connection reset by peer")
        destination.write_bytes(payload)

    monkeypatch.setattr(inventory_module, "download_once", flaky_download)
    monkeypatch.setattr(inventory_module.time, "sleep", lambda _seconds: None)

    result = stream_download("https://example.test/archive.zip", path, expected_bytes=len(payload))

    assert len(attempts) == 3
    assert result["bytes"] == len(payload)
    assert result["md5"] == hashlib.md5(payload).hexdigest()
    assert result["sha256"] == hashlib.sha256(payload).hexdigest()


def test_stream_download_raises_after_last_attempt(tmp_path, monkeypatch):
    path = tmp_path / "archive.zip"
    attempts = []

    def failing_download(url, destination, expected_bytes=None):
        attempts.append(url)
        raise IOError("stream stalled")

    monkeypatch.setattr(inventory_module, "download_once", failing_download)
    monkeypatch.setattr(inventory_module.time, "sleep", lambda _seconds: None)

    with pytest.raises(IOError, match="stream stalled"):
        stream_download("https://example.test/archive.zip", path, attempts=3)
    assert len(attempts) == 3


def test_fetch_dataset_metadata_retries_transient_failures(monkeypatch):
    calls = []

    class FakeJSONResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {"data": {"latestVersion": {"versionNumber": 1}}}

    def fake_get(url, **kwargs):
        calls.append(url)
        if len(calls) < 2:
            raise inventory_module.requests.RequestException("temporary failure")
        return FakeJSONResponse()

    monkeypatch.setattr(inventory_module.requests, "get", fake_get)
    monkeypatch.setattr(inventory_module.time, "sleep", lambda _seconds: None)

    payload = fetch_dataset_metadata("https://api.test", "doi:10.57745/WVP0FJ")

    assert len(calls) == 2
    assert payload["data"]["latestVersion"]["versionNumber"] == 1


def test_download_and_verify_redownloads_a_corrupt_transfer(tmp_path, monkeypatch):
    path = tmp_path / "archive.zip"
    expected = b"trusted-archive-bytes"
    digests = [
        {"bytes": len(expected), "md5": "0" * 32, "sha256": "0" * 64},
        {"bytes": len(expected), "md5": hashlib.md5(expected).hexdigest(), "sha256": hashlib.sha256(expected).hexdigest()},
    ]

    def fake_stream_download(url, destination, expected_bytes=None, attempts=4):
        destination.write_bytes(expected)
        return digests.pop(0)

    monkeypatch.setattr(inventory_module, "stream_download", fake_stream_download)

    result = download_and_verify("https://example.test/archive.zip", path, len(expected),
                                 hashlib.md5(expected).hexdigest())

    assert result["md5"] == hashlib.md5(expected).hexdigest()
    assert digests == []


def test_download_and_verify_raises_after_repeated_corruption(tmp_path, monkeypatch):
    path = tmp_path / "archive.zip"
    payload = b"corrupt"
    calls = []

    def fake_stream_download(url, destination, expected_bytes=None, attempts=4):
        calls.append(url)
        destination.write_bytes(payload)
        return {"bytes": len(payload), "md5": hashlib.md5(payload).hexdigest(), "sha256": "0" * 64}

    monkeypatch.setattr(inventory_module, "stream_download", fake_stream_download)

    with pytest.raises(IOError, match="MD5 mismatch"):
        download_and_verify("https://example.test/archive.zip", path, len(payload), "f" * 32, attempts=2)
    assert len(calls) == 2
    assert not path.exists()
