"""Regression tests for Assignment history's closed recursive public DTO."""
import json
import os
import sqlite3
import sys
import uuid
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).parent))
import student_lab
from main import app


def poison_tree():
    poison = {key: "POISON-" + key for key in (
        "clean_reference", "clean_reference_metrics", "ber_theoretical", "theoretical_ber",
        "paired_clean", "paired_clean_iq", "initial_data", "answer_key", "private_corrected",
        "seed", "hidden_scenario")}
    deep = {"a": {"b": {"c": {"d": {"e": poison}}}}}
    return {
        "mode": "assignment", "lab_id": "lab-poison", "lab_code": "stage05",
        "parameters": {"n_symbols": 4096, "eb_n0_db": 8.0, "ber_theoretical": 0.001},
        "observation": {"note": "visible note", "marks": [{"region_id": 0, "fault_type": "dc_offset", **poison}],
            "unknown_private": deep, "notes": [poison]},
        "validation": {"checks": ["paired_ber"], "results": [{"check": "paired_ber", "passed": True,
            "details": [deep, poison]}], "passed_count": 1, "total_count": 1,
            "custom_nested_object": {"array": [[poison]]}},
        "analysis": {"finding_summary": "visible finding", "metric_refs": ["before_ber"],
            "nested": [{"values": [[deep, poison]]}], "unknown_private": poison},
        "execution": {"actions": ["remove_dc"], "before": {"n_errors": 10, "n_bits": 100, "ber": 0.1},
            "after": {"n_errors": 2, "n_bits": 100, "ber": 0.02}, "hidden_scenario": poison},
        "measurements": {"i_mean": {"value": 0.25, "standard_error": 0.01, "unit": "amplitude", "unknown_private": poison},
            "phase_spectrum": {"fft_epsilon_hat": 0.02, "unambiguous_interval": [-0.25, 0.25]}},
        "decision_plan": {"actions": ["remove_dc"], "rationale": "visible rationale", "private_metrics": poison},
    }


def assert_no_poison(value):
    encoded = json.dumps(value, ensure_ascii=False).casefold()
    for key in ("clean_reference", "clean_reference_metrics", "ber_theoretical", "theoretical_ber", "paired_clean",
                "paired_clean_iq", "initial_data", "answer_key", "private_corrected", "seed", "hidden_scenario",
                "unknown_private", "private_metrics", "hidden_reference", "secret_baseline", "custom_nested_object"):
        assert key not in encoded


def test_assignment_schema_drops_nested_poison_and_preserves_public_controls():
    source = poison_tree()
    dto = student_lab._assignment_public_projection(source)
    assert_no_poison(dto)
    assert dto["observation"]["note"] == "visible note"
    assert dto["observation"]["marks"] == [{"region_id": 0, "fault_type": "dc_offset"}]
    assert dto["validation"]["results"] == [{"check": "paired_ber", "passed": True}]
    assert dto["analysis"]["finding_summary"] == "visible finding"
    assert dto["execution"]["after"]["ber"] == 0.02
    assert dto["parameters"] == {"n_symbols": 4096, "eb_n0_db": 8.0}
    assert dto["measurements"]["i_mean"]["standard_error"] == 0.01
    assert dto["measurements"]["phase_spectrum"]["unambiguous_interval"] == [-0.25, 0.25]
    assert dto["mode"] == "assignment" and dto["operation_log"] == []


def test_assignment_history_projection_uses_isolated_memory_sqlite():
    source = poison_tree()
    with sqlite3.connect(":memory:") as connection:
        connection.execute("CREATE TABLE submissions(snapshot_json TEXT NOT NULL)")
        connection.execute("INSERT INTO submissions(snapshot_json) VALUES (?)", (json.dumps(source),))
        row = connection.execute("SELECT snapshot_json AS internal_snapshot FROM submissions").fetchone()
    dto = student_lab._assignment_public_projection(json.loads(row[0]))
    assert_no_poison(dto)
    assert dto["execution"]["after"]["ber"] == 0.02


def test_assignment_project_fails_closed_for_invalid_shapes_and_mode():
    for value in (None, [], "bad", {"mode": "practice"}, {"mode": "assignment", "validation": []},
                  {"mode": "assignment", "analysis": {"metric_refs": "not-an-array"}}):
        try:
            student_lab._assignment_public_projection(value)
        except (student_lab._AssignmentSnapshotInvalid, TypeError):
            pass
        else:
            raise AssertionError(f"invalid historical shape accepted: {value!r}")


def test_assignment_history_real_api_and_grade_list(tmp_path, monkeypatch):
    monkeypatch.setenv("COMMDOC_DATA_DIR", str(tmp_path))
    with TestClient(app) as client:
        registered = client.post("/api/student/register", json={"student_id": "nested-api", "display_name": "学生",
            "password": "CommDoctor-Test-Password-2026"})
        assert registered.status_code == 200
        started = client.post("/api/stage05/labs/start", json={"mode": "assignment"})
        assert started.status_code == 200, started.text
        owner = "nested-api"
        submission_id = str(uuid.uuid4())
        snapshot = poison_tree()
        with student_lab._database(write=True) as connection:
            connection.execute("INSERT INTO submissions(submission_id, student_id, lab_id, lab_code, mode, attempt_number, total_score, dimension_scores_json, outcome, snapshot_json, submitted_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (submission_id, owner, started.json()["lab_id"], "stage05", "assignment", 1, 0.0, "{}", "improved",
                 student_lab._json(snapshot), "2026-12-16T00:00:00Z"))
        statements = []
        original_connect = student_lab.sqlite3.connect
        def traced_connect(*args, **kwargs):
            connection = original_connect(*args, **kwargs)
            connection.set_trace_callback(statements.append)
            return connection
        monkeypatch.setattr(student_lab.sqlite3, "connect", traced_connect)
        listing = client.get("/api/student/grades")
        assert listing.status_code == 200
        details = client.get(f"/api/student/grades/{submission_id}")
        assert details.status_code == 200, details.text
        body = details.json()
        assert_no_poison(body)
        assert body["status"] == "POLICY_APPROVAL_PENDING" and body["total_score"] is None
        assert body["snapshot"]["analysis"]["finding_summary"] == "visible finding"
        evidence_dir = os.environ.get("STAGE05_R2_EVIDENCE_DIR")
        if evidence_dir:
            destination = Path(evidence_dir)
            destination.mkdir(parents=True, exist_ok=True)
            (destination / "api_grade_list_request.json").write_text(json.dumps({"method": "GET", "path": "/api/student/grades"}, ensure_ascii=False, indent=2), encoding="utf-8")
            (destination / "api_grade_list_response.json").write_text(listing.text, encoding="utf-8")
            (destination / "api_assignment_detail_request.json").write_text(json.dumps({"method": "GET", "path": f"/api/student/grades/{submission_id}"}, ensure_ascii=False, indent=2), encoding="utf-8")
            (destination / "api_assignment_detail_response.json").write_text(details.text, encoding="utf-8")
            (destination / "poison_input.json").write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
            statements_of_interest = [sql for sql in statements if "from submissions" in sql.casefold()]
            (destination / "sql_trace_actual.txt").write_text("\n---\n".join(statements_of_interest), encoding="utf-8")

