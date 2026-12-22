"""Closed, JSON-only input contract for the Assignment scoring boundary."""

from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


_FORBIDDEN_KEYS = {
    "cleanreference", "cleanreferencemetrics", "bertheoretical", "theoreticalber",
    "pairedclean", "pairedcleaniq", "answerkey", "privatecorrected",
    "practice", "scenario", "hidden", "private", "oracle", "truth",
}
_PUBLIC_FIELDS = {"measurements", "observation", "plan", "execution", "validation", "analysis"}


def is_forbidden_assignment_key(key: str) -> bool:
    normalized = re.sub(r"[^a-z0-9]", "", key.casefold())
    return any(alias in normalized for alias in _FORBIDDEN_KEYS)


def _validate_public_json(value: Any, path: str = "evidence") -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, list):
        return [_validate_public_json(item, f"{path}[]") for item in value]
    if isinstance(value, dict):
        result = {}
        for key, item in value.items():
            if not isinstance(key, str):
                raise ValueError(f"{path} keys must be strings")
            if is_forbidden_assignment_key(key):
                raise ValueError(f"forbidden Assignment evidence field at {path}.{key}")
            result[key] = _validate_public_json(item, f"{path}.{key}")
        return result
    raise ValueError(f"{path} must contain JSON values only")


class _ClosedModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    @model_validator(mode="before")
    @classmethod
    def reject_private_aliases(cls, value: Any) -> Any:
        return _validate_public_json(value)


class _IQLimits(_ClosedModel):
    value: float | None = None
    standard_error: float | None = None
    mean_i: float | None = None
    mean_q: float | None = None
    rms_i: float | None = None
    rms_q: float | None = None
    fft_epsilon_hat: float | None = None
    phase_slope_epsilon_hat: float | None = None
    unit: str | None = None
    unambiguous_interval: tuple[float, float] | None = None


class _Measurements(_ClosedModel):
    i_mean: _IQLimits | None = None
    iq_balance: _IQLimits | None = None
    phase_spectrum: _IQLimits | None = None


class _Mark(_ClosedModel):
    region_id: int
    fault_type: Literal["dc_offset", "frequency_offset"]


class _Observation(_ClosedModel):
    marks: list[_Mark] = Field(default_factory=list)
    note: str = ""


class _Plan(_ClosedModel):
    diagnosed_faults: list[Literal["dc_offset", "frequency_offset"]] = Field(default_factory=list)
    dc_estimator: Literal["mean", "median", "trimmed_mean"] | None = None
    frequency_estimator: Literal["fft", "phase_slope"] | None = None
    actions: list[Literal["remove_dc", "derotate"]] = Field(default_factory=list)
    evidence_refs: list[str] = Field(default_factory=list)
    risk_acknowledgements: list[str] = Field(default_factory=list)
    rationale: str = ""


class _Metric(_ClosedModel):
    n_errors: int
    n_bits: int
    ber: float


class _StepParameters(_ClosedModel):
    dc_hat: float | None = None
    gain: float | None = None
    applied_offset: float | None = None
    epsilon_hat: float | None = None
    applied_epsilon: float | None = None


class _Step(_ClosedModel):
    operation: Literal["remove_dc", "derotate"]
    label: str
    parameters: _StepParameters
    metrics: _Metric


class _Execution(_ClosedModel):
    actions: list[Literal["remove_dc", "derotate"]] = Field(default_factory=list)
    dc_estimator: Literal["mean", "median", "trimmed_mean"] | None = None
    frequency_estimator: Literal["fft", "phase_slope"] | None = None
    dc_hat: float | None = None
    epsilon_hat: float | None = None
    dc_gain: float | None = None
    frequency_gain: float | None = None
    before: _Metric | None = None
    after: _Metric | None = None
    residual_dc_i: float | None = None
    residual_frequency_fft: float | None = None
    residual_frequency_slope: float | None = None
    constellation_evm_rms: float | None = None
    replay_digest: str | None = None
    replay_matches: bool | None = None
    steps: list[_Step] = Field(default_factory=list)
    samples: dict[str, list[float]] = Field(default_factory=dict)


class _ValidationResult(_ClosedModel):
    check: Literal["paired_ber", "residual_dc", "residual_frequency", "constellation_evm", "replay_consistency"]
    passed: bool
    before_ber: float | None = None
    after_ber: float | None = None
    errors: int | None = None
    compared_bits: int | None = None
    residual_dc_i: float | None = None
    tolerance: float | None = None
    unit: str | None = None
    residual_frequency: float | None = None
    evm_rms: float | None = None
    deterministic_replay: bool | None = None
    replay_digest: str | None = None
    metrics_match: bool | None = None


class _Validation(_ClosedModel):
    checks: list[str] = Field(default_factory=list)
    results: list[_ValidationResult] = Field(default_factory=list)
    passed_count: int | None = None
    total_count: int | None = None


class _Analysis(_ClosedModel):
    finding_summary: str = ""
    quality_change: Literal["improved", "unchanged", "worsened"] | None = None
    quality_analysis: str = ""
    resolution_analysis: str = ""
    tradeoff_analysis: str = ""
    residual_analysis: str = ""
    conclusion: str = ""
    metric_refs: list[str] = Field(default_factory=list)
    limitation_tags: list[str] = Field(default_factory=list)


class AssignmentPublicEvidence(_ClosedModel):
    """Only student-visible measurements and student-produced work may cross this boundary."""

    measurements: _Measurements = Field(default_factory=_Measurements)
    observation: _Observation | None = None
    plan: _Plan | None = None
    execution: _Execution | None = None
    validation: _Validation | None = None
    analysis: _Analysis | None = None

    @classmethod
    def from_student_state(cls, state: dict[str, Any]) -> "AssignmentPublicEvidence":
        if not isinstance(state, dict):
            raise ValueError("Assignment state must be an object")
        unexpected = set(state) - _PUBLIC_FIELDS
        if unexpected:
            raise ValueError(f"non-public Assignment state sections: {sorted(unexpected)}")
        return cls.model_validate({field: state.get(field) for field in _PUBLIC_FIELDS})
