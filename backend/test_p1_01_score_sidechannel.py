from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import student_lab
from test_stage05_r2_1_scoring_scenarios import _build_case


ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "artifacts" / "04_4097种隐藏基线不变性测试结果.jsonl"


def _public_score_projection(score: dict, mode: str) -> dict:
    projected = student_lab._student_score_projection(score, mode)
    return {
        "dimensions": projected["dimensions"],
        "criteria": projected["criteria"],
        "rationale": projected["rationale"],
        "review": projected["review"],
    }


def _scenario_case(scenario: str):
    faults = {"dc_offset", "frequency_offset"} if scenario == "both" else ({scenario} if scenario != "none" else set())
    private = student_lab._simulate(913, scenario,
        0.35 if "dc_offset" in faults else 0.0,
        0.02 if "frequency_offset" in faults else 0.0)
    received = student_lab._complex_array(private["received"])
    measurements = {
        "i_mean": {"value": float(received.real.mean())},
        "iq_balance": {"mean_i": float(received.real.mean()), "mean_q": float(received.imag.mean())},
        "phase_spectrum": {
            "fft_epsilon_hat": student_lab._frequency_estimate(received - received.real.mean(), "fft"),
            "phase_slope_epsilon_hat": student_lab._phase_slope_estimate(received - received.real.mean()),
        },
    }
    actions = (["remove_dc"] if "dc_offset" in faults else []) + (["derotate"] if "frequency_offset" in faults else [])
    plan = {
        "diagnosed_faults": sorted(faults),
        "dc_estimator": "mean", "frequency_estimator": "fft", "actions": actions,
        "evidence_refs": ["i_mean", "phase_spectrum", "initial_ber"],
        "evidence_arguments": ([{"evidence_ref": "i_mean", "fault_hypothesis": "dc_offset", "relationship": "supports"}]
            if "dc_offset" in faults else []) + ([{"evidence_ref": "phase_spectrum", "fault_hypothesis": "frequency_offset", "relationship": "supports"}]
            if "frequency_offset" in faults else []),
        "risk_acknowledgements": ["finite_sample"] + (["estimator_bias"] if actions else []),
        "expected_metrics": ["ber", "residual_dc", "residual_frequency", "evm"],
        "rationale": "根据实际区段均值、平方信号相位变化与结果测量形成决策。",
        "planned_dc_gain": 1.0, "planned_frequency_gain": 1.0,
    }
    request = student_lab.ExecutionRequest(actions=actions, dc_gain=1.0, frequency_gain=1.0)
    execution = student_lab._run_execution(private, plan, request, plan, measurements)
    execution["plan_match"] = "exact"
    residual_dc, residual_frequency = abs(execution["residual_dc_i"]), abs(execution["residual_frequency_fft"])
    expected_outcome = "improved" if execution["after"]["ber"] < execution["before"]["ber"] else "worsened" if execution["after"]["ber"] > execution["before"]["ber"] else "unchanged"
    evm_outcome = "improved" if execution["constellation_evm_rms"] < execution["before_constellation_evm_rms"] else "worsened" if execution["constellation_evm_rms"] > execution["before_constellation_evm_rms"] else "unchanged"
    residual_judgement = ("both_remain" if residual_dc > 0.12 and residual_frequency > 0.004 else
        "dc_remains" if residual_dc > 0.12 else "frequency_remains" if residual_frequency > 0.004 else
        "not_applicable" if not faults else "both_resolved")
    state = {
        "measurements": measurements,
        "observation": {"marks": [{"region_id": region, "fault_type": fault}
            for region in range(student_lab.REGION_COUNT) for fault in sorted(faults)]},
        "initial_plan": copy.deepcopy(plan), "plan": copy.deepcopy(plan), "plan_version": 1,
        "execution": execution, "validation": {"results": [{"passed": True} for _ in range(4)]},
        "analysis": {"quality_change": expected_outcome, "evm_interpretation": evm_outcome,
            "metric_claims": [{"metric": "before_ber", "observed_value": execution["before"]["ber"]},
                {"metric": "after_ber", "observed_value": execution["after"]["ber"]},
                {"metric": "residual_dc", "observed_value": residual_dc}],
            "residual_judgement": residual_judgement,
            "limitation_tags": ["finite_sample", "awgn"] + (["estimation_bias"] if actions else [])},
    }
    return private, state


