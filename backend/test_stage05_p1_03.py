"""Practice order acceptance via the student API and isolated SQLite databases."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import student_lab as lab
from test_student_lab import client, register, force_fault, prepare_submission
from test_stage05_p1_02 import MEAS, OBS, plan, finish, send, dbstate

DC, FR = "remove_dc", "derotate"
PAIR = [DC, FR]


def setup_run(c, scenario, planned):
    register(c, "order103")
    started = c.post("/api/stage05/labs/start", json={"mode": "practice"}).json()
    private = force_fault(c, started, scenario)
    u = "/api/stage05/labs/" + started["lab_id"]
    send(c, u, "measure", MEAS)
    send(c, u, "observe", OBS)
    send(c, u, "plan", plan(False))
    send(c, u, "plan", dict(plan(True), actions=planned), v=1)
    return u, private


@pytest.mark.parametrize("scenario,planned,actual,dc,fr,points", [
    ("both", PAIR[::-1], PAIR, 1, 1, 10),
    ("both", PAIR, PAIR[::-1], 1, 1, 2.5),
    ("both", PAIR, [DC], 1, 1, 0),
    ("both", PAIR, [FR], 1, 1, 0),
    ("both", PAIR, PAIR, 0, 1, 0),
    ("both", PAIR, PAIR, 1e-30, 1, 0),
    ("both", PAIR, PAIR, 1e-17, 1, 0),
    ("both", PAIR, PAIR, 1, 1e-30, 0),
    ("both", PAIR, PAIR, 1, 1e-21, 0),
    ("both", PAIR, PAIR[::-1], 0, 1, 0),
    ("both", PAIR, PAIR, 1, 0, 0),
    ("dc_offset", PAIR, [DC], 1, 1, 10),
    ("frequency_offset", PAIR, [FR], 1, 1, 10),
    ("dc_offset", PAIR, PAIR, 1, 1, 0),
    ("frequency_offset", PAIR, PAIR[::-1], 1, 1, 0),
    ("none", [], [], 1, 1, 10),
    ("none", [], [DC], 1, 1, 0),
    ("both", PAIR, [], 1, 1, 0),
])
def test_receipt(client, scenario, planned, actual, dc, fr, points):
    u, private = setup_run(client, scenario, planned)
    body = dict(actions=actual, dc_gain=dc, frequency_gain=fr)
    send(client, u, "execute", body, 409, 1)
    e = send(client, u, "execute", body, v=2)["execution"]
    send(client, u, "execute", body, 409, 2)
    assert client.get(u).json()["execution"] == e
    receipt = finish(client, u, True, 2, executed=True)
    scores = receipt["dimension_scores"]
    print(json.dumps(dict(scenario=scenario, planned=planned, executed=actual, gains=[dc, fr],
                          before=private["before"]["ber"], after=e["after"]["ber"], scores=scores)))
    assert scores["operation_order"] == points
    assert client.post("/api/student/logout").status_code == 200
    assert client.post("/api/student/login", json=dict(
        student_id="order103", password="CommDoctor-Test-Password-2026")).status_code == 200
    history = client.get("/api/student/grades/" + receipt["submission_id"]).json()["snapshot"]
    assert history["score"]["dimensions"] == scores
    assert history["decision_plan"]["actions"] == planned
    runs = [i["payload"] for i in history["operation_log"] if i["action"] == "execution_run"]
    assert len(runs) == 1 and runs[0]["result"] == history["execution"] == e
    assert runs[0]["plan_version"] == history["plan_version"] == 2
    assert [step["operation"] for step in e["steps"]] == actual


def test_preview_failure_and_retry(client):
    u, _ = setup_run(client, "both", PAIR)
    body = dict(actions=PAIR, dc_gain=1, frequency_gain=1)
    send(client, u, "preview", body)
    before = dbstate(u)
    send(client, u, "execute", dict(body, actions=[DC, DC]), 422, 2)
    send(client, u, "submit", {}, 409)
    assert dbstate(u) == before and before[0]["execution"] is None and before[2] == 0
    send(client, u, "execute", dict(body, actions=PAIR[::-1]), v=2)
    assert finish(client, u, True, 2, executed=True)["dimension_scores"]["operation_order"] == 2.5


@pytest.mark.parametrize("key", ["plan_version", "observation_version", "result", "request", "legacy"])
def test_event_binding(client, key):
    register(client, "bind103")
    started, _ = prepare_submission(client, "practice")
    lid = started["lab_id"]
    with lab._database(write=True) as db:
        payload = json.loads(db.execute(
            "SELECT payload_json FROM lab_events WHERE lab_id=? AND action='execution_run'", (lid,)).fetchone()[0])
        if key == "legacy":
            del payload["plan_version"], payload["observation_version"]
        elif key in ("result", "request"):
            payload[key]["actions"].reverse()
        else:
            payload[key] += 1
        db.execute("UPDATE lab_events SET payload_json=? WHERE lab_id=? AND action='execution_run'",
                   (json.dumps(payload), lid))
    u = "/api/stage05/labs/" + lid
    if key == "legacy":
        assert send(client, u, "submit", {})["dimension_scores"]["operation_order"] == 10
    else:
        send(client, u, "submit", {}, 409)
        assert dbstate(u)[2] == 0


@pytest.mark.parametrize("reverse", [False, True])
def test_equivalent_preview_orders_and_real_dependency(client, reverse):
    u, _ = setup_run(client, "both", PAIR)
    for gain in (0, 1):
        a, b = [send(client, u, "preview", dict(actions=seq, dc_gain=gain, frequency_gain=1))["preview"]
                for seq in ([PAIR, PAIR[::-1]][::(-1 if reverse else 1)])]
        if reverse:
            a, b = b, a
        print("paired", gain, a["after"]["ber"], b["after"]["ber"], a["replay_digest"], b["replay_digest"])
        assert (a["replay_digest"] == b["replay_digest"]) == (gain == 0)
        if gain:
            assert a["after"]["ber"] < b["after"]["ber"]
    assert finish(client, u, True, 2)["dimension_scores"]["operation_order"] == 10

