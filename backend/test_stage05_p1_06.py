import json
import sys
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, str(Path(__file__).parent))
import student_lab as lab
from test_student_lab import register, prepare_submission, client
from test_stage05_p1_02 import dbstate
import pytest
import threading

def test_tampered_execution_state_rolls_back_submission(client):
    register(client, "integrity106")
    started, _ = prepare_submission(client, "practice")
    lid = started["lab_id"]
    with lab._database(write=True) as db:
        row = db.execute("select state_json from lab_runs where lab_id=?", (lid,)).fetchone()
        state = json.loads(row["state_json"])
        state["execution"]["after"]["ber"] += .1
        db.execute("update lab_runs set state_json=? where lab_id=?", (json.dumps(state), lid))
    response = client.post(f"/api/stage05/labs/{lid}/submit", json={})
    assert response.status_code == 409
    assert dbstate(f"/{lid}")[2] == 0

def test_history_and_account_isolation(client):
    register(client, "owner106")
    started, _ = prepare_submission(client, "practice")
    lid = started["lab_id"]
    receipt = client.post(f"/api/stage05/labs/{lid}/submit", json={}).json()
    assert client.get("/api/student/grades").json()["records"][0]["submission_id"] == receipt["submission_id"]
    client.post("/api/student/logout")
    register(client, "other106")
    assert client.get(f"/api/student/grades/{receipt['submission_id']}").status_code == 404
    assert client.get(f"/api/stage05/labs/{lid}").status_code == 404

def test_duplicate_submit_is_rejected_without_second_row(client):
    register(client, "duplicate106")
    started, _ = prepare_submission(client, "practice")
    lid=started["lab_id"]
    first=client.post(f"/api/stage05/labs/{lid}/submit", json={})
    second=client.post(f"/api/stage05/labs/{lid}/submit", json={})
    assert first.status_code == 200 and second.status_code == 409
    assert dbstate(f"/{lid}")[2] == 1

def test_concurrent_submit(client):
    register(client, "parallel106")
    started, _ = prepare_submission(client, "practice")
    u = "/api/stage05/labs/" + started["lab_id"]
    barrier = threading.Barrier(2)
    def submit(_):
        barrier.wait(timeout=10)
        return client.post(u + "/submit", json={}).status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = sorted(pool.map(submit, range(2)))
    print("parallel", results)
    assert results == [200, 409] and dbstate(u)[2] == 1
    with lab._database() as db:
        assert db.execute("select count(*) from lab_events where action='submission_created'").fetchone()[0] == 1


def test_rollback(client, monkeypatch):
    register(client, "rollback106")
    started, _ = prepare_submission(client, "practice")
    u = "/api/stage05/labs/" + started["lab_id"]
    before = dbstate(u)
    def fail(*args):
        raise RuntimeError("snapshot failure")
    with monkeypatch.context() as m:
        m.setattr(lab, "_snapshot", fail)
        with pytest.raises(RuntimeError, match="snapshot failure"):
            client.post(u + "/submit", json={})
    assert before == dbstate(u)
    assert client.post(u + "/submit", json={}).status_code == 200


@pytest.mark.parametrize("field", ["validation", "analysis"])
def test_changed_evidence(client, field):
    register(client, "evidence106")
    started, _ = prepare_submission(client, "practice")
    u = "/api/stage05/labs/" + started["lab_id"]
    state = dbstate(u)[0]
    state[field] = {}
    with lab._database(write=True) as db:
        db.execute("update lab_runs set state_json=?", (json.dumps(state),))
    assert client.post(u + "/submit", json={}).status_code == 409
    assert dbstate(u)[2] == 0


def test_grade_integrity(client):
    register(client, "score106")
    started, _ = prepare_submission(client, "practice")
    r = client.post("/api/stage05/labs/"+started["lab_id"]+"/submit", json={}).json()
    path = "/api/student/grades"
    assert client.get(path).json()["records"][0]["best_score"] == r["best_score"]
    with lab._database(write=True) as db:
        db.execute("update submissions set total_score=total_score+1")
    assert client.get(path).status_code == 409
    assert client.get(path + "/" + r["submission_id"]).status_code == 409
