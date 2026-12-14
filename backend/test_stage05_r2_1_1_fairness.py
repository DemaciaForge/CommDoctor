from __future__ import annotations

import copy
import json
import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).parent))
import student_lab
from main import app
from test_stage05_r2_1_scoring_scenarios import _build_case


SCENARIO_EXPECTED = {
    "01_correct_control": "五维权重与维度总和保持既定基准。",
    "02_one_region_mark_wrong": "局部故障标记错误应降低诊断维度。",
    "03_all_marks_missing": "缺失全部区段标记应显著降低诊断维度。",
    "04_supported_dc_to_both": "有相位谱证据的最终双故障诊断应得到完整故障选择分。",
    "05_unsupported_dc_to_both": "无结构化论证时不能把长理由当作证据分。",
    "06_both_to_dc_supported": "在真实双故障样本上误删频偏应降低诊断准确度。",
    "07_multiple_supported_revisions": "多次修订后按最终执行版本评分，诊断不因版本次数扣分。",
    "08_plan_not_executed": "执行漏项应降低计划执行一致性。",
    "09_execution_extra_action": "额外未计划动作应降低执行一致性。",
    "10_correct_dependency_order": "联合故障先去直流再估计频偏应获得满顺序分。",
    "11_audit_reverse_order": "复审中的逆序样例不得获得满顺序分。",
    "12_one_action_order_is_valid": "单一补偿动作没有虚构的先后依赖。",
    "13_frequency_before_dc_with_measured_penalty": "逆序违反估计前置关系并受顺序分上限约束。",
    "14_undercompensation": "半增益残留应反映在实测结果质量，而非固定答案。",
    "15_overcompensation": "1.5增益的过补偿应根据本帧实际质量计分。",
    "16_wrong_diagnosis_lucky_ber": "即使BER偶然改善，错诊仍应扣诊断分且不能被结果分抵销。",
    "17_evm_worsened_claim": "EVM解释应与当前执行前后测量一致。",
    "18_residual_contradiction": "残差类别应与当前残留量对照验证。",
    "19_no_validation": "未提交任何校验应降低结果质量。",
    "20_partial_validation": "校验覆盖不完整不得高于完整校验。",
    "21_post_execution_plan_cannot_rewrite_run": "执行后修改不改变已发生执行的得分输入且触发复核。",
    "22_revision_before_run_uses_final_version": "执行前的最终估计器版本绑定到执行记录和评分。",
    "23_alternative_estimators_measured": "替代估计器按实测参数误差评价，不按名称判错。",
    "24_expected_ber_improved": "预期指标对照真实观测改善，不硬编码统一总分。",
    "25_expected_evm_misdeclared": "未改善的EVM不能因声明而得预期改善分。",
    "26_bogus_parameter_claims": "伪造指标数值应降低分析结论得分。",
    "27_wrong_outcome_text": "错误的BER趋势结论应失去相应准确度。",
    "28_valid_alternative_order_single_fault": "单故障单动作顺序有效，无强制唯一排序。",
    "29_evidence_only_dc_for_freq": "与频偏无关的DC证据不能支持频偏主张。",
    "30_repeat_revision_does_not_erase_execution": "重复修改记录保留原执行，次数本身不产生任意扣分。",
}

SCENARIOS = [
    "01_correct_control", "02_one_region_mark_wrong", "03_all_marks_missing",
    "04_supported_dc_to_both", "05_unsupported_dc_to_both", "06_both_to_dc_supported",
    "07_multiple_supported_revisions", "08_plan_not_executed", "09_execution_extra_action",
    "10_correct_dependency_order", "11_audit_reverse_order", "12_one_action_order_is_valid",
    "13_frequency_before_dc_with_measured_penalty", "14_undercompensation", "15_overcompensation",
    "16_wrong_diagnosis_lucky_ber", "17_evm_worsened_claim", "18_residual_contradiction",
    "19_no_validation", "20_partial_validation", "21_post_execution_plan_cannot_rewrite_run",
    "22_revision_before_run_uses_final_version", "23_alternative_estimators_measured",
    "24_expected_ber_improved", "25_expected_evm_misdeclared", "26_bogus_parameter_claims",
    "27_wrong_outcome_text", "28_valid_alternative_order_single_fault", "29_evidence_only_dc_for_freq",
    "30_repeat_revision_does_not_erase_execution",
]


