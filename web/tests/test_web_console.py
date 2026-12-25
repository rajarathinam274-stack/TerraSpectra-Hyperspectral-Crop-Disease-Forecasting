"""API-level tests for the TerraSpectra research console.

These tests assert payload shape, evidence vocabulary, documentation delivery,
the guarded demo scenarios, upload handling and prediction exports. They never
assert a biological result.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

# The console extras are optional: core CI runs `pytest -q` without them and must
# skip this module instead of failing collection.
pytest.importorskip("fastapi", reason="install web/requirements.txt to run console tests")
pytest.importorskip("httpx", reason="install web/requirements.txt to run console tests")

from fastapi.testclient import TestClient  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from web.app import app  # noqa: E402
from web.synthetic import SCENARIOS, write_fixtures  # noqa: E402

client = TestClient(app)


def test_health_reports_service_identity():
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "terraspectra-console"
    assert body["version"]


def test_overview_payload_is_consistent():
    body = client.get("/api/overview").json()

    assert body["project"]["name"] == "TerraSpectra"
    assert body["meta"]["test_functions"] > 0
    assert body["meta"]["workflows"], "workflow inventory must not be empty"

    gates = body["gates"]
    summary = body["gate_summary"]
    assert summary["total"] == len(gates)
    assert summary["verified"] + summary["open"] + summary["blocked"] == summary["total"]
    assert {gate["status"] for gate in gates} <= {"verified", "open", "blocked"}
    assert all(gate["caveat"] for gate in gates), "every gate must state a caveat"
    assert all(gate["evidence"] for gate in gates), "every gate must cite evidence"

    assert body["design"]["pot_count"] == 48
    assert body["design"]["infected_per_genotype"] == 12
    assert body["design"]["control_per_genotype"] == 12
    assert len(body["design"]["pot_ids"]) == 48

    assert body["timeline"]["count"] == len(body["timeline"]["dates"]) == 18
    assert body["timeline"]["no_acquisition_dpi"] == [1, 2, 3, 9]

    sensors = {sensor["modality"]: sensor for sensor in body["sensors"]}
    assert sensors["VNIR"]["bands"] == 216
    assert sensors["SWIR"]["bands"] == 256
    assert sensors["SWIR"]["verified_in_repo"] is True
    assert sensors["VNIR"]["verified_in_repo"] is False

    archive_names = {archive["filename"] for archive in body["archives"]}
    assert archive_names == {"20210401.zip", "20210331.zip"}
    assert all(archive["verified"] for archive in body["archives"])
    assert all(len(archive["md5"]) == 32 for archive in body["archives"])

    claim_ids = {claim["id"] for claim in body["claims"]}
    assert claim_ids == {"treatment", "observed", "forecast"}


def test_overview_keeps_the_forecasting_verdict_and_blocked_gates():
    body = client.get("/api/overview").json()
    forecast = next(claim for claim in body["claims"] if claim["id"] == "forecast")
    assert forecast["verdict"] == "no-go"

    blocked = {gate["id"] for gate in body["gates"] if gate["status"] == "blocked"}
    assert {"crop-origin", "pot-date-table", "forecasting"} <= blocked


def test_roi_sweep_matches_the_recorded_cross_date_findings():
    roi = client.get("/api/overview").json()["roi"]
    findings = {
        (entry["dpi"], shape["shape"]): shape
        for entry in roi["dates"]
        for shape in entry["shapes"]
    }
    assert findings[(20, "420 × 306")]["frame_valid"] == 0
    assert findings[(19, "420 × 306")]["frame_valid"] == 0
    assert findings[(20, "420 × 307")]["frame_valid"] == 14
    assert findings[(19, "420 × 307")]["frame_valid"] == 14

    twenty = findings[(20, "420 × 307")]
    assert twenty["rank1"]["column_offset"] == 13
    assert twenty["contrast"]["positive_all_leaves"] == 14

    nineteen = findings[(19, "420 × 307")]
    assert nineteen["rank1"]["column_offset"] == 0
    assert nineteen["contrast"]["positive_all_leaves"] == 0

    assert "No coordinate base" in roi["verdict"]


def test_roadmap_covers_every_documented_day():
    roadmap = client.get("/api/overview").json()["roadmap"]
    days = [item["day"] for item in roadmap]
    assert days == sorted(days)
    assert days[0] == 1
    assert 22 in days
    assert all(item["slug"] for item in roadmap)
    assert {item["phase"]["id"] for item in roadmap} == {"foundation", "modelling", "rigour", "real-data"}


def test_docs_index_and_reader():
    index = client.get("/api/docs").json()["docs"]
    assert len(index) >= 30
    slugs = {doc["slug"] for doc in index}
    assert "day21_cross_date_roi_validation" in slugs

    record = client.get("/api/docs/day21_cross_date_roi_validation").json()
    assert record["title"].startswith("Day 21")
    assert "420 × 307" in record["markdown"]

    missing = client.get("/api/docs/does_not_exist")
    assert missing.status_code == 404
    traversal = client.get("/api/docs/..%2Fconfig%2Fdataset")
    assert traversal.status_code == 404


def test_static_console_is_served():
    response = client.get("/")
    assert response.status_code == 200
    assert "TerraSpectra" in response.text
    assert 'id="main"' in response.text


def test_clean_synthetic_scenario_is_accepted_by_the_real_guard():
    payload = client.get("/api/inference/demo?scenario=valid").json()
    assert payload["status"] == "ok"
    assert payload["synthetic"] is True
    assert payload["summary"]["rows_predicted"] == 24
    assert payload["summary"]["independent_groups"] == 24
    assert payload["summary"]["target_semantics"] == "treatment_assignment"
    assert payload["summary"]["selected_date"] == "20210401"
    assert payload["row_count"] == 24
    assert payload["download_token"]
    assert payload["probability_columns"], "synthetic classifier must expose probabilities"

    download = client.get(f"/api/inference/download/{payload['download_token']}")
    assert download.status_code == 200
    assert download.headers["content-type"].startswith("text/csv")
    assert "predicted_label" in download.text


def test_every_blocked_scenario_is_rejected_with_a_message():
    blocked = [scenario for scenario in SCENARIOS if scenario["id"] != "valid"]
    assert len(blocked) == 6
    for scenario in blocked:
        payload = client.get(f"/api/inference/demo?scenario={scenario['id']}").json()
        assert payload["status"] == "blocked", scenario["id"]
        assert payload["error"], scenario["id"]
        assert payload["scenario"]["id"] == scenario["id"]
        assert "download_token" not in payload


def test_unknown_scenario_is_rejected():
    response = client.get("/api/inference/demo?scenario=not-a-scenario")
    assert response.status_code == 404


def test_uploaded_bundle_runs_through_the_guard(tmp_path):
    model_path, input_path = write_fixtures(tmp_path)
    with model_path.open("rb") as model_handle, input_path.open("rb") as csv_handle:
        response = client.post(
            "/api/inference/run",
            files={
                "csv": ("spectra.csv", csv_handle, "text/csv"),
                "model": ("bundle.joblib", model_handle, "application/octet-stream"),
            },
            data={"date_column": "date_folder_yyyymmdd_candidate"},
        )
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["source"] == "upload"
    assert payload["synthetic"] is False
    assert payload["summary"]["rows_predicted"] == 24


def test_uploaded_bundle_with_wrong_date_is_blocked(tmp_path):
    model_path, _ = write_fixtures(tmp_path)
    _, bad_input = write_fixtures(tmp_path / "bad", scenario="wrong_date")
    with model_path.open("rb") as model_handle, bad_input.open("rb") as csv_handle:
        payload = client.post(
            "/api/inference/run",
            files={
                "csv": ("spectra.csv", csv_handle, "text/csv"),
                "model": ("bundle.joblib", model_handle, "application/octet-stream"),
            },
        ).json()
    assert payload["status"] == "blocked"
    assert "20210401" in payload["error"]


def test_upload_rejects_wrong_file_types():
    response = client.post(
        "/api/inference/run",
        files={
            "csv": ("spectra.txt", b"not,a,csv", "text/plain"),
            "model": ("bundle.joblib", b"x", "application/octet-stream"),
        },
    )
    assert response.status_code == 400


def test_expired_or_unknown_prediction_export_is_404():
    assert client.get("/api/inference/download/deadbeef").status_code == 404


@pytest.mark.parametrize("path", ["/api/overview", "/api/docs", "/api/health"])
def test_api_responses_are_json(path):
    response = client.get(path)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/json")
