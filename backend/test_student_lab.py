"""Integration coverage for the persistent, decision-driven Stage05 student lab."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).parent))

import student_lab
from main import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("COMMDOC_DATA_DIR", str(tmp_path))
    with TestClient(app) as test_client:
        yield test_client


def register(client: TestClient, student_id: str) -> None:
    response = client.post("/api/student/register", json={
        "student_id": student_id,
        "display_name": "实验学生",
        "password": "CommDoctor-Test-Password-2026",
    })
    assert response.status_code == 200, response.text


def force_fault(client: TestClient, lab: dict, scenario: str = "both") -> dict:
    private = student_lab._simulate(123, scenario, 0.35 if "dc_offset" in scenario or scenario == "both" else 0.0,
        0.02 if "frequency_offset" in scenario or scenario == "both" else 0.0)
    with student_lab._database(write=True) as connection:
        connection.execute("UPDATE lab_runs SET private_json = ?, scenario = ? WHERE lab_id = ?",
            (student_lab._json(private), scenario, lab["lab_id"]))
    return private


def mark_all_fault_regions():
    return [{"region_id": region, "fault_type": fault}
        for region in range(student_lab.REGION_COUNT) for fault in ("dc_offset", "frequency_offset")]


def prepare_submission(client: TestClient, mode: str = "assignment") -> tuple[dict, dict]:
    lab = client.post("/api/stage05/labs/start", json={"mode": mode}).json()
    private = force_fault(client, lab)
    lab_id = lab["lab_id"]
    measured = client.post(f"/api/stage05/labs/{lab_id}/measure", json={
        "tools": ["i_mean", "iq_balance", "phase_spectrum"]})
    assert measured.status_code == 200, measured.text
    observed = client.post(f"/api/stage05/labs/{lab_id}/observe", json={
        "marks": mark_all_fault_regions(),
        "note": "多个区段的 I 路基线持续偏移，平方信号的相位变化也支持载波频偏判断。",
    })
    assert observed.status_code == 200, observed.text
    plan = client.post(f"/api/stage05/labs/{lab_id}/plan", json={
        "diagnosed_faults": ["dc_offset", "frequency_offset"],
        "dc_estimator": "mean",
        "frequency_estimator": "fft",
        "actions": ["remove_dc", "derotate"],
        "evidence_refs": ["i_mean", "phase_spectrum", "initial_ber"],
        "evidence_arguments": [
            {"evidence_ref": "i_mean", "fault_hypothesis": "dc_offset", "relationship": "supports"},
            {"evidence_ref": "phase_spectrum", "fault_hypothesis": "frequency_offset", "relationship": "supports"},
        ],
        "risk_acknowledgements": ["finite_sample", "estimator_bias"],
        "expected_metrics": ["ber", "residual_dc", "residual_frequency", "evm"],
        "planned_dc_gain": 1.0, "planned_frequency_gain": 1.0,
        "rationale": "我根据多区段均值和平方信号频谱选择均值与 FFT 估计器，并先移除直流偏置以减少它对频偏估计的污染。",
    })
    assert plan.status_code == 200, plan.text
    execution = client.post(f"/api/stage05/labs/{lab_id}/execute", json={
        "actions": ["remove_dc", "derotate"], "dc_gain": 1.0, "frequency_gain": 1.0})
    assert execution.status_code == 200, execution.text
    validation = client.post(f"/api/stage05/labs/{lab_id}/validate", json={
        "checks": ["paired_ber", "residual_dc", "residual_frequency", "constellation_evm", "replay_consistency"]})
    assert validation.status_code == 200, validation.text
    actual_execution = execution.json()["execution"]
    actual_outcome = "improved" if private["before"]["ber"] > actual_execution["after"]["ber"] else "worsened" if private["before"]["ber"] < actual_execution["after"]["ber"] else "unchanged"
    residual_dc = abs(actual_execution["residual_dc_i"])
    residual_frequency = abs(actual_execution["residual_frequency_fft"])
    residual_judgement = ("both_remain" if residual_dc > 0.12 and residual_frequency > 0.004 else
        "dc_remains" if residual_dc > 0.12 else "frequency_remains" if residual_frequency > 0.004 else "both_resolved")
    evm_interpretation = "improved" if actual_execution["constellation_evm_rms"] < actual_execution["before_constellation_evm_rms"] else "worsened" if actual_execution["constellation_evm_rms"] > actual_execution["before_constellation_evm_rms"] else "unchanged"
    analysis = {
        "finding_summary": "多个观测区段显示接收链路包含直流偏置和载波频偏。" * 3,
        "quality_change": actual_outcome,
        "evm_interpretation": evm_interpretation,
        "quality_analysis": "配对 BER 按同一发送比特帧计算；逐项处理前后的误码变化反映了本次补偿收益。" * 2,
        "resolution_analysis": "先估计并去除 I 路直流分量，再校正频偏，保留了同帧配对的可比性。" * 2,
        "tradeoff_analysis": "均值估计利用全部接收样本，FFT 估计可定位平方信号谱峰；两者都受有限样本影响。" * 2,
        "residual_analysis": "AWGN、频偏估计误差与有限帧长会造成残余误差；后续需要增加独立信道样本验证。" * 2,
        "conclusion": "实测 BER、残余 DC、频偏估计和星座误差共同支持本次处理结论；结果仅适用于本帧。" * 2,
        "metric_refs": ["before_ber", "after_ber", "residual_dc", "residual_frequency", "constellation_evm"],
        "metric_claims": [
            {"metric": "before_ber", "observed_value": actual_execution["before"]["ber"]},
            {"metric": "after_ber", "observed_value": actual_execution["after"]["ber"]},
            {"metric": "residual_dc", "observed_value": residual_dc},
        ],
        "residual_judgement": residual_judgement,
        "limitation_tags": ["finite_sample", "awgn", "estimation_bias"],
    }
    saved = client.post(f"/api/stage05/labs/{lab_id}/analysis", json=analysis)
    assert saved.status_code == 200, saved.text
    return lab, private


def test_operation_order_score_requires_the_correct_action():
    private_dc = student_lab._simulate(201, "dc_offset", 0.35, 0.0)
    plan = {"diagnosed_faults": ["dc_offset"], "actions": ["remove_dc"], "dc_estimator": "mean",
        "frequency_estimator": "fft", "evidence_refs": ["i_mean"], "risk_acknowledgements": [], "rationale": "x" * 120}
    measurements = {"i_mean": {"value": float(sum(pair[0] for pair in private_dc["received"]) / len(private_dc["received"]))}}
    request = student_lab.ExecutionRequest(actions=["remove_dc"], dc_gain=1.0, frequency_gain=1.0)
    execution = student_lab._run_execution(private_dc, plan, request, plan, measurements)
    base = {"observation": {"marks": [], "note": "x"}, "plan": plan, "measurements": measurements,
        "execution": execution, "validation": {"results": []}, "analysis": {}}
    correct = student_lab.calculate_scores(private_dc, base)
    wrong = student_lab.calculate_scores(private_dc, {**base, "execution": {**base["execution"], "actions": ["derotate"]}})
    assert correct["dimensions"]["operation_order"] == 10
    assert wrong["dimensions"]["operation_order"] == 0


def test_assignment_is_student_specific_reproducible_and_hides_answer(client):
    register(client, "student001")
    first = client.post("/api/stage05/labs/start", json={"mode": "assignment"})
    assert first.status_code == 200, first.text
    lab = first.json()
    assert lab["execution"] is None
    assert "seed" not in lab
    assert lab["n_symbols"] == 4096
    assert len(lab["signal"]["i"]) == 4096
    assert "scenario" not in lab and "answer_key" not in lab and "dc_offset" not in lab
    persisted = client.get("/api/stage05/labs/current?mode=assignment").json()
    assert persisted["lab_id"] == lab["lab_id"]
    assert persisted["signal"] == lab["signal"]
    assert persisted["before"] == lab["before"]
    assert persisted["submissions_remaining"] == 2

    other = TestClient(app)
    register(other, "student002")
    different = other.post("/api/stage05/labs/start", json={"mode": "assignment"}).json()
    assert different["lab_id"] != lab["lab_id"]
    assert different["signal"] != lab["signal"]
    other.close()


def test_stage_gates_and_cross_student_ownership(client):
    register(client, "owner001")
    lab = client.post("/api/stage05/labs/start", json={"mode": "practice"}).json()
    lab_id = lab["lab_id"]
    plan = client.post(f"/api/stage05/labs/{lab_id}/plan", json={
        "diagnosed_faults": [], "dc_estimator": "mean", "frequency_estimator": "fft", "actions": [],
        "evidence_refs": ["initial_ber"], "risk_acknowledgements": [], "rationale": "当前尚无测量依据，我暂时不选择补偿策略，并将在取得证据后重新判断。"})
    assert plan.status_code == 409
    execute = client.post(f"/api/stage05/labs/{lab_id}/execute", json={"actions": [], "dc_gain": 1, "frequency_gain": 1})
    assert execute.status_code == 409

    other = TestClient(app)
    register(other, "owner002")
    assert other.get(f"/api/stage05/labs/{lab_id}").status_code == 404


def test_operation_order_changes_real_paired_ber(client):
    register(client, "order001")
    lab = client.post("/api/stage05/labs/start", json={"mode": "practice"}).json()
    force_fault(client, lab)
    lab_id = lab["lab_id"]
    client.post(f"/api/stage05/labs/{lab_id}/measure", json={"tools": ["i_mean", "phase_spectrum"]})
    client.post(f"/api/stage05/labs/{lab_id}/observe", json={"marks": mark_all_fault_regions(), "note": "I 路多区段均值与相位旋转趋势同时异常，两个现象均有实际测量支持。"})
    response = client.post(f"/api/stage05/labs/{lab_id}/plan", json={
        "diagnosed_faults": ["dc_offset", "frequency_offset"], "dc_estimator": "mean", "frequency_estimator": "fft",
        "actions": ["remove_dc", "derotate"], "evidence_refs": ["i_mean", "phase_spectrum"],
        "risk_acknowledgements": ["finite_sample"], "rationale": "先扣除直流偏置，再从校正后的平方信号估计频偏。"})
    assert response.status_code == 200
    good = client.post(f"/api/stage05/labs/{lab_id}/preview", json={"actions": ["remove_dc", "derotate"], "dc_gain": 1, "frequency_gain": 1}).json()["preview"]
    bad = client.post(f"/api/stage05/labs/{lab_id}/preview", json={"actions": ["derotate", "remove_dc"], "dc_gain": 1, "frequency_gain": 1}).json()["preview"]
    assert good["after"]["ber"] < bad["after"]["ber"]
    assert good["steps"][0]["operation"] == "remove_dc"
    assert bad["steps"][0]["operation"] == "derotate"


def test_editing_an_earlier_phase_invalidates_all_downstream_results(client):
    register(client, "revisit001")
    lab, _ = prepare_submission(client)
    lab_id = lab["lab_id"]
    updated = client.post(f"/api/stage05/labs/{lab_id}/observe", json={
        "marks": [{"region_id": 0, "fault_type": "dc_offset"}],
        "note": "After reviewing the frame, I retain only a DC-offset hypothesis and must revalidate the earlier joint diagnosis.",
    })
    assert updated.status_code == 200
    state = updated.json()
    assert state["stage"] == 2
    assert state["completed_stages"] == [1]
    assert state["plan"] is None and state["execution"] is None
    assert state["validation"] is None and state["analysis"] is None
    assert client.post(f"/api/stage05/labs/{lab_id}/submit", json={}).status_code == 409


def test_score_has_partial_credit_and_does_not_trust_client_score():
    private = student_lab._simulate(123, "both", 0.35, 0.02)
    state = {
        "observation": {"marks": [{"region_id": index, "fault_type": fault}
            for index in range(8) for fault in ("dc_offset", "frequency_offset")], "note": "measured"},
        "plan": {"diagnosed_faults": ["dc_offset", "frequency_offset"], "actions": ["remove_dc", "derotate"],
            "dc_estimator": "mean", "frequency_estimator": "fft", "evidence_refs": ["a", "b", "c"],
            "risk_acknowledgements": ["a", "b"], "rationale": "r" * 120},
        "execution": {"actions": ["remove_dc", "derotate"], "before": private["before"], "after": private["clean_reference_metrics"],
            "residual_dc_i": 0.0, "residual_frequency_fft": 0.0, "constellation_evm_rms": 0.1},
        "validation": {"results": [{"passed": True} for _ in range(4)]},
        "analysis": {"finding_summary": "x" * 50, "quality_analysis": "x" * 50, "resolution_analysis": "x" * 50,
            "tradeoff_analysis": "x" * 50, "residual_analysis": "x" * 50, "conclusion": "x" * 50,
            "quality_change": "improved", "metric_refs": ["1", "2", "3"], "limitation_tags": ["1", "2"]},
    }
    excellent = student_lab.calculate_scores(private, state)
    incomplete = {**state, "observation": {"marks": [{"region_id": 0, "fault_type": "dc_offset"}], "note": "few"},
        "plan": {**state["plan"], "actions": [], "diagnosed_faults": [], "rationale": "short"}}
    partial = student_lab.calculate_scores(private, incomplete)
    assert excellent["dimensions"]["total"] > partial["dimensions"]["total"]
    assert 0 < partial["dimensions"]["problem_diagnosis"] < 30
    assert excellent["dimensions"]["total"] <= 100
    assert sum(excellent["dimensions"][key] for key in (
        "problem_diagnosis", "solution_decision", "operation_order", "result_quality", "analysis_conclusion")) == excellent["dimensions"]["total"]


def test_assignment_submits_twice_persists_full_evidence_and_keeps_high_score(client):
    register(client, "submit001")
    lab, private = prepare_submission(client)
    lab_id = lab["lab_id"]
    first = client.post(f"/api/stage05/labs/{lab_id}/submit", json={"score": 100000})
    assert first.status_code == 200, first.text
    first_result = first.json()
    assert first_result["dimension_scores"]["total"] == first_result["total_score"]
    assert first_result["submissions_remaining"] == 1
    assert first_result["final_confirmed_score"] is None
    assert first_result["grade_status"] == "provisional_teacher_review"
    second = client.post(f"/api/stage05/labs/{lab_id}/submit", json={})
    assert second.status_code == 200, second.text
    assert second.json()["attempt_number"] == 2
    assert second.json()["best_score"] == max(first_result["total_score"], second.json()["total_score"])
    assert client.post(f"/api/stage05/labs/{lab_id}/submit", json={}).status_code == 409

    grades_response = client.get("/api/student/grades")
    grades = grades_response.json()["records"]
    assert len(grades) == 2
    assert all(record["best_score"] == second.json()["best_score"] for record in grades)
    first_grade = next(record for record in grades if record["submission_id"] == first_result["submission_id"])
    assert first_grade["dimension_scores"] == first_result["dimension_scores"]
    assert first_grade["total_score"] == first_result["total_score"]
    detail = client.get(f"/api/student/grades/{first_result['submission_id']}")
    assert detail.status_code == 200
    snapshot = detail.json()["snapshot"]
    assert "answer_key" not in snapshot and "seed" not in snapshot
    assert "clean_reference" not in snapshot and "paired_clean" not in snapshot
    assert "ber_theoretical" not in snapshot.get("parameters", {})
    assert "practice_review" not in detail.json()
    assert "seed" not in snapshot["operation_log"][0]["payload"]
    hidden_keys = {"clean_reference", "clean_reference_metrics", "paired_clean", "paired_clean_metrics",
        "paired_clean_iq", "answer_key", "seed", "ber_theoretical", "scenario", "dc_offset", "epsilon",
        "bits", "symbols", "received_iq", "private_corrected", "clean_ber", "ber_theoretical", "theoretical_ber"}
    def assert_assignment_response_clean(value):
        if isinstance(value, dict):
            assert hidden_keys.isdisjoint(value), hidden_keys & value.keys()
            for child in value.values():
                assert_assignment_response_clean(child)
        elif isinstance(value, list):
            for child in value:
                assert_assignment_response_clean(child)
    assignment_refresh = client.get("/api/stage05/labs/current?mode=assignment")
    assert assignment_refresh.status_code == 200
    assert client.post("/api/student/logout").status_code == 200
    assert client.post("/api/student/login", json={
        "student_id": "submit001", "password": "CommDoctor-Test-Password-2026"}).status_code == 200
    relogin_grades = client.get("/api/student/grades")
    assert relogin_grades.status_code == 200
    for response_payload in (first_result, second.json(), grades_response.json(), detail.json(),
            client.get(f"/api/stage05/labs/{lab_id}").json(), assignment_refresh.json(), relogin_grades.json()):
        assert_assignment_response_clean(response_payload)
    assert "initial_data" not in snapshot
    with student_lab._database() as connection:
        stored_snapshot = json.loads(connection.execute("SELECT snapshot_json FROM submissions WHERE submission_id = ?", (first_result["submission_id"],)).fetchone()["snapshot_json"])
    assert len(stored_snapshot["initial_data"]["received_iq"]) == 4096
    assert stored_snapshot["answer_key"]["scenario"] == "both"
    assert snapshot["initial_metrics"]["faulted"] == private["before"]
    assert snapshot["observation"]["marks"] == mark_all_fault_regions()
    assert snapshot["execution"]["actions"] == ["remove_dc", "derotate"]
    assert "private_corrected" not in snapshot["execution"]
    assert len(snapshot["operation_log"]) >= 8
    assert len(detail.json()["operation_log"]) >= 8

def test_practice_attempt_counts_are_scoped_to_each_frame(client):
    register(client, "practicecount001")
    first, _ = prepare_submission(client, mode="practice")
    first_receipt = client.post(f"/api/stage05/labs/{first['lab_id']}/submit", json={}).json()
    second, _ = prepare_submission(client, mode="practice")
    second_receipt = client.post(f"/api/stage05/labs/{second['lab_id']}/submit", json={}).json()
    records = client.get("/api/student/grades").json()["records"]
    practice = [record for record in records if record["mode"] == "practice"]
    assert len(practice) == 2
    assert all(record["attempt_count"] == 1 and record["attempt_number"] == 1 for record in practice)
    assert all(record["best_score"] == record["total_score"] for record in practice)


def test_password_rotation_invalidates_other_sessions_and_preserves_lab(client):
    register(client, "password001")
    original = client.post("/api/stage05/labs/start", json={"mode": "practice"}).json()
    second_session = TestClient(app)
    login = second_session.post("/api/student/login", json={
        "student_id": "password001", "password": "CommDoctor-Test-Password-2026"})
    assert login.status_code == 200
    wrong = client.post("/api/student/change-password", json={
        "current_password": "incorrect-current-password", "new_password": "CommDoctor-New-Password-2026"})
    assert wrong.status_code == 400
    changed = client.post("/api/student/change-password", json={
        "current_password": "CommDoctor-Test-Password-2026", "new_password": "CommDoctor-New-Password-2026"})
    assert changed.status_code == 200
    assert client.get("/api/student/me").status_code == 200
    assert second_session.get("/api/student/me").status_code == 401
    assert second_session.post("/api/student/login", json={
        "student_id": "password001", "password": "CommDoctor-Test-Password-2026"}).status_code == 401
    assert second_session.post("/api/student/login", json={
        "student_id": "password001", "password": "CommDoctor-New-Password-2026"}).status_code == 200
    resumed = client.get("/api/stage05/labs/current?mode=practice").json()
    assert resumed["lab_id"] == original["lab_id"]
    second_session.close()

def test_practice_feedback_names_errors_and_reveals_answer_only_after_submit(client):
    register(client, "practice001")
    lab = client.post("/api/stage05/labs/start", json={"mode": "practice"}).json()
    force_fault(client, lab, "dc_offset")
    lab_id = lab["lab_id"]
    assert client.post(f"/api/stage05/labs/{lab_id}/measure", json={"tools": ["i_mean"]}).status_code == 200
    observed = client.post(f"/api/stage05/labs/{lab_id}/observe", json={
        "marks": [{"region_id": 0, "fault_type": "frequency_offset"}, {"region_id": 1, "fault_type": "dc_offset"}],
        "note": "我在第一区段标记频偏，在第二区段标记直流偏置；其余区段仍待确认。",
    })
    assert observed.status_code == 200
    feedback = observed.json()["practice_diagnostic_feedback"]
    assert feedback["incorrect_marks"] == 1
    assert feedback["missed_marks"] == 7
    assert feedback["false_positive_details"][0]["region_id"] == 0
    assert feedback["missed_mark_details"][0]["fault_type"] == "dc_offset"
    persisted = client.get(f"/api/stage05/labs/{lab_id}").json()
    assert "scenario" not in persisted and "actual_fault" not in persisted

    submitted_lab, practice_private = prepare_submission(client, mode="practice")
    receipt = client.post(f"/api/stage05/labs/{submitted_lab['lab_id']}/submit", json={}).json()
    assert receipt["practice_review"]["actual_fault"]["scenario"] == "both"
    assert receipt["practice_review"]["paired_clean_metrics"] == practice_private["clean_reference_metrics"]
    detail = client.get(f"/api/student/grades/{receipt['submission_id']}").json()
    assert detail["practice_review"]["actual_fault"]["scenario"] == "both"
    assert "answer_key" not in detail["snapshot"]
    assert "clean_reference" in client.get(f"/api/stage05/labs/{submitted_lab['lab_id']}").json()
    assert "ber_theoretical" in client.get(f"/api/stage05/labs/{submitted_lab['lab_id']}").json()
    assert detail["practice_review"]["paired_clean_metrics"]["n_bits"] == 4096
    assert "ber_theoretical" in detail["snapshot"]["parameters"]

def test_assignment_wrong_evidence_and_unmeasured_reference_are_rejected(client):
    register(client, "bounds001")
    assignment = client.post("/api/stage05/labs/start", json={"mode": "assignment"}).json()
    lab_id = assignment["lab_id"]
    practice = client.post("/api/stage05/labs/start", json={"mode": "practice"}).json()
    practice_private = student_lab._simulate(23, "dc_offset", 0.35, 0.0)
    with student_lab._database(write=True) as connection:
        connection.execute("UPDATE lab_runs SET private_json = ?, scenario = ? WHERE lab_id = ?",
            (student_lab._json(practice_private), "dc_offset", practice["lab_id"]))
    assert client.get(f"/api/stage05/labs/{lab_id}").status_code == 200
    other = TestClient(app)
    register(other, "bounds002")
    assert other.get(f"/api/stage05/labs/{lab_id}").status_code == 404
    assert client.post(f"/api/stage05/labs/{lab_id}/observe", json={"marks": [], "note": "I have not measured this assignment frame yet."}).status_code == 409
    client.post(f"/api/stage05/labs/{practice['lab_id']}/measure", json={"tools": ["i_mean"]})
    observed = client.post(f"/api/stage05/labs/{practice['lab_id']}/observe", json={
        "marks": [{"region_id": index, "fault_type": "dc_offset"} for index in range(8)],
        "note": "The positive mean and eight region readings indicate a persistent receiver DC bias.",
    })
    assert observed.status_code == 200
    payload = {"diagnosed_faults": ["dc_offset"], "dc_estimator": "mean", "frequency_estimator": "fft",
        "actions": ["remove_dc"], "evidence_refs": ["phase_spectrum"], "risk_acknowledgements": [],
        "rationale": "The measured frame has a positive I mean, so I will estimate the offset and remove it before testing BER."}
    missing_measure = client.post(f"/api/stage05/labs/{practice['lab_id']}/plan", json=payload)
    assert missing_measure.status_code == 422
    payload["evidence_refs"] = ["i_mean", "initial_ber"]
    assert client.post(f"/api/stage05/labs/{practice['lab_id']}/plan", json=payload).status_code == 200
    assert client.get(f"/api/stage05/labs/{assignment['lab_id']}").status_code == 200
    assert other.get(f"/api/stage05/labs/{assignment['lab_id']}").status_code == 404
    other.close()



