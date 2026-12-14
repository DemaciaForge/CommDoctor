from __future__ import annotations

import json
import sys
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).parent))

import student_lab
from main import app

FORBIDDEN = {
    "clean_reference", "clean_reference_metrics", "paired_clean", "paired_clean_metrics",
    "paired_clean_iq", "answer_key", "seed", "scenario", "dc_offset", "epsilon",
    "bits", "symbols", "received_iq", "private_corrected", "ber_recovery_fraction",
}


def _walk_keys(value):
    if isinstance(value, dict):
        for key, child in value.items():
            yield key
            yield from _walk_keys(child)
    elif isinstance(value, list):
        for child in value:
            yield from _walk_keys(child)


def _assert_assignment_safe(response):
    assert response.status_code < 400, response.text
    payload = response.json()
    leaked = FORBIDDEN & set(_walk_keys(payload))
    assert not leaked, f"assignment student API leaked nested private keys: {sorted(leaked)}"
    return payload



def test_every_student_assignment_json_response_filters_private_baselines_and_history(tmp_path, monkeypatch):
    monkeypatch.setenv("COMMDOC_DATA_DIR", str(tmp_path))
    with TestClient(app) as client:
        responses = []
        created = client.post("/api/student/register", json={
            "student_id": "r21-audit-student", "display_name": "隔离测试学生",
            "password": "Stage05-Private-Test-2026",
        })
        assert created.status_code == 200
        responses.append(created)
        _assert_assignment_safe(created)
        _assert_assignment_safe(client.get("/api/student/me"))

        start = client.post("/api/stage05/labs/start", json={"mode": "assignment"})
        lab = _assert_assignment_safe(start)
        responses.append(start)
        lab_id = lab["lab_id"]
        responses.extend([
            client.get("/api/stage05/labs/current?mode=assignment"),
            client.get(f"/api/stage05/labs/{lab_id}"),
        ])
        for response in responses[2:]:
            _assert_assignment_safe(response)
        assert client.get(f"/api/stage05/labs/{lab_id}/hints").status_code == 403

        private = student_lab._simulate(913, "both", 0.35, 0.02)
        with student_lab._database(write=True) as connection:
            connection.execute("UPDATE lab_runs SET private_json = ?, scenario = ? WHERE lab_id = ?",
                (student_lab._json(private), "both", lab_id))

        measure = client.post(f"/api/stage05/labs/{lab_id}/measure", json={"tools": ["i_mean", "iq_balance", "phase_spectrum"]})
        _assert_assignment_safe(measure)
        observe = client.post(f"/api/stage05/labs/{lab_id}/observe", json={
            "marks": [{"region_id": i, "fault_type": fault} for i in range(8) for fault in ("dc_offset", "frequency_offset")],
            "note": "多区段 I 路均值和相位频谱的实测变化支持双故障假设。",
        })
        _assert_assignment_safe(observe)
        plan = client.post(f"/api/stage05/labs/{lab_id}/plan", json={
            "diagnosed_faults": ["dc_offset", "frequency_offset"], "dc_estimator": "mean", "frequency_estimator": "fft",
            "actions": ["remove_dc", "derotate"], "evidence_refs": ["i_mean", "phase_spectrum", "initial_ber"],
            "evidence_arguments": [
                {"evidence_ref": "i_mean", "fault_hypothesis": "dc_offset", "relationship": "supports"},
                {"evidence_ref": "phase_spectrum", "fault_hypothesis": "frequency_offset", "relationship": "supports"},
            ], "risk_acknowledgements": ["finite_sample", "estimator_bias"],
            "expected_metrics": ["ber", "residual_dc"], "planned_dc_gain": 1.0, "planned_frequency_gain": 1.0,
            "rationale": "区段均值显示基线变化，频谱和相位斜率支持频偏判断；采用去 DC 后估频的路径。",
        })
        _assert_assignment_safe(plan)
        preview = client.post(f"/api/stage05/labs/{lab_id}/preview", json={
            "actions": ["remove_dc", "derotate"], "dc_gain": 1.0, "frequency_gain": 1.0,
        })
        preview_json = _assert_assignment_safe(preview)
        result = preview_json["preview"]
        execute = client.post(f"/api/stage05/labs/{lab_id}/execute", json={
            "actions": ["remove_dc", "derotate"], "dc_gain": 1.0, "frequency_gain": 1.0,
        })
        executed = _assert_assignment_safe(execute)
        execution = executed["execution"]
        validate = client.post(f"/api/stage05/labs/{lab_id}/validate", json={
            "checks": ["paired_ber", "residual_dc", "residual_frequency", "constellation_evm"],
        })
        _assert_assignment_safe(validate)
        outcome = "improved" if execution["after"]["ber"] < execution["before"]["ber"] else "worsened" if execution["after"]["ber"] > execution["before"]["ber"] else "unchanged"
        dc, freq = abs(execution["residual_dc_i"]), abs(execution["residual_frequency_fft"])
        residual = "both_remain" if dc > 0.12 and freq > 0.004 else "dc_remains" if dc > 0.12 else "frequency_remains" if freq > 0.004 else "both_resolved"
        analysis = client.post(f"/api/stage05/labs/{lab_id}/analysis", json={
            "finding_summary": "本帧的多区段测量与频谱结果用于判断接收端故障。" * 2,
            "quality_change": outcome,
            "quality_analysis": "提交的 BER 数值来自本次执行返回值，并应结合其有限样本属性解释。" * 2,
            "resolution_analysis": "处理是否完成还需结合残留 DC 和频偏的服务器测量结果判断。" * 2,
            "tradeoff_analysis": "估计器和动作顺序影响同一接收帧的测量误差与处理质量。" * 2,
            "residual_analysis": "AWGN 与有限帧长可能造成残余误差，单次结果不代表所有信道条件。" * 2,
            "conclusion": "本结论由服务器实际执行数值支撑，并保留对文字解释的教师复核。" * 2,
            "metric_refs": ["before_ber", "after_ber", "residual_dc"],
            "metric_claims": [
                {"metric": "before_ber", "observed_value": execution["before"]["ber"]},
                {"metric": "after_ber", "observed_value": execution["after"]["ber"]},
                {"metric": "residual_dc", "observed_value": dc},
            ], "residual_judgement": residual,
            "limitation_tags": ["finite_sample", "awgn"],
        })
        _assert_assignment_safe(analysis)
        receipt = client.post(f"/api/stage05/labs/{lab_id}/submit", json={"score": 100000})
        receipt_json = _assert_assignment_safe(receipt)
        assert receipt_json["review"]["text_semantics_scored_automatically"] is False
        assert receipt_json["review"]["teacher_review_required"] is True
        grade_list = client.get("/api/student/grades")
        grades = _assert_assignment_safe(grade_list)
        detail_response = client.get(f"/api/student/grades/{receipt_json['submission_id']}")
        detail = _assert_assignment_safe(detail_response)
        assert "paired_clean" not in detail["snapshot"].get("initial_metrics", {})
        assert "paired_clean_iq" not in detail["snapshot"].get("initial_data", {})
        assert "clean_reference" not in detail["snapshot"].get("execution", {})

        # The server-side ledger and grading snapshot must retain private references.
        with student_lab._database() as connection:
            row = connection.execute("SELECT private_json FROM lab_runs WHERE lab_id = ?", (lab_id,)).fetchone()
            submission_row = connection.execute("SELECT snapshot_json FROM submissions WHERE submission_id = ?", (receipt_json["submission_id"],)).fetchone()
        server_private = json.loads(row["private_json"])
        server_snapshot = json.loads(submission_row["snapshot_json"])
        assert server_private["clean_reference_metrics"] == private["clean_reference_metrics"]
        assert server_private["clean_reference"]
        assert server_snapshot["initial_metrics"]["paired_clean"] == private["clean_reference_metrics"]
        assert server_snapshot["execution"]["clean_reference"] == private["clean_reference_metrics"]
        assert "ber_recovery_fraction" in server_snapshot["score"]["criteria"]
        assert "ber_recovery_fraction" not in detail["snapshot"]["score"]["criteria"]

        logout = client.post("/api/student/logout", json={})
        assert logout.status_code == 200
        login = client.post("/api/student/login", json={"student_id": "r21-audit-student", "password": "Stage05-Private-Test-2026"})
        assert login.status_code == 200
        _assert_assignment_safe(login)
        _assert_assignment_safe(client.get("/api/student/me"))


def test_practice_mode_keeps_its_existing_reference_review(tmp_path, monkeypatch):
    monkeypatch.setenv("COMMDOC_DATA_DIR", str(tmp_path))
    with TestClient(app) as client:
        register = client.post("/api/student/register", json={
            "student_id": "r21-practice-student", "display_name": "练习学生",
            "password": "Stage05-Private-Test-2026",
        })
        assert register.status_code == 200
        lab = client.post("/api/stage05/labs/start", json={"mode": "practice"}).json()
        assert "clean_reference" in lab
        assert "ber_theoretical" in lab