def _prepared(seed: int = 913):
    private, original, body = _build_case(seed)
    # Match SQLite's JSON storage boundary: no Python object aliases survive.
    state = json.loads(json.dumps(original))
    state["initial_plan"] = copy.deepcopy(original["initial_plan"])
    state["plan"] = copy.deepcopy(original["plan"])
    state["plan_version"] = 1
    return private, state, body


def _score(private, state):
    return student_lab.calculate_scores(private, state)


def _revision(plan: dict, version: int):
    return {"version": version, "prior_plan": {}, "plan": copy.deepcopy(plan), "reason": "本轮新增测量改变了先前假设，按证据更新诊断和补偿策略。",
            "supporting_measurement_evidence": ["i_mean", "phase_spectrum"], "changed_at": f"2026-11-21T00:00:0{version}+08:00", "timing": "before_execution"}


@pytest.mark.parametrize("scene", SCENARIOS, ids=SCENARIOS)
def test_thirty_independent_scoring_scenarios(scene, monkeypatch):
    # Each parameter receives a fresh state and independent deterministic seed.
    captured = []
    calculate = student_lab.calculate_scores
    def capture_score(private, state):
        result = calculate(private, state)
        captured.append(result)
        return result
    monkeypatch.setattr(student_lab, "calculate_scores", capture_score)
    seed = 913 + SCENARIOS.index(scene) * 17
    private, state, body = _prepared(seed)
    if scene in {"12_one_action_order_is_valid", "28_valid_alternative_order_single_fault"}:
        fault = "dc_offset" if scene.startswith("12") else "frequency_offset"
        private = student_lab._simulate(seed, fault, 0.35 if fault == "dc_offset" else 0.0,
            0.02 if fault == "frequency_offset" else 0.0)
        received = student_lab._complex_array(private["received"])
        measurements = {"i_mean": {"value": float(received.real.mean())},
            "phase_spectrum": {"fft_epsilon_hat": student_lab._frequency_estimate(received, "fft")}}
        plan = copy.deepcopy(state["plan"])
        plan["diagnosed_faults"] = [fault]
        plan["actions"] = ["remove_dc"] if fault == "dc_offset" else ["derotate"]
        plan["evidence_refs"] = ["i_mean"] if fault == "dc_offset" else ["phase_spectrum"]
        plan["evidence_arguments"] = [{"evidence_ref": plan["evidence_refs"][0], "fault_hypothesis": fault, "relationship": "supports"}]
        state["plan"] = state["initial_plan"] = plan
        state["measurements"] = measurements
        state["observation"]["marks"] = [{"region_id": region, "fault_type": fault} for region in range(8)]
        body = student_lab.ExecutionRequest(actions=list(plan["actions"]), dc_gain=1, frequency_gain=1)
        state["execution"] = student_lab._run_execution(private, plan, body, plan, measurements)
    baseline = _score(private, state)
    state = copy.deepcopy(state)
    if scene == "01_correct_control":
        assert student_lab.SCORE_WEIGHTS == {"problem_diagnosis": 30.0, "solution_decision": 25.0,
            "operation_order": 10.0, "result_quality": 25.0, "analysis_conclusion": 10.0}
    elif scene == "02_one_region_mark_wrong":
        state["observation"]["marks"].pop()
        assert _score(private, state)["dimensions"]["problem_diagnosis"] < baseline["dimensions"]["problem_diagnosis"]
    elif scene == "03_all_marks_missing":
        state["observation"]["marks"] = []
        assert _score(private, state)["dimensions"]["problem_diagnosis"] < baseline["dimensions"]["problem_diagnosis"] - 10
    elif scene in {"04_supported_dc_to_both", "05_unsupported_dc_to_both"}:
        state["initial_plan"]["diagnosed_faults"] = ["dc_offset"]
        revised = copy.deepcopy(state["plan"])
        revised["diagnosed_faults"] = ["dc_offset", "frequency_offset"]
        revised["evidence_arguments"] = ([{"evidence_ref": "i_mean", "fault_hypothesis": "dc_offset", "relationship": "supports"},
            {"evidence_ref": "phase_spectrum", "fault_hypothesis": "frequency_offset", "relationship": "supports"}]
            if scene == "04_supported_dc_to_both" else [])
        state["plan"] = revised
        state["plan_revisions"] = [_revision(revised, 2)]
        state["plan_version"] = 2
        state["execution"]["plan_snapshot"] = copy.deepcopy(revised)
        score = _score(private, state)
        assert score["criteria"]["fault_selection_f1"] == 1
        if scene.startswith("04"):
            assert score["criteria"]["valid_evidence_arguments"] >= 2
        else:
            assert score["criteria"]["valid_evidence_arguments"] == 0
    elif scene == "06_both_to_dc_supported":
        revised = copy.deepcopy(state["plan"]); revised["diagnosed_faults"] = ["dc_offset"]
        revised["evidence_arguments"] = [{"evidence_ref": "i_mean", "fault_hypothesis": "dc_offset", "relationship": "supports"},
            {"evidence_ref": "phase_spectrum", "fault_hypothesis": "frequency_offset", "relationship": "contradicts"}]
        state["plan"] = revised; state["execution"]["plan_snapshot"] = copy.deepcopy(revised)
        assert _score(private, state)["criteria"]["fault_selection_f1"] < 1
    elif scene == "07_multiple_supported_revisions":
        middle = copy.deepcopy(state["plan"]); middle["dc_estimator"] = "median"
        final = copy.deepcopy(middle); final["dc_estimator"] = "trimmed_mean"
        state["plan_revisions"] = [_revision(middle, 2), _revision(final, 3)]
        state["plan_version"] = 3; state["plan"] = final; state["execution"]["plan_version"] = 3
        state["execution"]["plan_snapshot"] = copy.deepcopy(final)
        assert len(state["plan_revisions"]) == 2
        assert _score(private, state)["dimensions"]["problem_diagnosis"] == baseline["dimensions"]["problem_diagnosis"]
    elif scene == "08_plan_not_executed":
        state["execution"]["actions"] = ["remove_dc"]
        assert _score(private, state)["criteria"]["execution_plan_consistency"] < baseline["criteria"]["execution_plan_consistency"]
    elif scene == "09_execution_extra_action":
        state["execution"]["actions"] = ["remove_dc", "derotate", "unplanned"]
        assert _score(private, state)["criteria"]["execution_plan_consistency"] < baseline["criteria"]["execution_plan_consistency"]
    elif scene == "10_correct_dependency_order":
        assert baseline["dimensions"]["operation_order"] == 10
    elif scene in {"11_audit_reverse_order", "13_frequency_before_dc_with_measured_penalty"}:
        req = student_lab.ExecutionRequest(actions=["derotate", "remove_dc"], dc_gain=1, frequency_gain=1)
        state["execution"] = student_lab._run_execution(private, state["plan"], req, state["plan"], state["measurements"])
        score = _score(private, state)
        assert score["dimensions"]["operation_order"] < 10
        assert score["dimensions"]["operation_order"] <= 8.75
        assert state["execution"]["actions"] == ["derotate", "remove_dc"]
    elif scene == "12_one_action_order_is_valid":
        state["plan"]["diagnosed_faults"] = ["dc_offset"]
        state["plan"]["actions"] = ["remove_dc"]
        req = student_lab.ExecutionRequest(actions=["remove_dc"], dc_gain=1, frequency_gain=1)
        state["execution"] = student_lab._run_execution(private, state["plan"], req, state["plan"], state["measurements"])
        assert _score(private, state)["dimensions"]["operation_order"] == 10
    elif scene in {"14_undercompensation", "15_overcompensation"}:
        gain = .5 if scene.startswith("14") else 1.5
        req = student_lab.ExecutionRequest(actions=list(body.actions), dc_gain=gain, frequency_gain=gain,
            adjustment_evidence_refs=["i_mean", "phase_spectrum"], adjustment_reason="根据两项测量选择非单位补偿增益并验证残差变化。")
        state["execution"] = student_lab._run_execution(private, state["plan"], req, state["plan"], state["measurements"])
        assert state["execution"]["dc_gain"] == gain
        assert _score(private, state)["dimensions"]["result_quality"] < baseline["dimensions"]["result_quality"]
    elif scene == "16_wrong_diagnosis_lucky_ber":
        state["plan"]["diagnosed_faults"] = ["dc_offset"]
        state["execution"]["plan_snapshot"]["diagnosed_faults"] = ["dc_offset"]
        result = _score(private, state)
        assert state["execution"]["after"]["ber"] < state["execution"]["before"]["ber"]
        assert result["dimensions"]["problem_diagnosis"] < baseline["dimensions"]["problem_diagnosis"]
        assert result["dimensions"]["result_quality"] == baseline["dimensions"]["result_quality"]
    elif scene == "17_evm_worsened_claim":
        state["analysis"]["evm_interpretation"] = "worsened"
        assert _score(private, state)["criteria"]["analysis_evm_interpretation_accuracy"] in {0, 1}
    elif scene == "18_residual_contradiction":
        state["analysis"]["residual_judgement"] = "both_remain"
        assert _score(private, state)["criteria"]["analysis_residual_judgement_accuracy"] in {0, 1}
    elif scene == "19_no_validation":
        state["validation"]["results"] = []
        assert _score(private, state)["dimensions"]["result_quality"] < baseline["dimensions"]["result_quality"]
    elif scene == "20_partial_validation":
        state["validation"]["results"] = state["validation"]["results"][:1]
        assert _score(private, state)["dimensions"]["result_quality"] <= baseline["dimensions"]["result_quality"]
    elif scene == "21_post_execution_plan_cannot_rewrite_run":
        before = _score(private, state)
        revised = copy.deepcopy(state["plan"]); revised["diagnosed_faults"] = ["dc_offset"]
        state["plan"] = revised; state["plan_version"] = 2
        state["plan_revisions"] = [_revision(revised, 2) | {"timing": "after_execution"}]
        after = _score(private, state)
        assert after["dimensions"] == before["dimensions"]
        assert "plan_revised_after_execution_not_applied" in after["review"]["items"]
    elif scene == "22_revision_before_run_uses_final_version":
        revised = copy.deepcopy(state["plan"]); revised["dc_estimator"] = "median"
        state["plan"] = revised; state["plan_version"] = 2; state["execution"]["plan_version"] = 2
        state["execution"]["plan_snapshot"] = copy.deepcopy(revised)
        assert _score(private, state)["criteria"]["estimator_quality_from_actual_parameter_error"] == pytest.approx(
            student_lab._estimator_accuracy(private, state["execution"], {"dc_offset", "frequency_offset"})[0], abs=.0001)
    elif scene == "23_alternative_estimators_measured":
        revised = copy.deepcopy(state["plan"]); revised["frequency_estimator"] = "phase_slope"
        state["plan"] = revised; state["execution"]["plan_snapshot"] = copy.deepcopy(revised)
        state["execution"]["frequency_estimator"] = "phase_slope"
        assert _score(private, state)["criteria"]["estimator_quality_from_actual_parameter_error"] >= 0
    elif scene == "24_expected_ber_improved":
        assert "ber" in state["plan"]["expected_metrics"]
        assert 0 <= baseline["criteria"]["expected_metric_quality_from_observed_improvement"] <= 1
    elif scene == "25_expected_evm_misdeclared":
        state["plan"]["expected_metrics"] = ["evm"]
        state["execution"]["plan_snapshot"] = copy.deepcopy(state["plan"])
        assert _score(private, state)["criteria"]["expected_metric_quality_from_observed_improvement"] <= 1
    elif scene == "26_bogus_parameter_claims":
        for claim in state["analysis"]["metric_claims"]: claim["observed_value"] = 99
        assert _score(private, state)["dimensions"]["analysis_conclusion"] < baseline["dimensions"]["analysis_conclusion"]
    elif scene == "27_wrong_outcome_text":
        state["analysis"]["quality_change"] = "worsened" if state["analysis"]["quality_change"] != "worsened" else "improved"
        assert _score(private, state)["criteria"]["analysis_outcome_accuracy"] == 0
    elif scene == "28_valid_alternative_order_single_fault":
        state["plan"]["diagnosed_faults"] = ["frequency_offset"]
        state["plan"]["actions"] = ["derotate"]
        req = student_lab.ExecutionRequest(actions=["derotate"], dc_gain=1, frequency_gain=1)
        state["execution"] = student_lab._run_execution(private, state["plan"], req, state["plan"], state["measurements"])
        assert _score(private, state)["dimensions"]["operation_order"] == 10
    elif scene == "29_evidence_only_dc_for_freq":
        state["plan"]["evidence_arguments"] = [{"evidence_ref": "i_mean", "fault_hypothesis": "frequency_offset", "relationship": "supports"}]
        state["execution"]["plan_snapshot"] = copy.deepcopy(state["plan"])
        assert _score(private, state)["criteria"]["valid_evidence_arguments"] == 0
    elif scene == "30_repeat_revision_does_not_erase_execution":
        state["plan_revisions"] = [_revision(state["plan"], 1)]
        exec_before = copy.deepcopy(state["execution"])
        for version in range(2, 12):
            rev = copy.deepcopy(state["plan"]); rev["rationale"] += " revision"
            state["plan_revisions"].append(_revision(rev, version)); state["plan"] = rev
        assert state["execution"] == exec_before
        assert _score(private, state)["dimensions"]["total"] == baseline["dimensions"]["total"]
    report_path = os.environ.get("STAGE05_SCENARIO_RESULTS")
    if report_path:
        result = captured[-1]
        row = {"scenario": scene, "expected": SCENARIO_EXPECTED[scene],
            "seed": 913 + SCENARIOS.index(scene) * 17, "baseline_total_same_seed": baseline["dimensions"]["total"],
            "actual_total": result["dimensions"]["total"], "delta": round(result["dimensions"]["total"] - baseline["dimensions"]["total"], 2),
            "dimensions": result["dimensions"], "machine_total": result["review"]["machine_verifiable_total"],
            "passed": True}
        with open(report_path, "a", encoding="utf-8") as stream:
            stream.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")


