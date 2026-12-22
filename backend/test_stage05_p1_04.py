import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import student_lab as lab

def state(execution, checks):
    return {"observation":{"marks":[]},"plan":{"diagnosed_faults":["dc_offset"],"actions":["remove_dc"],"dc_estimator":"mean","frequency_estimator":"fft","evidence_refs":[],"risk_acknowledgements":[],"rationale":""},"execution":execution,"validation":{"results":checks},"analysis":{}}

def test_result_quality_requires_measured_recovery_and_all_checks():
    p=lab._simulate(123,"dc_offset",.35,0)
    plan=state(lab._run_execution(p,{"dc_estimator":"mean","frequency_estimator":"fft"},lab.ExecutionRequest(actions=["remove_dc"],dc_gain=1,frequency_gain=1)),[])
    complete=[{"check":c,"passed":True} for c in ("paired_ber","residual_dc","residual_frequency","constellation_evm","replay_consistency")]
    partial=dict(plan,validation={"results":complete[:2]})
    full=dict(plan,validation={"results":complete})
    assert lab._calculate_practice_scores(p,full)["dimensions"]["result_quality"] > lab._calculate_practice_scores(p,partial)["dimensions"]["result_quality"]

def test_failed_check_and_duplicates_do_not_raise_result_quality():
    p=lab._simulate(124,"both",.35,.02)
    ex=lab._run_execution(p,{"dc_estimator":"mean","frequency_estimator":"fft"},lab.ExecutionRequest(actions=["remove_dc","derotate"],dc_gain=1,frequency_gain=1))
    checks=[{"check":"paired_ber","passed":True},{"check":"paired_ber","passed":True},{"check":"residual_dc","passed":False},{"check":"residual_frequency","passed":True},{"check":"constellation_evm","passed":True},{"check":"replay_consistency","passed":True}]
    score=lab._calculate_practice_scores(p,state(ex,checks))
    clean=[{"check":c,"passed":True} for c in ("paired_ber","residual_dc","residual_frequency","constellation_evm","replay_consistency")]
    clean_score=lab._calculate_practice_scores(p,state(ex,clean))
    assert score["dimensions"]["result_quality"] < clean_score["dimensions"]["result_quality"]

def test_zero_recovery_is_not_full_ber_quality():
    p=lab._simulate(125,"both",.35,.02)
    ex={**p["before"],"actions":["remove_dc","derotate"],"after":p["before"],"residual_dc_i":.35,"residual_frequency_fft":.02,"constellation_evm_rms":.55,"steps":[]}
    sc=lab._calculate_practice_scores(p,state(ex,[{"check":c,"passed":False} for c in ("paired_ber","residual_dc","residual_frequency","constellation_evm","replay_consistency")]))
    assert sc["dimensions"]["result_quality"] < 10



import pytest
from test_student_lab import client, register
from test_stage05_p1_02 import start, send, plan, finish, CHECKS


@pytest.mark.parametrize("seed", [123, 321, 987])
def test_gain_series(client, seed):
    register(client, "quality104")
    u, p = start(client, seed)
    send(client, u, "plan", plan(True))
    measured = []
    for gain in (0, .5, 1, 1.5):
        req = dict(actions=plan(True)["actions"], dc_gain=gain, frequency_gain=1)
        e = send(client, u, "preview", req)["preview"]
        q = lab._calculate_practice_scores(p, state(e, []))["dimensions"]["result_quality"]
        measured.append(q)
    print(seed, measured)
    assert measured[2] > max(measured[0], measured[1], measured[3])
    send(client, u, "execute", req)
    send(client, u, "validate", {"checks": ["paired_ber"] * 2}, 422)
    v = send(client, u, "validate", {"checks": CHECKS["checks"][:2]})
    assert lab._calculate_practice_scores(p, v)["criteria"]["validation_quality"] == (
        2 + sum(c["passed"] for c in v["validation"]["results"])) / 10
    r = finish(client, u, True, 1, executed=True)
    assert client.get("/api/student/grades/"+r["submission_id"]).json()["snapshot"]["score"]["dimensions"] == r["dimension_scores"]


def test_clean_floor():
    p = lab._simulate(123, "dc_offset", 0.000001, 0)
    e = lab._run_execution(p, state({}, [])["plan"], lab.ExecutionRequest(actions=[], dc_gain=1, frequency_gain=1))
    assert p["before"]["ber"] == p["clean_reference_metrics"]["ber"]
    assert lab._calculate_practice_scores(p, state(e, []))["criteria"]["ber_recovery_fraction"] == 1
