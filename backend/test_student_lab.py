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
    private = student_lab._simulate(123, "both", 0.35, 0.02, include_practice_reference=mode == "practice")
    with student_lab._database(write=True) as connection:
        connection.execute("UPDATE lab_runs SET private_json = ?, scenario = ? WHERE lab_id = ?",
            (student_lab._json(private), "both" if mode == "practice" else "withheld", lab["lab_id"]))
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
        "risk_acknowledgements": ["finite_sample", "estimator_bias"],
        "rationale": "我根据多区段均值和平方信号频谱选择均值与 FFT 估计器，并先移除直流偏置以减少它对频偏估计的污染。",
    })
    assert plan.status_code == 200, plan.text
    execution = client.post(f"/api/stage05/labs/{lab_id}/execute", json={
        "actions": ["remove_dc", "derotate"], "dc_gain": 1.0, "frequency_gain": 1.0})
    assert execution.status_code == 200, execution.text
    validation = client.post(f"/api/stage05/labs/{lab_id}/validate", json={
        "checks": ["paired_ber", "residual_dc", "residual_frequency", "constellation_evm", "replay_consistency"]})
    assert validation.status_code == 200, validation.text
    actual_outcome = "improved" if private["before"]["ber"] > execution.json()["execution"]["after"]["ber"] else "worsened"
    analysis = {
        "finding_summary": "多个观测区段显示接收链路包含直流偏置和载波频偏。" * 3,
        "quality_change": actual_outcome,
        "quality_analysis": "配对 BER 按同一发送比特帧计算；逐项处理前后的误码变化反映了本次补偿收益。" * 2,
        "resolution_analysis": "先估计并去除 I 路直流分量，再校正频偏，保留了同帧配对的可比性。" * 2,
        "tradeoff_analysis": "均值估计利用全部接收样本，FFT 估计可定位平方信号谱峰；两者都受有限样本影响。" * 2,
        "residual_analysis": "AWGN、频偏估计误差与有限帧长会造成残余误差；后续需要增加独立信道样本验证。" * 2,
        "conclusion": "实测 BER、残余 DC、频偏估计和星座误差共同支持本次处理结论；结果仅适用于本帧。" * 2,
        "metric_refs": ["before_ber", "after_ber", "residual_dc", "residual_frequency", "constellation_evm"],
        "limitation_tags": ["finite_sample", "awgn", "estimation_bias"],
    }
    saved = client.post(f"/api/stage05/labs/{lab_id}/analysis", json=analysis)
    assert saved.status_code == 200, saved.text
    return lab, private


def test_operation_order_score_requires_the_correct_action():
    private_dc = student_lab._simulate(201, "dc_offset", 0.35, 0.0)
    plan = {"diagnosed_faults": ["dc_offset"], "actions": ["remove_dc"], "dc_estimator": "mean",
        "frequency_estimator": "fft", "evidence_refs": ["i_mean"], "risk_acknowledgements": [], "rationale": "x" * 120}
    base = {"observation": {"marks": [], "note": "x"}, "plan": plan,
        "execution": student_lab._run_execution(private_dc, plan, student_lab.ExecutionRequest(
            actions=["remove_dc"], dc_gain=1, frequency_gain=1)),
        "validation": {"results": []}, "analysis": {}}
    correct = student_lab._calculate_practice_scores(private_dc, base)
    wrong = student_lab._calculate_practice_scores(private_dc, {**base, "execution": student_lab._run_execution(
        private_dc, plan, student_lab.ExecutionRequest(actions=["derotate"], dc_gain=1, frequency_gain=1))})
    assert correct["dimensions"]["operation_order"] == 10
    assert wrong["dimensions"]["operation_order"] == 0