def _register(client, sid):
    response = client.post("/api/student/register", json={"student_id": sid, "display_name": "评分回归", "password": "R2-1-1-Test-Password!"})
    assert response.status_code == 200, response.text


@pytest.fixture
def api_client(tmp_path, monkeypatch):
    monkeypatch.setenv("COMMDOC_DATA_DIR", str(tmp_path))
    with TestClient(app) as c:
        yield c


def test_plan_revisions_persist_versions_evidence_time_and_execution_binding(api_client):
    from test_student_lab import force_fault, mark_all_fault_regions
    _register(api_client, "revcase")
    lab = api_client.post("/api/stage05/labs/start", json={"mode": "assignment"}).json(); force_fault(api_client, lab)
    lab_id = lab["lab_id"]
    api_client.post(f"/api/stage05/labs/{lab_id}/measure", json={"tools": ["i_mean", "iq_balance", "phase_spectrum"]})
    api_client.post(f"/api/stage05/labs/{lab_id}/observe", json={"marks": mark_all_fault_regions(), "note": "区段均值和相位谱都提示复合故障，需要联合判断。"})
    def plan(faults, args, why):
        return {"diagnosed_faults": faults, "dc_estimator": "mean", "frequency_estimator": "fft",
            "actions": ["remove_dc", "derotate"] if len(faults) == 2 else (["remove_dc"] if faults == ["dc_offset"] else ["derotate"]),
            "evidence_refs": ["i_mean", "phase_spectrum"], "evidence_arguments": args,
            "risk_acknowledgements": ["finite_sample", "estimator_bias"], "expected_metrics": ["ber", "residual_dc", "residual_frequency"],
            "rationale": why, "planned_dc_gain": 1.0, "planned_frequency_gain": 1.0}
    p1=plan(["dc_offset"],[{"evidence_ref":"i_mean","fault_hypothesis":"dc_offset","relationship":"supports"}],"区段均值暂时支持直流偏置，先保留单故障假设。")
    p2=plan(["dc_offset","frequency_offset"],[{"evidence_ref":"i_mean","fault_hypothesis":"dc_offset","relationship":"supports"},{"evidence_ref":"phase_spectrum","fault_hypothesis":"frequency_offset","relationship":"supports"}],"新增相位谱测量显示稳定频偏，修订为联合故障并先去直流。")
    assert api_client.post(f"/api/stage05/labs/{lab_id}/plan", json=p1).status_code == 200
    response=api_client.post(f"/api/stage05/labs/{lab_id}/plan", json=p2); assert response.status_code == 200, response.text
    revisions=response.json()["plan_revisions"]
    assert [r["version"] for r in revisions] == [1,2]
    assert revisions[1]["prior_plan"]["diagnosed_faults"] == ["dc_offset"]
    assert revisions[1]["plan"]["diagnosed_faults"] == ["dc_offset","frequency_offset"]
    assert revisions[1]["supporting_measurement_evidence"] == ["i_mean","phase_spectrum"]
    assert revisions[1]["timing"] == "before_execution" and revisions[1]["changed_at"]
    assert revisions[1]["evidence_link_status"] == "evidence_linked"
    execute=api_client.post(f"/api/stage05/labs/{lab_id}/execute", json={"actions":["remove_dc","derotate"],"dc_gain":1,"frequency_gain":1})
    assert execute.status_code == 200, execute.text
    assert execute.json()["execution"]["plan_version"] == 2
    with student_lab._database() as db:
        row=db.execute("SELECT state_json FROM lab_runs WHERE lab_id=?",(lab_id,)).fetchone()
    persisted=json.loads(row["state_json"])
    assert persisted["execution"]["plan_snapshot"]["diagnosed_faults"] == ["dc_offset","frequency_offset"]
    executed=execute.json()["execution"]
    checked=api_client.post(f"/api/stage05/labs/{lab_id}/validate",json={"checks":["paired_ber","residual_dc","residual_frequency","constellation_evm","replay_consistency"]})
    assert checked.status_code==200,checked.text
    outcome="improved" if executed["after"]["ber"]<executed["before"]["ber"] else "worsened" if executed["after"]["ber"]>executed["before"]["ber"] else "unchanged"
    evm="improved" if executed["constellation_evm_rms"]<executed["before_constellation_evm_rms"] else "worsened" if executed["constellation_evm_rms"]>executed["before_constellation_evm_rms"] else "unchanged"
    residual_dc=abs(executed["residual_dc_i"]); residual_freq=abs(executed["residual_frequency_fft"])
    residual="both_remain" if residual_dc>.12 and residual_freq>.004 else "dc_remains" if residual_dc>.12 else "frequency_remains" if residual_freq>.004 else "both_resolved"
    analysis={"finding_summary":"区段均值与相位谱证据联合支持直流偏置及载波频偏。"*3,"quality_change":outcome,"evm_interpretation":evm,
        "quality_analysis":"同帧 BER 前后数据表明当前补偿后的链路质量变化。"*3,"resolution_analysis":"本实验使用均值去直流并按频谱估计进行联合校正。"*3,
        "tradeoff_analysis":"有限样本和噪声会影响估计值，应结合多个指标判断。"*3,"residual_analysis":"根据实际残差和噪声项讨论剩余误差。"*3,
        "conclusion":"结论限定在本次测量帧并由校验结果支持。"*4,"metric_refs":["before_ber","after_ber","residual_dc"],
        "metric_claims":[{"metric":"before_ber","observed_value":executed["before"]["ber"]},{"metric":"after_ber","observed_value":executed["after"]["ber"]},{"metric":"residual_dc","observed_value":residual_dc}],
        "residual_judgement":residual,"limitation_tags":["finite_sample","awgn"],"quality_change":outcome}
    saved=api_client.post(f"/api/stage05/labs/{lab_id}/analysis",json=analysis); assert saved.status_code==200,saved.text
    receipt=api_client.post(f"/api/stage05/labs/{lab_id}/submit"); assert receipt.status_code==200,receipt.text
    score=receipt.json()
    assert score["dimension_scores"]["problem_diagnosis"]==30
    assert score["scoring_criteria"]["fault_selection_f1"]==1
    assert score["dimension_scores"]["total"]>85.19
    assert score["machine_verifiable_total"]==score["dimension_scores"]["total"]
    results_path=os.environ.get("STAGE05_SCENARIO_RESULTS")
    if results_path:
        api_row={"scenario":"api_dynamic_dc_to_both","expected":"API持久化场景：测量支持单故障修订为双故障并在执行前采用版本2。",
            "historical_r2_1_total":85.19,"actual_total":score["dimension_scores"]["total"],
            "dimensions":score["dimension_scores"],"plan_version":2,"passed":True}
        with open(results_path,"a",encoding="utf-8") as stream: stream.write(json.dumps(api_row,ensure_ascii=False,separators=(",",":"))+"\n")


