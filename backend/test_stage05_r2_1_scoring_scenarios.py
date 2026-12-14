from __future__ import annotations

import copy
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import student_lab

SCENES = [
    "01_correct_diagnosis_decision", "02_wrong_estimator", "03_wrong_diagnosis_lucky_ber",
    "04_nonsense_rationale", "05_evidence_link_correct", "06_alternate_estimators",
    "07_plan_correct_execution_omitted", "08_execution_unplanned_action", "09_supported_dynamic_adjustment",
    "10_unsupported_dynamic_adjustment", "11_good_ber_cannot_repair_bad_diagnosis",
    "12_copied_analysis_false_numbers", "13_correct_numbers_wrong_ber_conclusion",
    "14_missed_residual_issue", "15_partial_validation", "16_bad_diagnosis_and_estimator",
    "17_no_evidence_argument", "18_irrelevant_evidence_claim", "19_wrong_expected_metrics",
    "20_expected_metrics_supported_by_result", "21_alternate_operation_order", "22_no_execution_record",
    "23_empty_execution_for_faulted_sample", "24_undercompensation", "25_overcompensation",
    "26_inapplicable_risk_checklist", "27_applicable_risk_checklist", "28_diagnosis_independent_of_ber",
    "29_supported_adjustment_beats_unsupported", "30_narrative_length_has_no_machine_credit",
    "31_wrong_evm_interpretation", "32_estimator_revision_counted_as_deviation",
]


def _build_case(seed: int = 913):
    private = student_lab._simulate(seed, "both", 0.35, 0.02)
    received = student_lab._complex_array(private["received"])
    measurements = {
        "i_mean": {"value": float(received.real.mean())},
        "iq_balance": {"mean_i": float(received.real.mean()), "mean_q": float(received.imag.mean())},
        "phase_spectrum": {
            "fft_epsilon_hat": student_lab._frequency_estimate(received - received.real.mean(), "fft"),
            "phase_slope_epsilon_hat": student_lab._phase_slope_estimate(received - received.real.mean()),
        },
    }
    plan = {
        "diagnosed_faults": ["dc_offset", "frequency_offset"],
        "dc_estimator": "mean", "frequency_estimator": "fft",
        "actions": ["remove_dc", "derotate"], "evidence_refs": ["i_mean", "phase_spectrum"],
        "evidence_arguments": [
            {"evidence_ref": "i_mean", "fault_hypothesis": "dc_offset", "relationship": "supports"},
            {"evidence_ref": "phase_spectrum", "fault_hypothesis": "frequency_offset", "relationship": "supports"},
        ], "risk_acknowledgements": ["finite_sample", "estimator_bias"],
        "expected_metrics": ["ber", "residual_dc"], "rationale": "x" * 160,
        "planned_dc_gain": 1.0, "planned_frequency_gain": 1.0,
    }
    body = student_lab.ExecutionRequest(actions=["remove_dc", "derotate"], dc_gain=1.0, frequency_gain=1.0)
    execution = student_lab._run_execution(private, plan, body, plan, measurements)
    residual_dc, residual_frequency = abs(execution["residual_dc_i"]), abs(execution["residual_frequency_fft"])
    residual = ("both_remain" if residual_dc > 0.12 and residual_frequency > 0.004 else
                "dc_remains" if residual_dc > 0.12 else "frequency_remains" if residual_frequency > 0.004 else "both_resolved")
    outcome = ("improved" if execution["after"]["ber"] < execution["before"]["ber"] else
               "worsened" if execution["after"]["ber"] > execution["before"]["ber"] else "unchanged")
    analysis = {
        "finding_summary": "This text is present but never treated as machine evidence.",
        "quality_change": outcome,
        "evm_interpretation": ("improved" if execution["constellation_evm_rms"] < execution["before_constellation_evm_rms"] else "worsened" if execution["constellation_evm_rms"] > execution["before_constellation_evm_rms"] else "unchanged"),
        "quality_analysis": "Narrative meaning is left for a teacher to review.",
        "resolution_analysis": "Narrative meaning is left for a teacher to review.",
        "tradeoff_analysis": "Narrative meaning is left for a teacher to review.",
        "residual_analysis": "Narrative meaning is left for a teacher to review.",
        "conclusion": "Narrative meaning is left for a teacher to review.",
        "metric_refs": ["before_ber", "after_ber", "residual_dc"],
        "metric_claims": [
            {"metric": "before_ber", "observed_value": execution["before"]["ber"]},
            {"metric": "after_ber", "observed_value": execution["after"]["ber"]},
            {"metric": "residual_dc", "observed_value": residual_dc},
        ], "residual_judgement": residual,
        "limitation_tags": ["finite_sample", "awgn", "estimation_bias"],
    }
    state = {
        "measurements": measurements,
        "observation": {"marks": [{"region_id": i, "fault_type": fault} for i in range(8) for fault in ("dc_offset", "frequency_offset")]},
        "initial_plan": copy.deepcopy(plan), "plan": copy.deepcopy(plan), "plan_version": 1, "execution": execution,
        "validation": {"results": [{"passed": True} for _ in range(4)]}, "analysis": analysis,
    }
    return private, state, body