def test_assignment_is_student_specific_reproducible_and_hides_answer(client):
    register(client, "student001")
    first = client.post("/api/stage05/labs/start", json={"mode": "assignment"})
    assert first.status_code == 200, first.text
    lab = first.json()
    assert lab["execution"] is None
    assert lab["seed"] is None
    assert lab["n_symbols"] == 4096
    assert len(lab["signal"]["i"]) == 4096
    assert "scenario" not in lab and "answer_key" not in lab and "dc_offset" not in lab
    with student_lab._database() as connection:
        stored = connection.execute("SELECT private_json, seed, scenario FROM lab_runs WHERE lab_id = ?", (lab["lab_id"],)).fetchone()
        stored_private = json.loads(stored["private_json"])
    for forbidden in ("clean_reference", "clean_reference_metrics", "ber_theoretical", "scenario", "dc_offset", "epsilon"):
        assert forbidden not in stored_private
    assert stored["seed"] == stored["scenario"] == "withheld"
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
    excellent = student_lab._calculate_practice_scores(private, state)
    incomplete = {**state, "observation": {"marks": [{"region_id": 0, "fault_type": "dc_offset"}], "note": "few"},
        "plan": {**state["plan"], "actions": [], "diagnosed_faults": [], "rationale": "short"}}
    partial = student_lab._calculate_practice_scores(private, incomplete)
    assert excellent["dimensions"]["total"] > partial["dimensions"]["total"]
    assert 0 < partial["dimensions"]["problem_diagnosis"] < 30
    assert excellent["dimensions"]["total"] <= 100
    assert sum(excellent["dimensions"][key] for key in (
        "problem_diagnosis", "solution_decision", "operation_order", "result_quality", "analysis_conclusion")) == excellent["dimensions"]["total"]


def test_assignment_submission_stays_pending_without_score_or_history(client):
    register(client, "submit001")
    lab, _ = prepare_submission(client)
    lab_id = lab["lab_id"]
    first = client.post(f"/api/stage05/labs/{lab_id}/submit", json={"score": 100000})
    assert first.status_code == 409, first.text
    assert first.json()["detail"]["code"] == "POLICY_APPROVAL_PENDING"
    assert client.post(f"/api/stage05/labs/{lab_id}/submit", json={}).status_code == 409
    assert client.get("/api/student/grades").json()["records"] == []
    with student_lab._database() as connection:
        assert connection.execute("SELECT COUNT(*) FROM submissions WHERE mode = 'assignment'").fetchone()[0] == 0
        assert connection.execute("SELECT COUNT(*) FROM lab_events WHERE lab_id = ? AND action = 'submission_created'", (lab_id,)).fetchone()[0] == 0


def test_assignment_public_evidence_rejects_poison_and_accepts_valid_control():
    from assignment_evidence import AssignmentPublicEvidence
    from assignment_scoring import AssignmentPolicyPending, score_assignment

    public = {"measurements": {"i_mean": {"value": 0.1}}, "observation": {"marks": []},
        "plan": {"actions": []}, "execution": {"after": {"n_errors": 2, "n_bits": 10, "ber": 0.2}},
        "validation": {"results": []}, "analysis": {"conclusion": "Student-authored analysis."}}
    evidence = AssignmentPublicEvidence.model_validate(public)
    with pytest.raises(AssignmentPolicyPending):
        score_assignment(evidence)
    for poison in ("clean_reference", "clean_reference_metrics", "ber_theoretical", "theoretical_ber",
        "paired_clean", "paired_clean_iq", "answer_key", "private_corrected", "Practice", "hidden_scenario"):
        with pytest.raises(ValueError):
            AssignmentPublicEvidence.model_validate({**public, "execution": {poison: {"ber": 0.0}}})
    with pytest.raises(ValueError):
        AssignmentPublicEvidence.model_validate({**public, "unrecognized": True})
    with pytest.raises(TypeError):
        score_assignment({"measurements": {}})


def test_assignment_submission_query_and_scorer_have_no_private_repository_access(client, monkeypatch):
    register(client, "boundary001")
    lab, _ = prepare_submission(client)
    statements = []
    original_connect = student_lab.sqlite3.connect

    def traced_connect(*args, **kwargs):
        connection = original_connect(*args, **kwargs)
        connection.set_trace_callback(statements.append)
        return connection

    monkeypatch.setattr(student_lab.sqlite3, "connect", traced_connect)
    response = client.post(f"/api/stage05/labs/{lab['lab_id']}/submit", json={})
    assert response.status_code == 409
    submit_queries = [sql.casefold() for sql in statements if "from lab_runs" in sql.casefold()]
    assert submit_queries and all("private_json" not in sql and "scenario" not in sql for sql in submit_queries)
    with open(student_lab.__file__, encoding="utf-8") as source:
        scoring_source = source.read().split("def score_assignment", 1)
    assert len(scoring_source) == 1  # student_lab contains no scorer implementation
    import assignment_scoring
    assert "sqlite" not in assignment_scoring.__dict__
    assert "_database" not in assignment_scoring.__dict__