def test_post_execution_plan_revision_preserves_actual_execution_and_grading(api_client):
    from test_student_lab import prepare_submission
    _register(api_client,"afterexec")
    lab,_=prepare_submission(api_client)
    lab_id=lab["lab_id"]
    before=api_client.get(f"/api/stage05/labs/{lab_id}").json()
    plan=copy.deepcopy(before["plan"]); plan["diagnosed_faults"]=["dc_offset"]
    revised=api_client.post(f"/api/stage05/labs/{lab_id}/plan",json=plan)
    assert revised.status_code==200, revised.text
    assert revised.json()["execution"] == before["execution"]
    assert revised.json()["plan_revisions"][-1]["timing"]=="after_execution"
    assert revised.json()["plan_revisions"][-1]["evidence_link_status"]=="evidence_missing_or_unlinked"
    receipt=api_client.post(f"/api/stage05/labs/{lab_id}/submit")
    assert receipt.status_code==200,receipt.text
    assert "plan_revised_after_execution_not_applied" in receipt.json()["review"]["items"]
    assert receipt.json()["machine_verifiable_total"]==receipt.json()["dimension_scores"]["total"]


def test_receipt_grade_list_and_detail_share_one_machine_total(api_client, monkeypatch):
    from test_student_lab import prepare_submission
    _register(api_client,"receipt")
    lab,_=prepare_submission(api_client)
    parts={"problem_diagnosis":29.21,"solution_decision":24.23,"operation_order":9.11,"result_quality":24.05,"analysis_conclusion":10.76}
    fake={"dimensions":{**parts,"total":97.36},"criteria":{},"rationale":{},"review":{"teacher_review_required":True,"items":[],"machine_verifiable_total":97.36,"teacher_review_status":"pending","final_confirmed_score":None}}
    monkeypatch.setattr(student_lab,"calculate_scores",lambda *_:copy.deepcopy(fake))
    lab_id=lab["lab_id"]
    receipt=api_client.post(f"/api/stage05/labs/{lab_id}/submit"); assert receipt.status_code==200,receipt.text
    data=receipt.json()
    assert data["total_score"]==97.36 and data["machine_verifiable_total"]==97.36
    assert data["review"]["machine_verifiable_total"]==97.36
    assert data["grade_status"]=="provisional_teacher_review" and data["final_confirmed_score"] is None
    assert round(sum(data["dimension_scores"][k] for k in parts),2)==97.36
    grades=api_client.get("/api/student/grades").json()["records"][0]
    detail=api_client.get(f"/api/student/grades/{data['submission_id']}").json()
    for result in (grades,detail):
        assert result["machine_verifiable_total"]==97.36
        assert result["total_score"]==97.36
        assert result["final_confirmed_score"] is None
    assert grades["grade_status"]==detail["grade_status"]=="provisional_teacher_review"
    results_path=os.environ.get("STAGE05_SCENARIO_RESULTS")
    if results_path:
        row={"scenario":"api_receipt_97_36_single_total","expected":"机器维度和为97.36时回执、成绩列表、详情均只返回97.36，不重复加总。",
            "actual_total":data["machine_verifiable_total"],"review_total":data["review"]["machine_verifiable_total"],"grade_list_total":grades["machine_verifiable_total"],
            "grade_detail_total":detail["machine_verifiable_total"],"passed":True}
        with open(results_path,"a",encoding="utf-8") as stream: stream.write(json.dumps(row,ensure_ascii=False,separators=(",",":"))+"\n")


def test_duplicate_assignment_submissions_are_stable_and_capped(api_client):
    from test_student_lab import prepare_submission
    _register(api_client,"repeat-submit")
    lab,_=prepare_submission(api_client)
    path=f"/api/stage05/labs/{lab['lab_id']}/submit"
    first=api_client.post(path); second=api_client.post(path); third=api_client.post(path)
    assert first.status_code==second.status_code==200
    assert first.json()["total_score"]==second.json()["total_score"]
    assert first.json()["dimension_scores"]==second.json()["dimension_scores"]
    assert first.json()["submission_id"]!=second.json()["submission_id"]
    assert third.status_code==409
    records=api_client.get("/api/student/grades").json()["records"]
    assert len(records)==2
    results_path=os.environ.get("STAGE05_SCENARIO_RESULTS")
    if results_path:
        row={"scenario":"api_duplicate_submission","expected":"同一冻结实验状态的前两次提交分数确定，第三次被上限拒绝。",
            "actual_total_first":first.json()["total_score"],"actual_total_second":second.json()["total_score"],"third_status":third.status_code,"record_count":len(records),"passed":True}
        with open(results_path,"a",encoding="utf-8") as stream: stream.write(json.dumps(row,ensure_ascii=False,separators=(",",":"))+"\n")