def _score(private, state):
    # Function-level cases model the supplied plan as active at execution;
    # persisted API chronology is tested separately in R2.1.1 integration cases.
    if state.get("execution") and state.get("plan"):
        state["execution"]["plan_snapshot"] = copy.deepcopy(state["plan"])
    return student_lab.calculate_scores(private, state)


@pytest.mark.parametrize("scene", SCENES, ids=SCENES)
def test_thirty_adversarial_and_fairness_scenarios(scene):
    private, base, body = _build_case()
    baseline = _score(private, base)
    state = copy.deepcopy(base)

    if scene == "01_correct_diagnosis_decision":
        assert student_lab.SCORE_WEIGHTS == {
            "problem_diagnosis": 30.0, "solution_decision": 25.0, "operation_order": 10.0,
            "result_quality": 25.0, "analysis_conclusion": 10.0,
        }
        assert baseline["dimensions"]["problem_diagnosis"] == 30
        assert baseline["review"]["teacher_review_required"] is True
        assert baseline["review"]["text_semantics_scored_automatically"] is False
    elif scene == "02_wrong_estimator":
        state["plan"]["dc_estimator"] = "median"
        execution = student_lab._run_execution(private, state["plan"], body, state["initial_plan"], state["measurements"])
        state["execution"] = execution
        result = _score(private, state)
        assert result["criteria"]["estimator_quality_from_actual_parameter_error"] == pytest.approx(
            student_lab._estimator_accuracy(private, execution, {"dc_offset", "frequency_offset"})[0], abs=0.0001)
    elif scene in {"03_wrong_diagnosis_lucky_ber", "11_good_ber_cannot_repair_bad_diagnosis", "28_diagnosis_independent_of_ber"}:
        state["plan"]["diagnosed_faults"] = ["dc_offset"]
        result = _score(private, state)
        assert result["dimensions"]["problem_diagnosis"] < baseline["dimensions"]["problem_diagnosis"]
        assert result["dimensions"]["result_quality"] == baseline["dimensions"]["result_quality"]
    elif scene == "31_wrong_evm_interpretation":
        state["analysis"]["evm_interpretation"] = "worsened" if state["analysis"]["evm_interpretation"] == "improved" else "improved"
        result = _score(private, state)
        assert result["criteria"]["analysis_evm_interpretation_accuracy"] == 0
        assert result["dimensions"]["analysis_conclusion"] < baseline["dimensions"]["analysis_conclusion"]
    elif scene == "32_estimator_revision_counted_as_deviation":
        state["plan"] = copy.deepcopy(state["initial_plan"])
        state["plan"]["dc_estimator"] = "median"
        state["plan"]["frequency_estimator"] = "phase_slope"
        unsubstantiated = student_lab._run_execution(private, state["plan"], body, state["initial_plan"], state["measurements"])
        assert unsubstantiated["plan_match"] == "exact"
        justified = student_lab.ExecutionRequest(actions=list(body.actions), dc_gain=body.dc_gain, frequency_gain=body.frequency_gain,
            adjustment_evidence_refs=["phase_spectrum"], adjustment_reason="The measured phase spectrum supports this revised estimator selection for the current frame.")
        state["execution"] = student_lab._run_execution(private, state["plan"], justified, state["initial_plan"], state["measurements"])
        assert state["execution"]["plan_match"] == "exact"
        assert state["execution"]["dc_estimator"] == "median"
        assert _score(private, state)["review"]["teacher_review_required"] is True
    elif scene in {"04_nonsense_rationale", "30_narrative_length_has_no_machine_credit"}:
        state["plan"]["rationale"] = "x" * 2000
        state["analysis"] = {**state["analysis"], **{key: "x" * 2400 for key in (
            "finding_summary", "quality_analysis", "resolution_analysis", "tradeoff_analysis", "residual_analysis", "conclusion")}}
        assert _score(private, state)["dimensions"] == baseline["dimensions"]
    elif scene == "05_evidence_link_correct":
        assert baseline["criteria"]["valid_evidence_arguments"] == 2
        assert baseline["criteria"]["risk_applicability_f1"] == 1
    elif scene == "06_alternate_estimators":
        state["plan"]["dc_estimator"] = "trimmed_mean"
        state["plan"]["frequency_estimator"] = "phase_slope"
        execution = student_lab._run_execution(private, state["plan"], body, state["initial_plan"], state["measurements"])
        state["execution"] = execution
        result = _score(private, state)
        expected_quality = student_lab._estimator_accuracy(private, execution, {"dc_offset", "frequency_offset"})[0]
        assert result["criteria"]["estimator_quality_from_actual_parameter_error"] == pytest.approx(expected_quality, abs=0.0001)
        assert result["criteria"]["estimator_quality_from_actual_parameter_error"] >= 0
    elif scene in {"07_plan_correct_execution_omitted", "08_execution_unplanned_action", "10_unsupported_dynamic_adjustment"}:
        altered = student_lab.ExecutionRequest(actions=["remove_dc"], dc_gain=0.5, frequency_gain=1.0)
        state["execution"] = student_lab._run_execution(private, state["plan"], altered, state["initial_plan"], state["measurements"])
        result = _score(private, state)
        assert result["criteria"]["execution_plan_consistency"] < 1
        assert result["review"]["teacher_review_required"] is True
        assert result["dimensions"]["operation_order"] < baseline["dimensions"]["operation_order"]
    elif scene in {"09_supported_dynamic_adjustment", "29_supported_adjustment_beats_unsupported"}:
        altered = student_lab.ExecutionRequest(actions=["remove_dc"], dc_gain=0.5, frequency_gain=1.0,
            adjustment_evidence_refs=["i_mean"], adjustment_reason="实测均值显示本帧偏置较小，先减小增益以观察过补偿风险。")
        state["execution"] = student_lab._run_execution(private, state["plan"], altered, state["initial_plan"], state["measurements"])
        supported = _score(private, state)
        unsupported_state = copy.deepcopy(state)
        unsupported_state["execution"]["plan_match"] = "unsupported_deviation"
        unsupported = _score(private, unsupported_state)
        assert supported["criteria"]["execution_plan_consistency"] > unsupported["criteria"]["execution_plan_consistency"]
        assert supported["review"]["teacher_review_required"] is True
        assert "supported_execution_deviation" in supported["review"]["items"]
    elif scene in {"12_copied_analysis_false_numbers", "13_correct_numbers_wrong_ber_conclusion"}:
        for claim in state["analysis"]["metric_claims"]:
            claim["observed_value"] = 999.0
        if scene.startswith("13"):
            state["analysis"]["quality_change"] = "worsened" if state["analysis"]["quality_change"] == "improved" else "improved"
        result = _score(private, state)
        assert result["dimensions"]["analysis_conclusion"] < baseline["dimensions"]["analysis_conclusion"]
    elif scene == "14_missed_residual_issue":
        state["analysis"]["residual_judgement"] = "dc_remains" if state["analysis"]["residual_judgement"] != "dc_remains" else "both_resolved"
        assert _score(private, state)["criteria"]["analysis_residual_judgement_accuracy"] == 0
    elif scene == "15_partial_validation":
        state["validation"]["results"] = state["validation"]["results"][:1]
        assert _score(private, state)["dimensions"]["result_quality"] <= baseline["dimensions"]["result_quality"]
    elif scene == "16_bad_diagnosis_and_estimator":
        state["plan"]["diagnosed_faults"] = []
        state["plan"]["dc_estimator"] = "median"
        result = _score(private, state)
        assert result["dimensions"]["problem_diagnosis"] < 20
        assert result["criteria"]["estimator_quality_from_actual_parameter_error"] == pytest.approx(
            student_lab._estimator_accuracy(private, state["execution"], {"dc_offset", "frequency_offset"})[0])
    elif scene == "17_no_evidence_argument":
        state["plan"]["evidence_arguments"] = []
        assert _score(private, state)["criteria"]["valid_evidence_arguments"] == 0
    elif scene == "18_irrelevant_evidence_claim":
        state["plan"]["evidence_arguments"] = [{"evidence_ref": "i_mean", "fault_hypothesis": "frequency_offset", "relationship": "supports"}]
        assert _score(private, state)["criteria"]["valid_evidence_arguments"] == 0
    elif scene == "19_wrong_expected_metrics":
        state["plan"]["expected_metrics"] = ["evm"]
        assert _score(private, state)["criteria"]["expected_metric_quality_from_observed_improvement"] <= baseline["criteria"]["expected_metric_quality_from_observed_improvement"]
    elif scene == "20_expected_metrics_supported_by_result":
        quality = baseline["criteria"]["expected_metric_quality_from_observed_improvement"]
        assert 0 <= quality <= 1
    elif scene == "21_alternate_operation_order":
        reverse = student_lab.ExecutionRequest(actions=["derotate", "remove_dc"], dc_gain=1.0, frequency_gain=1.0)
        state["execution"] = student_lab._run_execution(private, state["plan"], reverse, state["initial_plan"], state["measurements"])
        result = _score(private, state)
        assert result["dimensions"]["operation_order"] < baseline["dimensions"]["operation_order"]
        assert result["dimensions"]["operation_order"] <= 8.75
    elif scene in {"22_no_execution_record", "23_empty_execution_for_faulted_sample"}:
        state["execution"] = {} if scene.startswith("22") else student_lab._run_execution(
            private, state["plan"], student_lab.ExecutionRequest(actions=[], dc_gain=1, frequency_gain=1), state["initial_plan"], state["measurements"])
        assert _score(private, state)["dimensions"]["operation_order"] < 10
    elif scene == "24_undercompensation":
        req = student_lab.ExecutionRequest(actions=["remove_dc", "derotate"], dc_gain=0.5, frequency_gain=0.5)
        state["execution"] = student_lab._run_execution(private, state["plan"], req, state["initial_plan"], state["measurements"])
        assert state["execution"]["dc_gain"] == 0.5
    elif scene == "25_overcompensation":
        req = student_lab.ExecutionRequest(actions=["remove_dc", "derotate"], dc_gain=1.5, frequency_gain=1.5)
        state["execution"] = student_lab._run_execution(private, state["plan"], req, state["initial_plan"], state["measurements"])
        assert state["execution"]["dc_gain"] == 1.5
    elif scene == "26_inapplicable_risk_checklist":
        state["plan"]["risk_acknowledgements"] = ["frequency_aliasing", "uncompensated_fault"]
        assert _score(private, state)["criteria"]["risk_applicability_f1"] < 1
    elif scene == "27_applicable_risk_checklist":
        assert _score(private, state)["criteria"]["risk_applicability_f1"] == 1
    else:
        raise AssertionError(f"unhandled fairness scene: {scene}")