def test_assignment_six_stages_survive_reload_and_relogin_while_submission_is_pending(client):
    register(client, "reload001")
    lab, _ = prepare_submission(client)
    lab_id = lab["lab_id"]
    saved = client.get(f"/api/stage05/labs/{lab_id}").json()
    assert saved["stage"] == 5 and saved["completed_stages"] == [1, 2, 3, 4, 5]
    assert saved["measurements"] and saved["observation"] and saved["plan"]
    assert saved["execution"] and saved["validation"] and saved["analysis"]
    assert "clean_reference" not in saved and "ber_theoretical" not in saved
    assert saved["best_assignment_score"] is None

    assert client.post("/api/student/logout").json()["status"] == "logged_out"
    relogin = client.post("/api/student/login", json={
        "student_id": "reload001", "password": "CommDoctor-Test-Password-2026"})
    assert relogin.status_code == 200
    resumed = client.get("/api/stage05/labs/current?mode=assignment").json()
    assert resumed["lab_id"] == lab_id
    assert resumed["measurements"] == saved["measurements"]
    assert resumed["observation"] == saved["observation"]
    assert resumed["execution"] == saved["execution"]
    pending = client.post(f"/api/stage05/labs/{lab_id}/submit", json={})
    assert pending.status_code == 409 and pending.json()["detail"]["code"] == "POLICY_APPROVAL_PENDING"


def test_legacy_assignment_grade_rows_are_masked_and_private_snapshot_keys_are_removed(client):
    register(client, "legacy001")
    lab = client.post("/api/stage05/labs/start", json={"mode": "assignment"}).json()
    submission_id = "legacy-assignment-row"
    snapshot = {"mode": "assignment", "answer_key": {"scenario": "both"}, "seed": "123",
        "parameters": {"n_symbols": 4096, "ber_theoretical": 0.01},
        "initial_data": {"paired_clean_iq": [[1, 0]]},
        "initial_metrics": {"faulted": {"ber": 0.2}, "paired_clean": {"ber": 0.01}},
        "execution": {"private_corrected": [[1, 0]], "actions": ["remove_dc"]},
        "score": {"dimensions": {"total": 99}},
        "operation_log": [{"action": "legacy", "payload": {"clean_reference_metrics": {"ber": 0.01}}}]}
    with student_lab._database(write=True) as connection:
        connection.execute("""INSERT INTO submissions(submission_id, student_id, lab_id, lab_code, mode,
            attempt_number, total_score, dimension_scores_json, outcome, snapshot_json, submitted_at)
            VALUES(?, ?, ?, 'stage05', 'assignment', 1, 99, ?, 'improved', ?, '2026-12-15T00:00:00+00:00')""",
            (submission_id, "legacy001", lab["lab_id"], student_lab._json({"dimensions": {"total": 99}}),
                student_lab._json(snapshot)))
    record = client.get("/api/student/grades").json()["records"][0]
    assert record["status"] == "POLICY_APPROVAL_PENDING"
    assert record["total_score"] is None and record["best_score"] is None and record["dimension_scores"] is None
    detail = client.get(f"/api/student/grades/{submission_id}").json()
    assert detail["total_score"] is None and detail["dimension_scores"] is None
    serialized = json.dumps(detail["snapshot"], sort_keys=True).casefold()
    for forbidden in ("answer_key", "paired_clean", "paired_clean_iq", "ber_theoretical", "private_corrected", "clean_reference_metrics"):
        assert forbidden not in serialized


