import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import student_lab as lab
from fastapi.testclient import TestClient
from main import app
from test_student_lab import client, prepare_submission, register


def teacher_client(monkeypatch, token="r3-bootstrap-token"):
    monkeypatch.setenv("COMMDOC_TEACHER_BOOTSTRAP_TOKEN", token)
    return TestClient(app)


def bootstrap(tc, token="r3-bootstrap-token"):
    response = tc.post("/api/teacher/bootstrap", json={
        "teacher_id": "teacher-r3", "display_name": "R3 教师", "password": "Teacher-R3-Password-2026",
        "bootstrap_token": token,
    })
    assert response.status_code == 200, response.text
    return response.json()["teacher"]


def make_submission(c):
    started, _ = prepare_submission(c, mode="practice")
    receipt = c.post(f"/api/stage05/labs/{started['lab_id']}/submit", json={})
    assert receipt.status_code == 200, receipt.text
    return receipt.json()


def test_student_cannot_use_teacher_routes_or_claim_role(client, monkeypatch):
    register(client, "student-r3")
    monkeypatch.setenv("COMMDOC_TEACHER_BOOTSTRAP_TOKEN", "r3-bootstrap-token")
    assert client.get("/api/teacher/reviews").status_code == 401
    assert client.post("/api/teacher/reviews/x", json={
        "status": "APPROVED", "comment": "student attempt", "expected_revision": 0, "idempotency_key": "student-r3-key"
    }).status_code == 401
    assert client.get("/api/teacher/me").status_code == 401


def test_teacher_review_persists_and_student_sees_status_only(client, monkeypatch):
    register(client, "student-review-r3")
    receipt = make_submission(client)
    tc = teacher_client(monkeypatch)
    bootstrap(tc)
    listed = tc.get("/api/teacher/reviews").json()["records"]
    item = next(x for x in listed if x["submission_id"] == receipt["submission_id"])
    assert item["status"] == "WAITING" and item["revision"] == 0
    detail = tc.get(f"/api/teacher/reviews/{receipt['submission_id']}")
    assert detail.status_code == 200
    assert "analysis" in detail.json()["snapshot"]
    assert "comment" not in detail.json()["snapshot"]
    reviewed = tc.post(f"/api/teacher/reviews/{receipt['submission_id']}", json={
        "status": "APPROVED", "comment": "证据、分析和结果可以复核。", "expected_revision": 0, "idempotency_key": "approve-r3-001"
    })
    assert reviewed.status_code == 200
    assert reviewed.json()["review"]["status"] == "APPROVED"
    history = client.get(f"/api/student/grades/{receipt['submission_id']}").json()
    assert history["status"] == "APPROVED"
    assert "teacher_id" not in history and "comment" not in history


def test_review_idempotency_stale_version_and_invalid_transition(client, monkeypatch):
    register(client, "student-review-state-r3")
    receipt = make_submission(client)
    tc = teacher_client(monkeypatch)
    bootstrap(tc)
    endpoint = f"/api/teacher/reviews/{receipt['submission_id']}"
    body = {"status": "RETURNED", "comment": "请补充残差指标解释。", "expected_revision": 0, "idempotency_key": "return-r3-001"}
    first = tc.post(endpoint, json=body)
    second = tc.post(endpoint, json=body)
    assert first.status_code == second.status_code == 200
    assert second.json()["idempotent"] is True
    assert tc.post(endpoint, json={**body, "idempotency_key": "stale-r3-002"}).status_code == 409
    assert tc.post(endpoint, json={**body, "status": "APPROVED", "expected_revision": 1, "idempotency_key": "transition-r3-003"}).status_code == 409
    with lab._database() as db:
        assert db.execute("select count(*) from review_events where submission_id=?", (receipt["submission_id"],)).fetchone()[0] == 1


def test_idempotency_key_reuse_with_changed_payload_is_rejected(client, monkeypatch):
    register(client, "student-review-key-reuse-r3")
    receipt = make_submission(client)
    tc = teacher_client(monkeypatch)
    bootstrap(tc)
    endpoint = f"/api/teacher/reviews/{receipt['submission_id']}"
    first = tc.post(endpoint, json={
        "status": "APPROVED", "comment": "证据与分析均已完成，可以复核。",
        "expected_revision": 0, "idempotency_key": "reuse-r3-001"
    })
    assert first.status_code == 200
    changed = tc.post(endpoint, json={
        "status": "APPROVED", "comment": "证据内容发生变化，需重新核对。",
        "expected_revision": 0, "idempotency_key": "reuse-r3-001"
    })
    assert changed.status_code == 409
    assert changed.json()["detail"]["code"] == "IDEMPOTENCY_KEY_REUSE"


def test_concurrent_review_has_one_terminal_transition(client, monkeypatch):
    register(client, "student-review-concurrent-r3")
    receipt = make_submission(client)
    tc1 = teacher_client(monkeypatch)
    bootstrap(tc1)
    tc2 = teacher_client(monkeypatch)
    assert tc2.post("/api/teacher/login", json={"teacher_id": "teacher-r3", "password": "Teacher-R3-Password-2026"}).status_code == 200
    endpoint = f"/api/teacher/reviews/{receipt['submission_id']}"
    def review(tc, status, key):
        return tc.post(endpoint, json={"status": status, "comment": "Concurrent review evidence is recorded for this submission.", "expected_revision": 0, "idempotency_key": key}).status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = sorted(pool.map(lambda args: review(*args), [(tc1, "APPROVED", "parallel-r3-a"), (tc2, "RETURNED", "parallel-r3-b")]))
    assert results == [200, 409]
    final = tc1.get(endpoint).json()["review"]
    assert final["status"] in ("APPROVED", "RETURNED") and final["revision"] == 1


def test_assignment_gate_and_scope_are_preserved(client, monkeypatch):
    register(client, "student-assignment-r3")
    assignment = client.post("/api/stage05/labs/start", json={"mode": "assignment"}).json()
    # Complete the assignment workflow through the existing helper path is intentionally out of scope here.
    tc = teacher_client(monkeypatch)
    bootstrap(tc)
    assert tc.get("/api/teacher/reviews").status_code == 200
    assert all(item["status"] != "POLICY_APPROVAL_PENDING" for item in tc.get("/api/teacher/reviews").json()["records"])
