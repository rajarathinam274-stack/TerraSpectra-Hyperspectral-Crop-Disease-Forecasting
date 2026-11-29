from pathlib import Path
import zipfile

import pytest

from scripts.inspect_selected_hsi_archive import inventory_zip, selected_archive, verify_integrity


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