def test_assignment_history_queries_use_only_null_score_fields_and_sql_projection(client, monkeypatch):
    register(client, "historytrace001")
    lab = client.post("/api/stage05/labs/start", json={"mode": "assignment"}).json()
    with student_lab._database(write=True) as connection:
        connection.execute("""INSERT INTO submissions(submission_id, student_id, lab_id, lab_code, mode,
            attempt_number, total_score, dimension_scores_json, outcome, snapshot_json, submitted_at)
            VALUES('legacy-trace', ?, ?, 'stage05', 'assignment', 1, 88, '{}', 'improved', '{}', '2026-12-15')""",
            ("historytrace001", lab["lab_id"]))
    statements = []
    original_connect = student_lab.sqlite3.connect
    def traced_connect(*args, **kwargs):
        connection = original_connect(*args, **kwargs)
        connection.set_trace_callback(statements.append)
        return connection
    monkeypatch.setattr(student_lab.sqlite3, "connect", traced_connect)
    assert client.get("/api/student/grades").json()["records"][0]["total_score"] is None
    detail = client.get("/api/student/grades/legacy-trace")
    assert detail.status_code == 200
    assert detail.json()["total_score"] is None
    queries = [sql.casefold() for sql in statements if "from submissions" in sql.casefold()]
    assert all("select *" not in sql for sql in queries)
    assert any("select snapshot_json as internal_snapshot" in sql for sql in queries)
    assert all("json_extract" not in sql for sql in queries)


def test_assignment_lab_routes_project_legacy_private_json_before_application_read(client, monkeypatch):
    register(client, "legacyprivate001")
    lab = client.post("/api/stage05/labs/start", json={"mode": "assignment"}).json()
    with student_lab._database(write=True) as connection:
        connection.execute("""UPDATE lab_runs SET private_json = json_set(private_json,
            '$.clean_reference_metrics', json('{\"ber\":0.001}'),
            '$.ber_theoretical', 0.01, '$.scenario', 'both', '$.answer_key', json('{\"dc_offset\":0.35}'))
            WHERE lab_id = ?""", (lab["lab_id"],))
    statements = []
    original_connect = student_lab.sqlite3.connect
    def traced_connect(*args, **kwargs):
        connection = original_connect(*args, **kwargs)
        connection.set_trace_callback(statements.append)
        return connection
    monkeypatch.setattr(student_lab.sqlite3, "connect", traced_connect)
    response = client.get(f"/api/stage05/labs/{lab['lab_id']}")
    assert response.status_code == 200, response.text
    payload = json.dumps(response.json()).casefold()
    assert "clean_reference" not in payload and "ber_theoretical" not in payload and "answer_key" not in payload
    queries = [sql.casefold() for sql in statements if "from lab_runs" in sql.casefold()]
    assert any("json_object" in sql and "json_extract" in sql for sql in queries)
    assert all("select *" not in sql for sql in queries)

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

    submitted_lab, _ = prepare_submission(client, mode="practice")
    receipt = client.post(f"/api/stage05/labs/{submitted_lab['lab_id']}/submit", json={}).json()
    assert receipt["practice_review"]["actual_fault"]["scenario"] == "both"
    detail = client.get(f"/api/student/grades/{receipt['submission_id']}").json()
    assert detail["practice_review"]["actual_fault"]["scenario"] == "both"
    assert "answer_key" not in detail["snapshot"]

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





