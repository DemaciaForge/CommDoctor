import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from test_student_lab import client, register, prepare_submission
from test_stage05_p1_02 import send


def test_review(client):
    register(client, "review105")
    started, _ = prepare_submission(client, "practice")
    u = "/api/stage05/labs/" + started["lab_id"]
    a = client.get(u).json()["analysis"]
    send(client, u, "analysis", dict(a, teacher_review_status="APPROVED"), 422)
    r = send(client, u, "submit", {})
    h = client.get("/api/student/grades/" + r["submission_id"]).json()
    for review in (r["practice_review"], h["practice_review"]):
        assert review["teacher_review_status"] == "NOT_REVIEWED"
        assert review["analysis_explanation"] == r["scoring_rationale"]["analysis_conclusion"]
        assert "6/6" in review["analysis_explanation"]
    assert r["dimension_scores"]["analysis_conclusion"] == 10


def test_repetition_and_conflict(client):
    register(client, "copy105")
    started, _ = prepare_submission(client, "practice")
    u = "/api/stage05/labs/" + started["lab_id"]
    a = client.get(u).json()["analysis"]
    for key in ("quality_analysis","resolution_analysis","tradeoff_analysis","residual_analysis","conclusion"):
        a[key] = a["finding_summary"] + " !!"
    send(client, u, "analysis", dict(a, quality_change="worsened", metric_refs=[], limitation_tags=[]))
    r = send(client, u, "submit", {})
    assert r["dimension_scores"]["analysis_conclusion"] == 1
