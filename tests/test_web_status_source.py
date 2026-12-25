"""Dependency-light tests for the console's derived status and curated content.

These run in the core suite (PyYAML only) so the evidence ledger and its links
cannot silently drift even when the web extras are not installed.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from web import content, status  # noqa: E402


def test_every_gate_has_a_status_caveat_and_evidence():
    assert len(content.GATES) == 17
    statuses = {gate["status"] for gate in content.GATES}
    assert statuses == {"verified", "open", "blocked"}
    for gate in content.GATES:
        assert gate["title"] and gate["summary"] and gate["detail"]
        assert gate["caveat"], gate["id"]
        assert gate["evidence"], gate["id"]


def test_internal_doc_links_resolve():
    content._validate_links()
    slugs = {doc["slug"] for doc in status.docs_index()}
    for gate in content.GATES:
        for item in gate["evidence"]:
            if item["href"].startswith("#docs/"):
                assert item["href"].removeprefix("#docs/") in slugs


def test_config_derived_design_matches_the_verified_annotations():
    design = status.design()
    assert design["pot_count"] == 48
    assert design["genotypes"] == ["EPO_67", "EPO_68"]
    assert design["infected_per_genotype"] == design["control_per_genotype"] == 12
    assert design["grouping_unit"] == "pot_id"
    assert len(design["pot_ids"]) == 48


def test_timeline_is_reconciled_against_the_configuration():
    timeline = status.timeline()
    assert timeline["count"] == 18
    assert timeline["dpi_window"] == [-1, 20]
    assert timeline["no_acquisition_dpi"] == [1, 2, 3, 9]
    assert [entry["dpi"] for entry in timeline["dates"]] == sorted(
        entry["dpi"] for entry in timeline["dates"]
    )


def test_sensors_and_archives_are_pinned_from_configuration():
    sensors = {sensor["modality"]: sensor for sensor in status.sensors()}
    assert sensors["VNIR"]["bands"] == 216
    assert sensors["SWIR"]["bands"] == 256
    assert sensors["VNIR"]["verified_in_repo"] is False
    assert sensors["SWIR"]["verified_in_repo"] is True

    archives = {archive["filename"]: archive for archive in status.archives()}
    assert set(archives) == {"20210401.zip", "20210331.zip"}
    assert all(len(archive["md5"]) == 32 for archive in archives.values())
    assert all(archive["verified"] for archive in archives.values())


def test_roi_sweep_records_the_unresolved_registration_gate():
    shapes = {
        (entry["dpi"], shape["shape"]): shape
        for entry in content.ROI_SWEEP["dates"]
        for shape in entry["shapes"]
    }
    assert shapes[(20, "420 × 306")]["frame_valid"] == 0
    assert shapes[(20, "420 × 307")]["frame_valid"] == 14
    assert shapes[(19, "420 × 307")]["rank1"]["column_offset"] == 0
    assert "No coordinate base" in content.ROI_SWEEP["verdict"]


def test_console_notes_and_roadmap_overrides_exist():
    docs = {doc["slug"] for doc in status.docs_index()}
    assert "day22_status_and_web_console" in docs
    assert 22 in content.ROADMAP_NOTES