def test_r1_assignment_nested_execution_allowlist_and_unknown_history_fail_closed(client):
    register(client, "r1history001")
    lab = client.post("/api/stage05/labs/start", json={"mode": "assignment"}).json()
    raw = {"mode": "assignment", "lab_id": lab["lab_id"], "lab_code": "stage05",
        "parameters": {"n_symbols": 4096, "ber_theoretical": 0.001, "extension": {"ok": 1}},
        "initial_metrics": {"faulted": {"ber": 0.2}, "paired_clean": {"ber": 0.001}},
        "execution": {"actions": ["remove_dc"], "before": {"n_errors": 8, "n_bits": 4096, "ber": 0.002, "clean_reference": [1]},
            "after": {"n_errors": 3, "n_bits": 4096, "ber": 0.0007}, "residual_dc_i": 0.01,
            "clean_reference": [[99, 99]], "clean_reference_metrics": {"ber": 0},
            "private_corrected": [[100, 100]], "nested": {"clean_reference": "secret"}},
        "validation": {"passed": True}, "analysis": {"summary": "kept"},
        "operation_log": [{"action": "legacy", "payload": {"clean_reference_metrics": {"ber": 0}}}]}
    sid = "r1-assignment-nested"
    with student_lab._database(write=True) as db:
        db.execute("INSERT INTO submissions(submission_id,student_id,lab_id,lab_code,mode,attempt_number,total_score,dimension_scores_json,outcome,snapshot_json,submitted_at) VALUES(?,?,?,'stage05','assignment',1,88,'{}','pending',?, '2026-12-16')",
            (sid, "r1history001", lab["lab_id"], student_lab._json(raw)))
    before = student_lab._json(raw)
    response = client.get(f"/api/student/grades/{sid}")
    assert response.status_code == 200
    body = response.json()
    encoded = json.dumps(body, sort_keys=True).casefold()
    assert "clean_reference" not in encoded and "clean_reference_metrics" not in encoded and "private_corrected" not in encoded
    assert body["snapshot"]["execution"]["actions"] == ["remove_dc"]
    assert body["snapshot"]["execution"]["after"]["ber"] == 0.0007
    assert body["snapshot"]["analysis"] == {"summary": "kept"}
    assert body["status"] == "POLICY_APPROVAL_PENDING" and body["total_score"] is None
    with student_lab._database() as db:
        assert db.execute("SELECT snapshot_json FROM submissions WHERE submission_id=?", (sid,)).fetchone()[0] == before
    evidence_dir = __import__("os").environ.get("R1_SQLITE_EVIDENCE_DIR")
    if evidence_dir:
        import shutil
        target = Path(evidence_dir)
        target.mkdir(parents=True, exist_ok=True)
        shutil.copy2(Path(__import__("os").environ["COMMDOC_DATA_DIR"]) / "student-lab.sqlite3",
            target / "evidence_student_lab_temp.sqlite3")
        (target / "evidence_assignment_raw_snapshot.json").write_text(before, encoding="utf-8")


def test_r1_unknown_history_mode_fails_closed(monkeypatch):
    from contextlib import contextmanager
    from fastapi import HTTPException
    class FakeConnection:
        def execute(self, *_args):
            class Result:
                def fetchone(self):
                    return {"submission_id": "unknown", "lab_id": "lab", "mode": "unknown",
                        "attempt_number": 1, "total_score": 99, "dimension_scores_json": "{}",
                        "outcome": "pending", "submitted_at": "2026-12-16"}
            return Result()
    @contextmanager
    def fake_database():
        yield FakeConnection()
    monkeypatch.setattr(student_lab, "_require_student", lambda _request: {"student_id": "s"})
    monkeypatch.setattr(student_lab, "_database", fake_database)
    with pytest.raises(HTTPException) as error:
        student_lab.student_grade_detail("unknown", None)
    assert error.value.status_code == 409


def test_r1_practice_history_preserves_complete_review_structure(client):
    register(client, "r1practice001")
    lab = client.post("/api/stage05/labs/start", json={"mode": "practice"}).json()
    snapshot = {"mode": "practice", "lab_id": lab["lab_id"], "seed": "123",
        "parameters": {"n_symbols": 4096, "ber_theoretical": 0.012345},
        "initial_metrics": {"faulted": {"ber": 0.2}, "paired_clean": {"ber": 0.012345, "nested": [1, 2]}},
        "answer_key": {"scenario": "both", "dc_offset": 0.35},
        "execution": {"actions": ["remove_dc"], "clean_reference": [[1, 2]], "private_corrected": [[2, 3]]},
        "practice_review": {"custom": {"v": [1, 2]}}, "operation_log": [{"action": "x", "payload": {"a": 1}}]}
    with student_lab._database(write=True) as db:
        db.execute("INSERT INTO submissions(submission_id,student_id,lab_id,lab_code,mode,attempt_number,total_score,dimension_scores_json,outcome,snapshot_json,submitted_at) VALUES('r1-practice','r1practice001',?,'stage05','practice',1,91,'{}','improved',?, '2026-12-16')",
            (lab["lab_id"], student_lab._json(snapshot)))
    body = client.get("/api/student/grades/r1-practice").json()
    assert body["snapshot"]["execution"]["clean_reference"] == [[1, 2]]
    assert body["snapshot"]["parameters"]["ber_theoretical"] == 0.012345
    assert body["practice_review"]["paired_clean_metrics"] == snapshot["initial_metrics"]["paired_clean"]
    assert body["snapshot"]["practice_review"] == snapshot["practice_review"]
    assert body["total_score"] == 91