def test_assignment_score_is_invariant_for_all_4097_clean_error_counts():
    import hashlib

    RESULTS.parent.mkdir(parents=True, exist_ok=True)
    with RESULTS.open("w", encoding="utf-8", newline="\n") as stream:
        for scenario in ("none", "dc_offset", "frequency_offset", "both"):
            private, state = _scenario_case(scenario)
            private = copy.deepcopy(private)
            state = copy.deepcopy(state)
            n_bits = int(private["clean_reference_metrics"]["n_bits"])
            assert n_bits == 4096

            expected = None
            expected_digest = None
            for clean_error_count in range(n_bits + 1):
                private["clean_reference_metrics"]["n_errors"] = clean_error_count
                private["clean_reference_metrics"]["ber"] = clean_error_count / n_bits
                score = student_lab.calculate_scores(private, state, mode="assignment")
                visible = _public_score_projection(score, "assignment")
                canonical = json.dumps({"full_score": score, "visible_projection": visible}, ensure_ascii=False,
                    sort_keys=True, separators=(",", ":"))
                digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
                if expected is None:
                    expected, expected_digest = canonical, digest
                assert canonical == expected, f"{scenario}: score/feedback changed at hidden clean error count {clean_error_count}"
                row = {
                    "scenario": scenario,
                    "clean_error_count": clean_error_count,
                    "clean_error_rate_private_test_input": clean_error_count / n_bits,
                    "full_score_sha256": digest,
                    "invariant": True,
                }
                if clean_error_count == 0:
                    row["reference_full_score"] = score
                    row["reference_student_visible_projection"] = visible
                stream.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
            assert expected_digest is not None


def test_assignment_ber_component_uses_only_observed_before_after_improvement():
    private, state, _ = _build_case(913)
    before = float(state["execution"]["before"]["ber"])
    after = float(state["execution"]["after"]["ber"])
    expected = 1.0 if before <= 0 and after <= 0 else 0.0 if before <= 0 else max(0.0, min(1.0, (before - after) / before))
    scores = student_lab.calculate_scores(private, state, mode="assignment")
    assert scores["criteria"]["ber_recovery_fraction"] == pytest.approx(expected, abs=0.00005)
    assert "不使用隐藏 clean-reference BER" in scores["rationale"]["result_quality"]


def test_practice_retains_clean_reference_scoring_and_review():
    private, state, _ = _build_case(913)
    clean = float(private["clean_reference_metrics"]["ber"])
    before = float(state["execution"]["before"]["ber"])
    after = float(state["execution"]["after"]["ber"])
    expected = max(0.0, min(1.0, (before - after) / max(before - clean, 1.0 / private["n_symbols"])))
    scores = student_lab.calculate_scores(private, state, mode="practice")
    assert scores["criteria"]["ber_recovery_fraction"] == pytest.approx(expected, abs=0.00005)
    assert "clean-reference BER" not in scores["rationale"]["result_quality"]


def test_public_metrics_and_execution_match_pre_fix_baseline():
    import hashlib

    private, state, _ = _build_case(913)
    execution = student_lab._public_execution(state["execution"])
    execution.pop("executed_at", None)
    payload = {
        "received": private["received"],
        "before": private["before"],
        "execution": execution,
    }
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    assert hashlib.sha256(encoded).hexdigest() == "f6c02bcdcc37bb45d85f5731b90ee0c690e14c5c9962905a89e4f4b82397f295"
    assert state["execution"]["before"] == {"n_errors": 2024, "n_bits": 4096, "ber": 0.494140625}
    assert state["execution"]["after"] == {"n_errors": 1, "n_bits": 4096, "ber": 0.000244140625}
    assert state["execution"]["before_constellation_evm_rms"] == pytest.approx(1.502863493591171)
    assert state["execution"]["constellation_evm_rms"] == pytest.approx(0.39855979199302943)
    assert state["execution"]["residual_dc_i"] == pytest.approx(0.012068412844095664)
    assert state["execution"]["residual_frequency_fft"] == 0.0
    assert len(state["execution"]["samples"]["i"]) == 256
