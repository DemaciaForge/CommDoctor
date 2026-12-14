"""Persistent student workbench for the Stage05 multi-fault communications lab."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
import copy
import hashlib
import hmac
import json
import math
import os
from pathlib import Path
import re
import secrets
import sqlite3
import time
from typing import Literal
import uuid

import numpy as np
from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.routing import APIRoute
from pydantic import BaseModel, ConfigDict, Field, field_validator

from frequency_offset import compensate_bpsk_frequency_offset, estimate_bpsk_frequency_offset
from multi_fault import DC_MAGNITUDE, FAULT_SCENARIOS, FREQUENCY_MAGNITUDE, calculate_bpsk_ber, simulate_multi_fault

_ASSIGNMENT_PRIVATE_FIELDS = {
    "clean_reference", "clean_reference_metrics", "paired_clean", "paired_clean_metrics",
    "paired_clean_iq", "answer_key", "seed", "scenario", "dc_offset", "epsilon",
    "bits", "symbols", "received_iq", "private_corrected", "clean_ber", "ber_theoretical", "theoretical_ber",
}


def _strip_assignment_private(value: object) -> object:
    if isinstance(value, dict):
        return {key: _strip_assignment_private(item) for key, item in value.items()
                if key not in _ASSIGNMENT_PRIVATE_FIELDS}
    if isinstance(value, list):
        return [_strip_assignment_private(item) for item in value]
    return value


class StudentResponseRoute(APIRoute):
    """Defense-in-depth filter for every assignment-mode student JSON response."""

    def get_route_handler(self):
        original = super().get_route_handler()

        async def handler(request: Request) -> Response:
            response = await original(request)
            if not isinstance(response, Response) or not response.headers.get("content-type", "").startswith("application/json"):
                return response
            try:
                payload = json.loads(response.body)
            except (AttributeError, ValueError, TypeError):
                return response

            def sanitize(node: object) -> object:
                if isinstance(node, dict):
                    if node.get("mode") == "assignment":
                        return _strip_assignment_private(node)
                    return {key: sanitize(item) for key, item in node.items()}
                if isinstance(node, list):
                    return [sanitize(item) for item in node]
                return node

            cleaned = sanitize(payload)
            if cleaned == payload:
                return response
            from starlette.responses import JSONResponse
            headers = {key: value for key, value in response.headers.items() if key.lower() not in {"content-length", "content-type"}}
            return JSONResponse(content=cleaned, status_code=response.status_code, headers=headers)

        return handler


router = APIRouter(tags=["student-lab"], route_class=StudentResponseRoute)
SESSION_COOKIE = "commdoctor_student_session"
SESSION_DAYS = 14
ASSIGNMENT_SUBMISSIONS = 2
N_SYMBOLS = 4096
EB_N0_DB = 8.0
REGION_COUNT = 8
REGION_SIZE = N_SYMBOLS // REGION_COUNT
PASSWORD_ITERATIONS = 240_000
SCORE_WEIGHTS = {
    "problem_diagnosis": 30.0,
    "solution_decision": 25.0,
    "operation_order": 10.0,
    "result_quality": 25.0,
    "analysis_conclusion": 10.0,
}


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RegisterRequest(StrictModel):
    student_id: str = Field(min_length=3, max_length=32)
    display_name: str = Field(min_length=1, max_length=48)
    password: str = Field(min_length=10, max_length=128)

    @field_validator("student_id")
    @classmethod
    def validate_student_id(cls, value: str) -> str:
        normalized = value.strip().casefold()
        if not re.fullmatch(r"[a-z0-9][a-z0-9_.-]{2,31}", normalized):
            raise ValueError("学生账号须为 3–32 位字母、数字、点、下划线或连字符")
        return normalized

    @field_validator("display_name")
    @classmethod
    def validate_display_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("请填写显示名称")
        return value


class LoginRequest(StrictModel):
    student_id: str = Field(min_length=3, max_length=32)
    password: str = Field(min_length=1, max_length=128)

    @field_validator("student_id")
    @classmethod
    def normalize_student_id(cls, value: str) -> str:
        return value.strip().casefold()


class ChangePasswordRequest(StrictModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=10, max_length=128)


class LabStartRequest(StrictModel):
    mode: Literal["practice", "assignment"]


class MeasurementRequest(StrictModel):
    tools: list[Literal["i_mean", "iq_balance", "phase_spectrum"]] = Field(min_length=1, max_length=3)


class RegionMark(StrictModel):
    region_id: int = Field(ge=0, lt=REGION_COUNT)
    fault_type: Literal["dc_offset", "frequency_offset"]


class ObservationRequest(StrictModel):
    marks: list[RegionMark] = Field(max_length=REGION_COUNT * 2)
    note: str = Field(min_length=10, max_length=1200)


class PlanRequest(StrictModel):
    diagnosed_faults: list[Literal["dc_offset", "frequency_offset"]] = Field(max_length=2)
    dc_estimator: Literal["mean", "median", "trimmed_mean"]
    frequency_estimator: Literal["fft", "phase_slope"]
    actions: list[Literal["remove_dc", "derotate"]] = Field(max_length=2)
    evidence_refs: list[Literal["i_mean", "iq_balance", "phase_spectrum", "initial_ber", "region_table"]] = Field(max_length=5)
    evidence_arguments: list["EvidenceArgument"] = Field(default_factory=list, max_length=10)
    risk_acknowledgements: list[Literal["finite_sample", "estimator_bias", "uncompensated_fault", "frequency_aliasing"]] = Field(max_length=4)
    expected_metrics: list[Literal["ber", "residual_dc", "residual_frequency", "evm"]] = Field(default_factory=list, max_length=4)
    rationale: str = Field(min_length=20, max_length=2000)
    planned_dc_gain: float = Field(default=1.0, ge=0.0, le=1.5)
    planned_frequency_gain: float = Field(default=1.0, ge=0.0, le=1.5)


class EvidenceArgument(StrictModel):
    evidence_ref: Literal["i_mean", "iq_balance", "phase_spectrum", "initial_ber", "region_table"]
    fault_hypothesis: Literal["dc_offset", "frequency_offset", "none"]
    relationship: Literal["supports", "contradicts"]


class ExecutionRequest(StrictModel):
    actions: list[Literal["remove_dc", "derotate"]] = Field(max_length=2)
    dc_gain: float = Field(ge=0.0, le=1.5)
    frequency_gain: float = Field(ge=0.0, le=1.5)
    adjustment_evidence_refs: list[Literal["i_mean", "iq_balance", "phase_spectrum", "initial_ber", "region_table"]] = Field(default_factory=list, max_length=5)
    adjustment_reason: str = Field(default="", max_length=1200)

    @field_validator("dc_gain", "frequency_gain", mode="before")
    @classmethod
    def finite_gains(cls, value: object) -> object:
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ValueError("增益必须是有限数值")
        return value


class ValidationRequest(StrictModel):
    checks: list[Literal["paired_ber", "residual_dc", "residual_frequency", "constellation_evm", "replay_consistency"]] = Field(min_length=2, max_length=5)


class AnalysisRequest(StrictModel):
    finding_summary: str = Field(min_length=20, max_length=2400)
    quality_change: Literal["improved", "unchanged", "worsened"]
    quality_analysis: str = Field(min_length=20, max_length=2400)
    resolution_analysis: str = Field(min_length=20, max_length=2400)
    tradeoff_analysis: str = Field(min_length=20, max_length=2400)
    residual_analysis: str = Field(min_length=20, max_length=2400)
    conclusion: str = Field(min_length=20, max_length=2400)
    metric_refs: list[Literal["before_ber", "after_ber", "residual_dc", "residual_frequency", "constellation_evm"]] = Field(max_length=5)
    limitation_tags: list[Literal["finite_sample", "awgn", "estimation_bias", "aliasing"]] = Field(max_length=4)
    metric_claims: list["MetricClaim"] = Field(default_factory=list, max_length=5)
    residual_judgement: Literal["both_resolved", "dc_remains", "frequency_remains", "both_remain", "not_applicable"] = "not_applicable"
    evm_interpretation: Literal["improved", "unchanged", "worsened", "unreported"] = "unreported"


class MetricClaim(StrictModel):
    metric: Literal["before_ber", "after_ber", "residual_dc", "residual_frequency", "evm"]
    observed_value: float

    @field_validator("observed_value", mode="before")
    @classmethod
    def finite_claim(cls, value: object) -> object:
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ValueError("指标引用必须是有限数值")
        return value


@contextmanager
def _database(write: bool = False):
    configured = os.environ.get("COMMDOC_DATA_DIR")
    if configured:
        data_dir = Path(configured).expanduser()
    else:
        base = Path(os.environ.get("LOCALAPPDATA", str(Path.home())))
        data_dir = base / "CommDoctor" / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(data_dir / "student-lab.sqlite3", timeout=15, isolation_level=None)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.executescript("""
        CREATE TABLE IF NOT EXISTS app_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS students (
            student_id TEXT PRIMARY KEY, display_name TEXT NOT NULL, password_salt TEXT NOT NULL,
            password_hash TEXT NOT NULL, created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS sessions (
            token_hash TEXT PRIMARY KEY, student_id TEXT NOT NULL REFERENCES students(student_id) ON DELETE CASCADE,
            expires_at INTEGER NOT NULL
        );
        CREATE INDEX IF NOT EXISTS sessions_student_idx ON sessions(student_id);
        CREATE TABLE IF NOT EXISTS lab_runs (
            lab_id TEXT PRIMARY KEY, student_id TEXT NOT NULL REFERENCES students(student_id) ON DELETE CASCADE,
            lab_code TEXT NOT NULL, mode TEXT NOT NULL CHECK(mode IN ('practice', 'assignment')),
            seed TEXT NOT NULL, scenario TEXT NOT NULL, private_json TEXT NOT NULL, state_json TEXT NOT NULL,
            created_at TEXT NOT NULL, updated_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS lab_runs_owner_idx ON lab_runs(student_id, lab_code, mode, created_at);
        CREATE UNIQUE INDEX IF NOT EXISTS one_stage05_assignment_per_student
            ON lab_runs(student_id, lab_code) WHERE mode = 'assignment';
        CREATE TABLE IF NOT EXISTS lab_events (
            event_id INTEGER PRIMARY KEY AUTOINCREMENT, lab_id TEXT NOT NULL REFERENCES lab_runs(lab_id) ON DELETE CASCADE,
            actor_id TEXT NOT NULL REFERENCES students(student_id) ON DELETE CASCADE,
            action TEXT NOT NULL, payload_json TEXT NOT NULL, created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS lab_events_lab_idx ON lab_events(lab_id, event_id);
        CREATE TABLE IF NOT EXISTS submissions (
            submission_id TEXT PRIMARY KEY, student_id TEXT NOT NULL REFERENCES students(student_id) ON DELETE CASCADE,
            lab_id TEXT NOT NULL REFERENCES lab_runs(lab_id) ON DELETE CASCADE, lab_code TEXT NOT NULL,
            mode TEXT NOT NULL CHECK(mode IN ('practice', 'assignment')), attempt_number INTEGER NOT NULL,
            total_score REAL NOT NULL, dimension_scores_json TEXT NOT NULL, outcome TEXT NOT NULL,
            snapshot_json TEXT NOT NULL, submitted_at TEXT NOT NULL,
            UNIQUE(student_id, lab_id, attempt_number)
        );
        CREATE INDEX IF NOT EXISTS submissions_owner_idx ON submissions(student_id, submitted_at DESC);
    """)
    connection.execute("INSERT OR IGNORE INTO app_meta(key, value) VALUES('assignment_seed_secret', ?)", (secrets.token_hex(32),))
    if write:
        connection.execute("BEGIN IMMEDIATE")
    try:
        yield connection
        if write:
            connection.commit()
    except Exception:
        if write:
            connection.rollback()
        raise
    finally:
        connection.close()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def _password_hash(password: str, salt: bytes) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PASSWORD_ITERATIONS).hex()


def _new_session(connection: sqlite3.Connection, student_id: str, request: Request, response: Response) -> None:
    token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(token.encode("ascii")).hexdigest()
    connection.execute("INSERT INTO sessions(token_hash, student_id, expires_at) VALUES(?, ?, ?)",
        (token_hash, student_id, int(time.time()) + SESSION_DAYS * 24 * 60 * 60))
    response.set_cookie(SESSION_COOKIE, token, max_age=SESSION_DAYS * 24 * 60 * 60,
        httponly=True, secure=request.url.scheme == "https", samesite="lax", path="/")


def _student_for_request(request: Request) -> sqlite3.Row | None:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        return None
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    with _database() as connection:
        return connection.execute("""SELECT s.student_id, s.display_name, s.created_at
            FROM sessions AS x JOIN students AS s USING(student_id)
            WHERE x.token_hash = ? AND x.expires_at > ?""", (token_hash, int(time.time()))).fetchone()


def _require_student(request: Request) -> sqlite3.Row:
    student = _student_for_request(request)
    if student is None:
        raise HTTPException(status_code=401, detail="请先登录学生账号")
    return student


def _student_view(student: sqlite3.Row) -> dict:
    return {"student_id": student["student_id"], "display_name": student["display_name"], "created_at": student["created_at"]}


def _log_event(connection: sqlite3.Connection, lab_id: str, student_id: str, action: str, payload: object) -> None:
    connection.execute("INSERT INTO lab_events(lab_id, actor_id, action, payload_json, created_at) VALUES(?, ?, ?, ?, ?)",
        (lab_id, student_id, action, _json(payload), _now()))


def _read_lab(connection: sqlite3.Connection, lab_id: str, student_id: str) -> sqlite3.Row:
    row = connection.execute("SELECT * FROM lab_runs WHERE lab_id = ? AND student_id = ? AND lab_code = 'stage05'",
        (lab_id, student_id)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="实验不存在或不属于当前学生")
    return row


def _complex_array(values: list[list[float]]) -> np.ndarray:
    return np.asarray([complex(pair[0], pair[1]) for pair in values], dtype=np.complex128)


def _complex_pairs(values: np.ndarray) -> list[list[float]]:
    return [[float(value.real), float(value.imag)] for value in np.asarray(values, dtype=np.complex128)]


def _phase_slope_estimate(values: np.ndarray) -> float:
    signal = np.asarray(values, dtype=np.complex128)
    if signal.ndim != 1 or signal.size < 16 or not np.all(np.isfinite(signal)):
        raise ValueError("phase-slope estimation requires at least 16 finite complex samples")
    squared_phase = np.unwrap(np.angle(signal * signal))
    slope = float(np.polyfit(np.arange(signal.size, dtype=np.float64), squared_phase, 1)[0])
    return float(np.clip(slope / (4.0 * math.pi), -0.249999, 0.249999))


def _dc_estimate(values: np.ndarray, method: str) -> float:
    real = np.asarray(values, dtype=np.complex128).real
    if method == "mean":
        result = float(np.mean(real))
    elif method == "median":
        result = float(np.median(real))
    elif method == "trimmed_mean":
        ordered = np.sort(real)
        trim = int(ordered.size * 0.1)
        result = float(np.mean(ordered[trim : ordered.size - trim]))
    else:
        raise ValueError("unknown DC estimator")
    if not math.isfinite(result):
        raise ValueError("DC estimate is not finite")
    return result


def _frequency_estimate(values: np.ndarray, method: str) -> float:
    result = float(estimate_bpsk_frequency_offset(np.asarray(values, dtype=np.complex128))) if method == "fft" else _phase_slope_estimate(values)
    if not math.isfinite(result) or abs(result) >= 0.25:
        raise ValueError("frequency estimate is outside the unambiguous interval")
    return result


def _metrics(bits: np.ndarray, values: np.ndarray) -> dict:
    measured = calculate_bpsk_ber(bits, values)
    return {"n_errors": int(measured["n_errors"]), "n_bits": int(np.asarray(bits).size), "ber": float(measured["ber"])}


def _simulate(seed: int, scenario: str, dc_offset: float, epsilon: float) -> dict:
    experiment = simulate_multi_fault(seed=seed, scenario=scenario, dc_offset=dc_offset, epsilon=epsilon,
        n_symbols=N_SYMBOLS, eb_n0_db=EB_N0_DB)
    bits = np.asarray(experiment["bits"], dtype=np.int8)
    symbols = np.asarray(experiment["symbols"], dtype=np.float64)
    noise = np.asarray(experiment["noise"], dtype=np.complex128)
    clean = symbols.astype(np.complex128) + noise
    received = np.asarray(experiment["received"], dtype=np.complex128)
    return {"seed": str(seed), "scenario": scenario, "dc_offset": float(dc_offset), "epsilon": float(epsilon),
        "n_symbols": N_SYMBOLS, "eb_n0_db": EB_N0_DB, "bits": bits.tolist(), "symbols": symbols.tolist(),
        "received": _complex_pairs(received), "clean_reference": _complex_pairs(clean),
        "before": _metrics(bits, received), "clean_reference_metrics": _metrics(bits, clean),
        "ber_theoretical": float(experiment["ber_theoretical"])}


def _derive_assignment(private_secret: str, student_id: str) -> tuple[int, str, float, float]:
    secret = bytes.fromhex(private_secret)
    digest = hmac.new(secret, f"stage05:v1:{student_id}".encode("utf-8"), hashlib.sha256).digest()
    seed = int.from_bytes(digest[:8], "big")
    scenario = FAULT_SCENARIOS[int.from_bytes(digest[8:12], "big") % len(FAULT_SCENARIOS)]
    dc_offset = (DC_MAGNITUDE if digest[12] & 1 else -DC_MAGNITUDE) if scenario in ("dc_offset", "both") else 0.0
    epsilon = (FREQUENCY_MAGNITUDE if digest[13] & 1 else -FREQUENCY_MAGNITUDE) if scenario in ("frequency_offset", "both") else 0.0
    return seed, scenario, dc_offset, epsilon


def _create_lab(connection: sqlite3.Connection, student_id: str, mode: str) -> sqlite3.Row:
    if mode == "assignment":
        meta = connection.execute("SELECT value FROM app_meta WHERE key = 'assignment_seed_secret'").fetchone()
        seed, scenario, dc_offset, epsilon = _derive_assignment(meta["value"], student_id)
    else:
        seed = secrets.randbits(63)
        scenario = secrets.choice(FAULT_SCENARIOS)
        dc_offset = secrets.choice([-DC_MAGNITUDE, DC_MAGNITUDE]) if scenario in ("dc_offset", "both") else 0.0
        epsilon = secrets.choice([-FREQUENCY_MAGNITUDE, FREQUENCY_MAGNITUDE]) if scenario in ("frequency_offset", "both") else 0.0
    private = _simulate(seed, scenario, dc_offset, epsilon)
    lab_id, timestamp = str(uuid.uuid4()), _now()
    initial_state = {"stage": 1, "completed_stages": [], "measurements": {}, "observation": None,
        "initial_plan": None, "plan_revisions": [], "plan": None, "execution": None, "validation": None, "analysis": None}
    connection.execute("""INSERT INTO lab_runs(lab_id, student_id, lab_code, mode, seed, scenario, private_json,
        state_json, created_at, updated_at) VALUES(?, ?, 'stage05', ?, ?, ?, ?, ?, ?, ?)""",
        (lab_id, student_id, mode, str(seed), scenario, _json(private), _json(initial_state), timestamp, timestamp))
    _log_event(connection, lab_id, student_id, "lab_started", {"mode": mode, "n_symbols": N_SYMBOLS, "eb_n0_db": EB_N0_DB})
    return connection.execute("SELECT * FROM lab_runs WHERE lab_id = ?", (lab_id,)).fetchone()


def _score_f1(expected: set, actual: set) -> float:
    if not expected and not actual:
        return 1.0
    if not expected or not actual:
        return 0.0
    tp = len(expected & actual)
    precision, recall = tp / len(actual), tp / len(expected)
    return 0.0 if precision + recall == 0 else 2.0 * precision * recall / (precision + recall)


def _fault_evidence(private: dict, state: dict) -> dict[str, bool]:
    measurements = state.get("measurements") or {}
    received = _complex_array(private["received"])
    dc_value = float((measurements.get("i_mean") or measurements.get("iq_balance") or {}).get(
        "value", (measurements.get("iq_balance") or {}).get("mean_i", np.mean(received.real))))
    phase = measurements.get("phase_spectrum") or {}
    if phase:
        freq_value = float(phase.get("phase_slope_epsilon_hat", phase.get("fft_epsilon_hat", 0.0)))
    else:
        centered = received - float(np.mean(received.real))
        freq_value = _phase_slope_estimate(centered)
    return {"dc_offset": abs(dc_value) >= 0.12, "frequency_offset": abs(freq_value) >= 0.004}


def _actual_execution_metrics(private: dict, execution: dict) -> dict[str, float]:
    before_evm = float(np.sqrt(np.mean(np.abs(_complex_array(private["received"]) - np.asarray(private["symbols"], dtype=np.float64)) ** 2)))
    return {
        "before_ber": float(execution.get("before", private["before"]).get("ber", private["before"]["ber"])),
        "after_ber": float(execution.get("after", private["before"]).get("ber", private["before"]["ber"])),
        "residual_dc": abs(float(execution.get("residual_dc_i", np.mean(_complex_array(private["received"]).real)))),
        "residual_frequency": abs(float(execution.get("residual_frequency_fft", 0.0))),
        "evm": float(execution.get("constellation_evm_rms", before_evm)),
        "before_evm": float(execution.get("before_constellation_evm_rms", before_evm)),
    }


def _revision_evidence_link_status(previous: dict | None, updated: dict, state: dict) -> str:
    """Check structural relevance; semantic truth remains a teacher-review item."""
    if previous is None:
        return "initial_plan"
    old_faults = set(previous.get("diagnosed_faults", []))
    new_faults = set(updated.get("diagnosed_faults", []))
    changed_faults = old_faults ^ new_faults
    args = {(item.get("evidence_ref"), item.get("fault_hypothesis"), item.get("relationship"))
            for item in updated.get("evidence_arguments", [])}
    measurements = set(state.get("measurements", {})) | {"initial_ber", "region_table"}
    refs = set(updated.get("evidence_refs", []))
    relevant_refs = {
        "dc_offset": {"i_mean", "iq_balance", "region_table"},
        "frequency_offset": {"phase_spectrum", "region_table"},
    }
    for fault in changed_faults:
        relation = "supports" if fault in new_faults else "contradicts"
        if not any(ref in refs & measurements and hypothesis == fault and relation == submitted_relation
                   for ref, hypothesis, submitted_relation in args
                   for ref in relevant_refs[fault]):
            return "evidence_missing_or_unlinked"
    return "evidence_linked" if changed_faults else "no_diagnostic_change"


def _score_evidence_arguments(private: dict, state: dict, plan: dict, faults: set[str]) -> tuple[float, int]:
    observed = _fault_evidence(private, state)
    available = set(plan.get("evidence_refs", [])) & (set(state.get("measurements", {})) | {"initial_ber", "region_table"})
    supported: set[tuple[str, str, str]] = set()
    relevant = {"i_mean": {"dc_offset"}, "iq_balance": {"dc_offset"},
                "phase_spectrum": {"frequency_offset"}, "region_table": {"dc_offset", "frequency_offset"},
                "initial_ber": set()}
    for ref in available:
        if ref == "region_table":
            for hypothesis in ("dc_offset", "frequency_offset"):
                supported.add((ref, hypothesis, "supports" if observed[hypothesis] else "contradicts"))
            if not any(observed.values()):
                supported.add((ref, "none", "supports"))
            continue
        for hypothesis in relevant.get(ref, set()):
            supported.add((ref, hypothesis, "supports" if observed[hypothesis] else "contradicts"))
    submitted = {(item.get("evidence_ref"), item.get("fault_hypothesis"), item.get("relationship"))
                 for item in plan.get("evidence_arguments", [])}
    evidence_quality = _score_f1(supported, submitted)
    supported_faults = {fault for _, fault, relationship in submitted & supported if fault != "none" and relationship == "supports"}
    diagnosed = set(plan.get("diagnosed_faults", []))
    coherence = _score_f1(supported_faults, diagnosed)
    return 0.75 * evidence_quality + 0.25 * coherence, len(submitted & supported)


def _estimator_accuracy(private: dict, execution: dict, faults: set[str]) -> tuple[float, float]:
    values = []
    if "remove_dc" in execution.get("actions", []):
        target = float(private["dc_offset"])
        estimate = float(execution.get("dc_hat", 0.0))
        scale = max(abs(target), DC_MAGNITUDE * 0.25)
        values.append(max(0.0, 1.0 - abs(estimate - target) / scale))
    if "derotate" in execution.get("actions", []):
        target = float(private["epsilon"])
        estimate = float(execution.get("epsilon_hat", 0.0))
        scale = max(abs(target), FREQUENCY_MAGNITUDE * 0.25)
        values.append(max(0.0, 1.0 - abs(estimate - target) / scale))
    estimator_quality = sum(values) / len(values) if values else 1.0
    frequency_quality = 1.0
    if "frequency_offset" in faults and "derotate" in execution.get("actions", []):
        target = float(private["epsilon"])
        estimate = float(execution.get("epsilon_hat", 0.0))
        frequency_quality = max(0.0, 1.0 - abs(estimate - target) / max(abs(target), FREQUENCY_MAGNITUDE * 0.25))
    return estimator_quality, frequency_quality


def _applicable_risks(private: dict, plan: dict, faults: set[str]) -> set[str]:
    applicable = {"finite_sample"}
    if plan.get("actions"):
        applicable.add("estimator_bias")
    diagnosed = set(plan.get("diagnosed_faults", []))
    diagnosed_actions = ({"remove_dc"} if "dc_offset" in diagnosed else set()) | ({"derotate"} if "frequency_offset" in diagnosed else set())
    if diagnosed_actions - set(plan.get("actions", [])):
        applicable.add("uncompensated_fault")
    if "frequency_offset" in faults and abs(float(private["epsilon"])) >= 0.1:
        applicable.add("frequency_aliasing")
    return applicable


def calculate_scores(private: dict, state: dict, mode: Literal["practice", "assignment"] = "practice") -> dict:
    """Score objective evidence; leave free-text semantics explicitly for teacher review."""
    faults = {"dc_offset", "frequency_offset"} if private["scenario"] == "both" else ({private["scenario"]} if private["scenario"] != "none" else set())
    expected_marks = {(region, fault) for region in range(REGION_COUNT) for fault in faults}
    observation = state.get("observation") or {}
    execution = state.get("execution") or {}
    # Grade the plan snapshot that was actually executed. A later edit cannot
    # rewrite the experimental decision that produced the recorded outcome.
    plan = execution.get("plan_snapshot") or state.get("plan") or state.get("initial_plan") or {}
    marks = {(int(mark["region_id"]), mark["fault_type"]) for mark in observation.get("marks", [])}
    mark_f1 = _score_f1(expected_marks, marks)
    fault_f1 = _score_f1(faults, set(plan.get("diagnosed_faults", [])))
    diagnosis = 30.0 * (0.65 * mark_f1 + 0.35 * fault_f1)

    actions = set(plan.get("actions", []))
    expected_actions = ({"remove_dc"} if "dc_offset" in faults else set()) | ({"derotate"} if "frequency_offset" in faults else set())
    action_f1 = _score_f1(expected_actions, actions)
    applied = execution.get("actions", [])
    executed_actions = set(applied)
    execution_match = execution.get("plan_match", "unrecorded")
    match_quality = {"exact": 1.0, "supported_deviation": 0.75, "unsupported_deviation": 0.0}.get(execution_match, 0.0)
    execution_consistency = 0.5 * float(executed_actions == actions) + 0.5 * match_quality
    estimator_quality, sequence_quality = _estimator_accuracy(private, execution, faults)
    evidence_quality, valid_arguments = _score_evidence_arguments(private, state, plan, faults)
    metrics = _actual_execution_metrics(private, execution)
    improved_metrics = set()
    if metrics["after_ber"] < metrics["before_ber"]:
        improved_metrics.add("ber")
    if metrics["residual_dc"] < abs(float(np.mean(_complex_array(private["received"]).real))) - 1e-9:
        improved_metrics.add("residual_dc")
    centered_received = _complex_array(private["received"]) - float(np.mean(_complex_array(private["received"]).real))
    initial_freq_residual = abs(_phase_slope_estimate(centered_received))
    if metrics["residual_frequency"] < initial_freq_residual - 1e-9:
        improved_metrics.add("residual_frequency")
    if metrics["evm"] < metrics["before_evm"] - 1e-9:
        improved_metrics.add("evm")
    expected_metric_quality = _score_f1(set(plan.get("expected_metrics", [])), improved_metrics)
    expected_plan_actions = ({"remove_dc"} if "dc_offset" in set(plan.get("diagnosed_faults", [])) else set()) | ({"derotate"} if "frequency_offset" in set(plan.get("diagnosed_faults", [])) else set())
    diagnosis_plan_coherence = _score_f1(expected_plan_actions, actions)
    risk_quality = _score_f1(_applicable_risks(private, plan, faults), set(plan.get("risk_acknowledgements", [])))
    decision = (10.0 * action_f1 * execution_consistency + 5.0 * diagnosis_plan_coherence
                + 3.0 * estimator_quality + 2.0 * evidence_quality + 2.0 * risk_quality
                + 3.0 * expected_metric_quality)

    if not expected_actions:
        order = 10.0 if not executed_actions else 0.0
    else:
        action_coverage = _score_f1(expected_actions, executed_actions)
        planned_dc_gain = float(plan.get("planned_dc_gain", 1.0))
        planned_frequency_gain = float(plan.get("planned_frequency_gain", 1.0))
        gain_quality = (max(0.0, 1.0 - abs(float(execution.get("dc_gain", 1.0)) - planned_dc_gain) / 1.5)
                        + max(0.0, 1.0 - abs(float(execution.get("frequency_gain", 1.0)) - planned_frequency_gain) / 1.5)) / 2.0
        evidence_at_execution = set(execution.get("measurement_snapshot", {})) | {"initial_ber", "region_table"}
        precondition_quality = float(set(plan.get("evidence_refs", [])) <= evidence_at_execution)
        sequence_order_quality = gain_quality * precondition_quality
        # Frequency estimation consumes DC-centered samples only when DC
        # removal is ordered first. A reversed pair is still evaluated against
        # its observed estimate, but cannot receive full sequencing credit.
        execution_order = list(applied)
        has_dc_frequency_dependency = {"dc_offset", "frequency_offset"} <= faults
        reversed_dependency = (has_dc_frequency_dependency
            and "remove_dc" in execution_order and "derotate" in execution_order
            and execution_order.index("derotate") < execution_order.index("remove_dc"))
        if reversed_dependency:
            sequence_order_quality = min(sequence_order_quality, 0.75, sequence_quality)
        order = 5.0 * action_coverage + 5.0 * sequence_order_quality * action_coverage

    before = execution.get("before", private["before"])
    after = execution.get("after", before)
    before_ber, after_ber = float(before["ber"]), float(after["ber"])
    if mode == "assignment":
        # Assignment scoring uses only the public, paired BER measurements.
        # The hidden clean-reference BER is intentionally not read on this path.
        if faults:
            ber_quality = (1.0 if after_ber <= 0.0 else 0.0) if before_ber <= 0.0 else max(
                0.0, min(1.0, (before_ber - after_ber) / before_ber))
        else:
            # Keep the former no-fault 2% tolerance, now as an explicit fixed
            # quality ceiling rather than a hidden sample-specific baseline.
            ber_quality = max(0.0, min(1.0, 1.0 - max(0.0, after_ber) / 0.02))
    else:
        clean_ber = float(private["clean_reference_metrics"]["ber"])
        if faults:
            ber_quality = max(0.0, min(1.0, (before_ber - after_ber) / max(before_ber - clean_ber, 1.0 / private["n_symbols"])))
        else:
            ber_quality = max(0.0, min(1.0, 1.0 - max(0.0, after_ber - clean_ber) / max(0.02, clean_ber + 1.0 / private["n_symbols"])))
    dc_residual = abs(float(execution.get("residual_dc_i", 0.0)))
    freq_residual = abs(float(execution.get("residual_frequency_fft", 0.0)))
    dc_quality = max(0.0, 1.0 - dc_residual / (DC_MAGNITUDE if "dc_offset" in faults else 0.15))
    freq_quality = max(0.0, 1.0 - freq_residual / (FREQUENCY_MAGNITUDE if "frequency_offset" in faults else 0.01))
    evm_quality = max(0.0, 1.0 - float(execution.get("constellation_evm_rms", 1.0)) / 0.55)
    check_results = (state.get("validation") or {}).get("results", [])
    count_quality = min(len(check_results) / 4.0, 1.0)
    pass_quality = sum(1 for item in check_results if item.get("passed")) / max(len(check_results), 1)
    validation_quality = 0.5 * count_quality + 0.5 * pass_quality
    result_quality = 12.0 * ber_quality + 4.0 * dc_quality + 4.0 * freq_quality + 3.0 * evm_quality + 2.0 * validation_quality

    analysis = state.get("analysis") or {}
    actual_outcome = "improved" if after_ber < before_ber else "worsened" if after_ber > before_ber else "unchanged"
    conclusion_accuracy = float(analysis.get("quality_change") == actual_outcome)
    actual_metrics = {"before_ber": float(before["ber"]), "after_ber": float(after["ber"]),
        "residual_dc": abs(float(execution.get("residual_dc_i", 0.0))),
        "residual_frequency": abs(float(execution.get("residual_frequency_fft", 0.0))),
        "evm": float(execution.get("constellation_evm_rms", 0.0))}
    claims = analysis.get("metric_claims", [])
    correct_claims = {claim.get("metric") for claim in claims
                      if claim.get("metric") in actual_metrics and
                      math.isclose(float(claim.get("observed_value", math.inf)), actual_metrics[claim["metric"]], rel_tol=1e-5, abs_tol=1e-9)}
    metric_claim_quality = min(len(correct_claims & {"before_ber", "after_ber", "residual_dc", "residual_frequency", "evm"}) / 3.0, 1.0)
    dc_remains = abs(float(execution.get("residual_dc_i", 0.0))) > 0.12
    freq_remains = abs(float(execution.get("residual_frequency_fft", 0.0))) > 0.004
    residual_judgement = analysis.get("residual_judgement", "not_applicable")
    expected_residual = ("both_remain" if dc_remains and freq_remains else
                         "dc_remains" if dc_remains else "frequency_remains" if freq_remains else
                         "not_applicable" if not faults else "both_resolved")
    residual_accuracy = float(residual_judgement == expected_residual)
    applicable_limitations = {"finite_sample", "awgn"}
    if estimator_quality < 0.9:
        applicable_limitations.add("estimation_bias")
    if "frequency_offset" in faults and abs(float(private["epsilon"])) >= 0.1:
        applicable_limitations.add("aliasing")
    limitation_quality = _score_f1(applicable_limitations, set(analysis.get("limitation_tags", [])))
    evm_outcome = ("improved" if metrics["evm"] < metrics["before_evm"] else
                   "worsened" if metrics["evm"] > metrics["before_evm"] else "unchanged")
    evm_interpretation_accuracy = float(analysis.get("evm_interpretation") == evm_outcome)
    conclusion_consistency = conclusion_accuracy * metric_claim_quality
    analysis_score = (3.0 * metric_claim_quality + 2.0 * conclusion_accuracy + 2.0 * residual_accuracy
                      + 1.0 * evm_interpretation_accuracy + 1.0 * limitation_quality + conclusion_consistency)
    dimensions = {
        "problem_diagnosis": round(max(0.0, min(SCORE_WEIGHTS["problem_diagnosis"], diagnosis)), 2),
        "solution_decision": round(max(0.0, min(SCORE_WEIGHTS["solution_decision"], decision)), 2),
        "operation_order": round(max(0.0, min(SCORE_WEIGHTS["operation_order"], order)), 2),
        "result_quality": round(max(0.0, min(SCORE_WEIGHTS["result_quality"], result_quality)), 2),
        "analysis_conclusion": round(max(0.0, min(SCORE_WEIGHTS["analysis_conclusion"], analysis_score)), 2),
    }
    dimensions["total"] = round(sum(dimensions.values()), 2)
    return {"dimensions": dimensions, "criteria": {
        "diagnosis_mark_f1": round(mark_f1, 4), "fault_selection_f1": round(fault_f1, 4),
        "strategy_action_f1": round(action_f1, 4), "estimator_quality_from_actual_parameter_error": round(estimator_quality, 4),
        "risk_applicability_f1": round(risk_quality, 4),
        "execution_plan_consistency": round(execution_consistency, 4), "valid_evidence_arguments": valid_arguments,
        "operation_sequence_quality": round(sequence_order_quality if expected_actions else float(not executed_actions), 4),
        "expected_metric_quality_from_observed_improvement": round(expected_metric_quality, 4),
        "analysis_metric_claim_accuracy": round(metric_claim_quality, 4),
        "analysis_residual_judgement_accuracy": round(residual_accuracy, 4),
        "analysis_evm_interpretation_accuracy": round(evm_interpretation_accuracy, 4),
        "ber_recovery_fraction": round(ber_quality, 4), "residual_dc_quality": round(dc_quality, 4),
        "residual_frequency_quality": round(freq_quality, 4), "evm_quality": round(evm_quality, 4),
        "validation_quality": round(validation_quality, 4), "analysis_outcome_accuracy": round(conclusion_accuracy, 4),
        "analysis_limitations_f1": round(limitation_quality, 4)}, "rationale": {
        "problem_diagnosis": "按 8 个实测信号区段的故障标记 F1 与最终故障组合 F1 计算，允许漏检和误报获得部分分。",
        "solution_decision": "按真实故障动作覆盖、计划与执行一致性、估计值相对服务端真实参数的误差、证据论证、适用风险 F1 及实际改善指标计分；教师复核自由文本理由。",
        "operation_order": "按真实执行顺序的动作覆盖、频偏估计输入依赖、计划增益匹配及执行前测量证据前置条件计分；逆序但实测有效的操作仍可获得部分分。",
        "result_quality": ("根据公开的同帧 before/after BER 改善比例、残留 DC、残留频偏、星座 EVM 与所选校验结果计算；不使用隐藏 clean-reference BER。"
            if mode == "assignment" else "根据同一数据帧的实际 BER 恢复率、残留 DC、残留频偏、星座 EVM 与所选校验结果计算。"),
        "analysis_conclusion": "依据当前执行的数值引用准确度、实际 BER/EVM 趋势、残差阈值判断及适用局限性 F1 计分；分析文字的其他语义需教师复核。"},
        "review": {"teacher_review_required": True,
            "items": ["decision_rationale_semantics", "analysis_narrative_semantics"]
                + (["supported_execution_deviation"] if execution_match == "supported_deviation" else [])
                + (["plan_revised_after_execution_not_applied"] if int(state.get("plan_version", execution.get("plan_version", 1)) or 1) > int(execution.get("plan_version", 1)) else []),
            "machine_verifiable_total": dimensions["total"],
            "teacher_review_status": "pending",
            "final_confirmed_score": None,
            "text_semantics_scored_automatically": False}}


def _execution_plan_status(initial_plan: dict, body: ExecutionRequest, measurements: dict,
                           actual_plan: dict | None = None) -> str:
    actual_plan = actual_plan or initial_plan
    same_actions = list(body.actions) == list(actual_plan.get("actions", []))
    same_gains = (math.isclose(float(body.dc_gain), float(actual_plan.get("planned_dc_gain", 1.0)), abs_tol=1e-9)
                  and math.isclose(float(body.frequency_gain), float(actual_plan.get("planned_frequency_gain", 1.0)), abs_tol=1e-9))
    same_estimators = True  # estimator choice belongs to the active versioned plan
    if same_actions and same_gains and same_estimators:
        return "exact"
    available = set(measurements) | {"initial_ber", "region_table"}
    supplied = set(body.adjustment_evidence_refs)
    changed_actions = set(body.actions) ^ set(actual_plan.get("actions", []))
    relevant_refs: set[str] = set()
    if "remove_dc" in changed_actions or not math.isclose(float(body.dc_gain), float(actual_plan.get("planned_dc_gain", 1.0)), abs_tol=1e-9):
        relevant_refs.update({"i_mean", "iq_balance", "region_table"})
    if "derotate" in changed_actions or not math.isclose(float(body.frequency_gain), float(actual_plan.get("planned_frequency_gain", 1.0)), abs_tol=1e-9):
        relevant_refs.update({"phase_spectrum", "region_table"})
    if actual_plan.get("dc_estimator") != initial_plan.get("dc_estimator"):
        relevant_refs.update({"i_mean", "iq_balance", "region_table"})
    if actual_plan.get("frequency_estimator") != initial_plan.get("frequency_estimator"):
        relevant_refs.update({"phase_spectrum", "region_table"})
    evidence_valid = bool(supplied & relevant_refs) and supplied <= available
    reason_present = len(body.adjustment_reason.strip()) >= 20
    return "supported_deviation" if evidence_valid and reason_present else "unsupported_deviation"


def _run_execution(private: dict, plan: dict, body: ExecutionRequest, comparison_plan: dict | None = None,
                   measurements: dict | None = None, plan_version: int = 1) -> dict:
    comparison_plan = comparison_plan or plan
    measurements = measurements or {}
    if not set(body.adjustment_evidence_refs) <= (set(measurements) | {"initial_ber", "region_table"}):
        raise HTTPException(status_code=422, detail="动态调整引用了尚未采集的证据")
    plan_match = _execution_plan_status(comparison_plan, body, measurements, plan)
    bits = np.asarray(private["bits"], dtype=np.int8)
    received = _complex_array(private["received"])
    symbols = np.asarray(private["symbols"], dtype=np.float64)
    actions = list(body.actions)
    if len(actions) != len(set(actions)):
        raise HTTPException(status_code=422, detail="同一补偿操作不能重复加入执行序列")
    dc_hat = _dc_estimate(received, plan["dc_estimator"])
    dc_centered = received - body.dc_gain * dc_hat
    dc_before_frequency = "remove_dc" in actions and ("derotate" not in actions or actions.index("remove_dc") < actions.index("derotate"))
    epsilon_hat = _frequency_estimate(dc_centered if dc_before_frequency else received, plan["frequency_estimator"])
    corrected = received.copy()
    steps = []
    for operation in actions:
        if operation == "remove_dc":
            applied = body.dc_gain * dc_hat
            corrected = corrected - applied
            label, parameters = "I 路 DC 估计值扣除", {"dc_hat": dc_hat, "gain": float(body.dc_gain), "applied_offset": applied}
        else:
            applied = body.frequency_gain * epsilon_hat
            if abs(applied) >= 0.25:
                raise HTTPException(status_code=422, detail="当前频偏增益会超出无歧义补偿范围")
            corrected = compensate_bpsk_frequency_offset(corrected, applied)
            label, parameters = "按估计频偏反向旋转", {"epsilon_hat": epsilon_hat, "gain": float(body.frequency_gain), "applied_epsilon": applied}
        steps.append({"operation": operation, "label": label, "parameters": parameters, "metrics": _metrics(bits, corrected)})
    before, after = _metrics(bits, received), _metrics(bits, corrected)
    evm_before = float(np.sqrt(np.mean(np.abs(received - symbols) ** 2)))
    evm = float(np.sqrt(np.mean(np.abs(corrected - symbols) ** 2)))
    residual_dc = float(np.mean(corrected.real))
    residual_fft, residual_slope = _frequency_estimate(corrected, "fft"), _phase_slope_estimate(corrected)
    replay = received.copy()
    for operation in actions:
        replay = replay - body.dc_gain * dc_hat if operation == "remove_dc" else compensate_bpsk_frequency_offset(replay, body.frequency_gain * epsilon_hat)
    return {"actions": actions, "plan_version": int(plan_version), "plan_snapshot": copy.deepcopy(plan),
        "measurement_snapshot": copy.deepcopy(measurements), "executed_at": _now(),
        "planned_actions": list(comparison_plan.get("actions", [])),
        "planned_dc_gain": float(comparison_plan.get("planned_dc_gain", 1.0)),
        "planned_frequency_gain": float(comparison_plan.get("planned_frequency_gain", 1.0)),
        "plan_match": plan_match, "teacher_review_required": plan_match != "exact",
        "adjustment_evidence_refs": list(body.adjustment_evidence_refs), "adjustment_reason": body.adjustment_reason.strip(),
        "planned_dc_estimator": comparison_plan.get("dc_estimator"),
        "planned_frequency_estimator": comparison_plan.get("frequency_estimator"),
        "dc_estimator": plan["dc_estimator"], "frequency_estimator": plan["frequency_estimator"],
        "dc_hat": dc_hat, "epsilon_hat": epsilon_hat, "dc_gain": float(body.dc_gain), "frequency_gain": float(body.frequency_gain),
        "before": before, "clean_reference": private["clean_reference_metrics"], "after": after,
        "residual_dc_i": residual_dc, "residual_frequency_fft": residual_fft, "residual_frequency_slope": residual_slope,
        "before_constellation_evm_rms": evm_before, "constellation_evm_rms": evm, "replay_digest": hashlib.sha256(np.ascontiguousarray(replay).view(np.uint8)).hexdigest(),
        "replay_matches": bool(np.array_equal(replay, corrected)), "steps": steps,
        "samples": {"i": corrected.real[::16].astype(float).tolist(), "q": corrected.imag[::16].astype(float).tolist()},
        "private_corrected": _complex_pairs(corrected)}


def _public_execution(execution: dict | None) -> dict | None:
    if execution is None:
        return None
    allowed = (
        "actions", "planned_actions", "planned_dc_gain", "planned_frequency_gain", "plan_match",
        "plan_version", "executed_at",
        "teacher_review_required", "adjustment_evidence_refs", "adjustment_reason",
        "planned_dc_estimator", "planned_frequency_estimator", "dc_estimator", "frequency_estimator",
        "dc_hat", "epsilon_hat", "dc_gain", "frequency_gain",
        "before", "after", "residual_dc_i", "residual_frequency_fft", "residual_frequency_slope",
        "before_constellation_evm_rms", "constellation_evm_rms", "replay_digest", "replay_matches", "steps", "samples",
    )
    return {key: execution[key] for key in allowed if key in execution}


def _public_lab(connection: sqlite3.Connection, row: sqlite3.Row) -> dict:
    private, state = json.loads(row["private_json"]), json.loads(row["state_json"])
    received = _complex_array(private["received"])
    regions = []
    for region_id in range(REGION_COUNT):
        start = region_id * REGION_SIZE
        block = received[start : start + REGION_SIZE]
        regions.append({"region_id": region_id, "symbol_start": start, "symbol_end_exclusive": start + REGION_SIZE,
            "mean_i": float(np.mean(block.real)), "mean_q": float(np.mean(block.imag)),
            "rms": float(np.sqrt(np.mean(np.abs(block) ** 2))), "phase_slope_estimate": _phase_slope_estimate(block)})
    submissions = connection.execute("SELECT COUNT(*) AS n FROM submissions WHERE student_id = ? AND lab_id = ? AND mode = 'assignment'", (row["student_id"], row["lab_id"])).fetchone()["n"]
    best = connection.execute("SELECT MAX(total_score) AS score FROM submissions WHERE student_id = ? AND lab_code = 'stage05' AND mode = 'assignment'", (row["student_id"],)).fetchone()["score"]
    public = {"lab_id": row["lab_id"], "lab_code": row["lab_code"], "mode": row["mode"],
        "title": "复基带通信链路：多故障诊断与联合补偿",
        "background": "接收端质量突然下降。监测帧来自 BPSK 复基带链路，噪声水平与发送序列在本帧内固定；接收端可能存在 I 路直流偏置、载波频偏、两者叠加或无明显故障。",
        "objective": "从同一帧 I/Q 样本中定位异常证据，自主选择诊断与补偿方法，比较不同操作顺序的实际影响，并用可复核指标形成结论。",
        "requirements": ["至少完成一次真实测量并标记信号区段", "提交故障组合、方案理由与风险判断", "配置估计器、补偿操作顺序和参数", "运行至少两项结果校验并提交六项实验分析"],
        "stage": state["stage"], "completed_stages": state["completed_stages"], "n_symbols": private["n_symbols"], "eb_n0_db": private["eb_n0_db"],
        "before": private["before"],
        "signal": {"i": [float(v) for v in received.real], "q": [float(v) for v in received.imag],
            "constellation": [{"i": float(v.real), "q": float(v.imag)} for v in received[::16]]},
        "regions": regions, "measurements": state["measurements"], "observation": state["observation"],
        "initial_plan": state.get("initial_plan"), "plan": state["plan"],
        "plan_version": int(state.get("plan_version", 0)), "plan_revisions": state.get("plan_revisions", []),
        "execution": _public_execution(state["execution"]),
        "validation": state["validation"], "analysis": state["analysis"], "submission_count": submissions,
        "submissions_remaining": max(0, ASSIGNMENT_SUBMISSIONS - submissions) if row["mode"] == "assignment" else None,
        "best_assignment_score": best, "saved_at": row["updated_at"]}
    if row["mode"] == "practice":
        public["seed"] = private["seed"]
        public["ber_theoretical"] = private["ber_theoretical"]
        public["clean_reference"] = private["clean_reference_metrics"]
    return public


def _save_state(connection: sqlite3.Connection, row: sqlite3.Row, student_id: str, state: dict, action: str, payload: object) -> sqlite3.Row:
    connection.execute("UPDATE lab_runs SET state_json = ?, updated_at = ? WHERE lab_id = ? AND student_id = ?", (_json(state), _now(), row["lab_id"], student_id))
    _log_event(connection, row["lab_id"], student_id, action, payload)
    return _read_lab(connection, row["lab_id"], student_id)


def _unique(values: list[str], field_name: str) -> list[str]:
    if len(values) != len(set(values)):
        raise HTTPException(status_code=422, detail=f"{field_name} 中存在重复选项")
    return values


@router.post("/api/student/register")
def register_student(request: Request, response: Response, body: RegisterRequest):
    salt = secrets.token_bytes(16)
    with _database(write=True) as connection:
        if connection.execute("SELECT 1 FROM students WHERE student_id = ?", (body.student_id,)).fetchone():
            raise HTTPException(status_code=409, detail="该学生账号已注册")
        connection.execute("INSERT INTO students(student_id, display_name, password_salt, password_hash, created_at) VALUES(?, ?, ?, ?, ?)",
            (body.student_id, body.display_name, salt.hex(), _password_hash(body.password, salt), _now()))
        _new_session(connection, body.student_id, request, response)
        student = connection.execute("SELECT student_id, display_name, created_at FROM students WHERE student_id = ?", (body.student_id,)).fetchone()
    return {"student": _student_view(student)}


@router.post("/api/student/login")
def login_student(request: Request, response: Response, body: LoginRequest):
    with _database(write=True) as connection:
        student = connection.execute("SELECT * FROM students WHERE student_id = ?", (body.student_id,)).fetchone()
        valid = student is not None and hmac.compare_digest(_password_hash(body.password, bytes.fromhex(student["password_salt"])), student["password_hash"])
        if not valid:
            raise HTTPException(status_code=401, detail="学生账号或密码不正确")
        _new_session(connection, student["student_id"], request, response)
        return {"student": _student_view(student)}


@router.get("/api/student/me")
def current_student(request: Request):
    return {"student": _student_view(_require_student(request))}


@router.post("/api/student/logout")
def logout_student(request: Request, response: Response):
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        with _database(write=True) as connection:
            connection.execute("DELETE FROM sessions WHERE token_hash = ?", (hashlib.sha256(token.encode("utf-8")).hexdigest(),))
    response.delete_cookie(SESSION_COOKIE, path="/", httponly=True, samesite="lax")
    return {"status": "logged_out"}


@router.post("/api/student/change-password")
def change_student_password(request: Request, response: Response, body: ChangePasswordRequest):
    current = _require_student(request)
    with _database(write=True) as connection:
        student = connection.execute("SELECT * FROM students WHERE student_id = ?", (current["student_id"],)).fetchone()
        calculated = _password_hash(body.current_password, bytes.fromhex(student["password_salt"]))
        if not hmac.compare_digest(calculated, student["password_hash"]):
            raise HTTPException(status_code=400, detail="当前密码不正确")
        if body.current_password == body.new_password:
            raise HTTPException(status_code=422, detail="新密码不能与当前密码相同")
        salt = secrets.token_bytes(16)
        connection.execute("UPDATE students SET password_salt = ?, password_hash = ? WHERE student_id = ?", (salt.hex(), _password_hash(body.new_password, salt), current["student_id"]))
        connection.execute("DELETE FROM sessions WHERE student_id = ?", (current["student_id"],))
        _new_session(connection, current["student_id"], request, response)
        updated = connection.execute("SELECT student_id, display_name, created_at FROM students WHERE student_id = ?", (current["student_id"],)).fetchone()
    return {"status": "password_changed", "student": _student_view(updated)}


@router.post("/api/stage05/labs/start")
def start_lab(request: Request, body: LabStartRequest):
    student = _require_student(request)
    with _database(write=True) as connection:
        if body.mode == "assignment":
            row = connection.execute("SELECT * FROM lab_runs WHERE student_id = ? AND lab_code = 'stage05' AND mode = 'assignment'", (student["student_id"],)).fetchone()
            if row is None:
                row = _create_lab(connection, student["student_id"], body.mode)
        else:
            row = _create_lab(connection, student["student_id"], body.mode)
        return _public_lab(connection, row)


@router.get("/api/stage05/labs/current")
def current_lab(request: Request, mode: Literal["practice", "assignment"] = "practice"):
    student = _require_student(request)
    with _database(write=True) as connection:
        if mode == "assignment":
            row = connection.execute("SELECT * FROM lab_runs WHERE student_id = ? AND lab_code = 'stage05' AND mode = 'assignment'", (student["student_id"],)).fetchone()
            if row is None:
                row = _create_lab(connection, student["student_id"], mode)
        else:
            row = connection.execute("SELECT * FROM lab_runs WHERE student_id = ? AND lab_code = 'stage05' AND mode = 'practice' ORDER BY created_at DESC LIMIT 1", (student["student_id"],)).fetchone()
            if row is None:
                row = _create_lab(connection, student["student_id"], mode)
        return _public_lab(connection, row)


@router.get("/api/stage05/labs/{lab_id}")
def get_lab(lab_id: str, request: Request):
    student = _require_student(request)
    with _database() as connection:
        return _public_lab(connection, _read_lab(connection, lab_id, student["student_id"]))


@router.get("/api/stage05/labs/{lab_id}/hints")
def lab_hints(lab_id: str, request: Request):
    student = _require_student(request)
    with _database() as connection:
        row = _read_lab(connection, lab_id, student["student_id"])
        if row["mode"] != "practice":
            raise HTTPException(status_code=403, detail="作业模式不提供提示")
        stage = json.loads(row["state_json"])["stage"]
    hints = {
        1: ["分开观察 I 路均值和相位随符号序号的变化；两类故障在波形中的指纹不同。", "短区段均值会受随机比特和 AWGN 影响，比较多个区段，不要把一次波动当成确定故障。"],
        2: ["方案应与自己标记的证据对应；只补偿一种故障时，另一种故障仍会保留。", "频偏估计依赖输入信号是否已去除 DC；把操作顺序和估计器假设一起写进理由。"],
        3: ["查看每一步之后的 BER，而不只看最终一行。增益小于 1 会欠补偿，过大可能过补偿。", "先移除 DC 再估计频偏，通常能减少 DC 对平方谱估计的干扰。"],
        4: ["用至少两种相互补充的指标验证：BER、I 路残差、残余频偏和 EVM 分别回答不同问题。", "验证结果来自实际处理后的同一帧数据；失败项可以作为返回调整方案的依据。"],
        5: ["结论请引用实际 BER、残余量或 EVM；说明你的操作顺序为何适合本次信号。", "有限样本、噪声、估计偏差和频偏无歧义范围都是可讨论的局限。"],
    }
    return {"stage": stage, "hints": hints.get(stage, hints[5])}


@router.post("/api/stage05/labs/{lab_id}/measure")
def measure_lab(lab_id: str, request: Request, body: MeasurementRequest):
    student = _require_student(request)
    _unique(body.tools, "测量工具")
    with _database(write=True) as connection:
        row = _read_lab(connection, lab_id, student["student_id"])
        private, state = json.loads(row["private_json"]), json.loads(row["state_json"])
        received = _complex_array(private["received"])
        outputs = state["measurements"]
        if "i_mean" in body.tools:
            outputs["i_mean"] = {"value": float(np.mean(received.real)), "standard_error": float(np.std(received.real, ddof=1) / math.sqrt(received.size)), "unit": "接收端 I 路幅度"}
        if "iq_balance" in body.tools:
            outputs["iq_balance"] = {"mean_i": float(np.mean(received.real)), "mean_q": float(np.mean(received.imag)),
                "rms_i": float(np.sqrt(np.mean(received.real ** 2))), "rms_q": float(np.sqrt(np.mean(received.imag ** 2))), "unit": "归一化幅度"}
        if "phase_spectrum" in body.tools:
            centered = received - float(np.mean(received.real))
            outputs["phase_spectrum"] = {"fft_epsilon_hat": _frequency_estimate(centered, "fft"),
                "phase_slope_epsilon_hat": _phase_slope_estimate(centered), "unit": "cycles/symbol", "unambiguous_interval": [-0.25, 0.25]}
        state["measurements"] = outputs
        state["stage"] = 1
        state["completed_stages"] = []
        state["observation"] = state["plan"] = state["execution"] = state["validation"] = state["analysis"] = None
        state["initial_plan"] = None
        state["plan_revisions"] = []
        updated = _save_state(connection, row, student["student_id"], state, "measurement_collected", {"tools": body.tools, "outputs": {tool: outputs[tool] for tool in body.tools}})
        return _public_lab(connection, updated)


@router.post("/api/stage05/labs/{lab_id}/observe")
def save_observation(lab_id: str, request: Request, body: ObservationRequest):
    student = _require_student(request)
    keys = [(mark.region_id, mark.fault_type) for mark in body.marks]
    if len(keys) != len(set(keys)):
        raise HTTPException(status_code=422, detail="同一区段的同类标记不能重复")
    with _database(write=True) as connection:
        row = _read_lab(connection, lab_id, student["student_id"])
        state = json.loads(row["state_json"])
        if not state["measurements"]:
            raise HTTPException(status_code=409, detail="先运行至少一项测量工具，再提交区段判断")
        state["observation"] = {"marks": [mark.model_dump() for mark in body.marks], "note": body.note.strip()}
        state["stage"] = 2
        state["completed_stages"] = [1]
        state["plan"] = state["execution"] = state["validation"] = state["analysis"] = None
        state["initial_plan"] = None
        state["plan_revisions"] = []
        updated = _save_state(connection, row, student["student_id"], state, "observation_saved", state["observation"])
        response = _public_lab(connection, updated)
        if row["mode"] == "practice":
            private = json.loads(row["private_json"])
            faults = {"dc_offset", "frequency_offset"} if private["scenario"] == "both" else ({private["scenario"]} if private["scenario"] != "none" else set())
            expected = {(region, fault) for region in range(REGION_COUNT) for fault in faults}
            selected = set(keys)
            false_positives = sorted(selected - expected)
            missed = sorted(expected - selected)
            response["practice_diagnostic_feedback"] = {
                "correct_marks": len(expected & selected),
                "incorrect_marks": len(false_positives),
                "missed_marks": len(missed),
                "identified_faults": sorted({fault for _, fault in selected}),
                "false_positive_details": [{"region_id": region, "fault_type": fault,
                    "reason": "该故障并未出现在本次仿真帧；短区段波动可能来自比特分布与 AWGN。"}
                    for region, fault in false_positives],
                "missed_mark_details": [{"region_id": region, "fault_type": fault,
                    "reason": "本次仿真在该故障通道含有异常，但当前标记遗漏了这个区段。"}
                    for region, fault in missed],
            }
        return response


@router.post("/api/stage05/labs/{lab_id}/plan")
def save_plan(lab_id: str, request: Request, body: PlanRequest):
    student = _require_student(request)
    for values, label in ((body.diagnosed_faults, "故障判断"), (body.actions, "方案操作"), (body.evidence_refs, "证据引用"), (body.risk_acknowledgements, "风险确认"), (body.expected_metrics, "预期改善指标")):
        _unique(values, label)
    if not body.evidence_refs:
        raise HTTPException(status_code=422, detail="至少引用一项测量或数据证据")
    with _database(write=True) as connection:
        row = _read_lab(connection, lab_id, student["student_id"])
        state = json.loads(row["state_json"])
        if state["observation"] is None:
            raise HTTPException(status_code=409, detail="完成问题诊断后才能提交方案")
        available_evidence = set(state["measurements"]) | {"initial_ber", "region_table"}
        argument_refs = [argument.evidence_ref for argument in body.evidence_arguments]
        _unique(argument_refs, "结构化论证证据")
        if not set(body.evidence_refs) <= available_evidence or not set(argument_refs) <= available_evidence:
            raise HTTPException(status_code=422, detail="所引用的测量证据尚未运行；请先采集该项数据")
        new_plan = body.model_dump()
        previous_plan = copy.deepcopy(state.get("plan"))
        version = int(state.get("plan_version", 0)) + 1
        revised_after_execution = state.get("execution") is not None
        timestamp = _now()
        revision = {
            "version": version,
            "prior_plan": previous_plan,
            "plan": copy.deepcopy(new_plan),
            "reason": body.rationale,
            "supporting_measurement_evidence": list(body.evidence_refs),
            "measurement_evidence_snapshot": {ref: copy.deepcopy(state.get("measurements", {}).get(ref))
                for ref in body.evidence_refs if ref in state.get("measurements", {})},
            "evidence_arguments": copy.deepcopy(new_plan.get("evidence_arguments", [])),
            "evidence_link_status": _revision_evidence_link_status(previous_plan, new_plan, state),
            "changed_at": timestamp,
            "timing": "after_execution" if revised_after_execution else "before_execution",
        }
        if state.get("initial_plan") is None:
            state["initial_plan"] = copy.deepcopy(new_plan)
        state.setdefault("plan_revisions", []).append(revision)
        state["plan_version"] = version
        state["plan"] = new_plan
        if not revised_after_execution:
            state["execution"] = state["validation"] = state["analysis"] = None
            state["stage"] = 3
            state["completed_stages"] = sorted(set(state["completed_stages"] + [1, 2]))
        else:
            revision["execution_plan_version"] = state["execution"].get("plan_version", 1)
        return _public_lab(connection, _save_state(connection, row, student["student_id"], state, "decision_plan_saved", revision))


@router.post("/api/stage05/labs/{lab_id}/preview")
def preview_execution(lab_id: str, request: Request, body: ExecutionRequest):
    student = _require_student(request)
    with _database(write=True) as connection:
        row = _read_lab(connection, lab_id, student["student_id"])
        state = json.loads(row["state_json"])
        plan = state["plan"]
        if plan is None:
            raise HTTPException(status_code=409, detail="先提交方案决策")
        result = _run_execution(json.loads(row["private_json"]), plan, body, plan, state.get("measurements", {}), int(state.get("plan_version", 1)))
        public = _public_execution(result)
        _log_event(connection, lab_id, student["student_id"], "execution_previewed", {"request": body.model_dump(), "result": public})
        return {"mode": row["mode"], "preview": public}


@router.post("/api/stage05/labs/{lab_id}/execute")
def execute_plan(lab_id: str, request: Request, body: ExecutionRequest):
    student = _require_student(request)
    with _database(write=True) as connection:
        row = _read_lab(connection, lab_id, student["student_id"])
        private, state = json.loads(row["private_json"]), json.loads(row["state_json"])
        if state["plan"] is None:
            raise HTTPException(status_code=409, detail="先提交方案决策")
        state["execution"] = _run_execution(private, state["plan"], body, state["plan"], state.get("measurements", {}), int(state.get("plan_version", 1)))
        state["validation"] = state["analysis"] = None
        state["stage"] = 4
        state["completed_stages"] = [1, 2, 3]
        public = _public_execution(state["execution"])
        return _public_lab(connection, _save_state(connection, row, student["student_id"], state, "execution_run", {"request": body.model_dump(), "result": public}))


@router.post("/api/stage05/labs/{lab_id}/validate")
def validate_execution(lab_id: str, request: Request, body: ValidationRequest):
    student = _require_student(request)
    _unique(body.checks, "校验项")
    with _database(write=True) as connection:
        row = _read_lab(connection, lab_id, student["student_id"])
        private, state = json.loads(row["private_json"]), json.loads(row["state_json"])
        execution = state["execution"]
        if execution is None:
            raise HTTPException(status_code=409, detail="执行补偿方案后才能校验结果")
        results = []
        for check in body.checks:
            if check == "paired_ber":
                passed = execution["after"]["ber"] <= execution["before"]["ber"]
                values = {"before_ber": execution["before"]["ber"], "after_ber": execution["after"]["ber"], "errors": execution["after"]["n_errors"], "compared_bits": execution["after"]["n_bits"]}
            elif check == "residual_dc":
                passed, values = abs(execution["residual_dc_i"]) <= 0.12, {"residual_dc_i": execution["residual_dc_i"], "tolerance": 0.12, "unit": "接收端 I 路幅度"}
            elif check == "residual_frequency":
                passed, values = abs(execution["residual_frequency_fft"]) <= 0.004, {"residual_frequency": execution["residual_frequency_fft"], "tolerance": 0.004, "unit": "cycles/symbol"}
            elif check == "constellation_evm":
                passed, values = execution["constellation_evm_rms"] <= 0.45, {"evm_rms": execution["constellation_evm_rms"], "tolerance": 0.45, "unit": "归一化幅度"}
            else:
                replay = _complex_array(execution["private_corrected"])
                replay_metrics = _metrics(np.asarray(private["bits"], dtype=np.int8), replay)
                passed = execution["replay_matches"] and replay_metrics == execution["after"]
                values = {"deterministic_replay": bool(execution["replay_matches"]), "replay_digest": execution["replay_digest"], "metrics_match": replay_metrics == execution["after"]}
            results.append({"check": check, "passed": bool(passed), **values})
        state["validation"] = {"checks": body.checks, "results": results, "passed_count": sum(item["passed"] for item in results), "total_count": len(results)}
        state["analysis"] = None
        state["stage"] = 5
        state["completed_stages"] = [1, 2, 3, 4]
        return _public_lab(connection, _save_state(connection, row, student["student_id"], state, "result_validation_run", state["validation"]))


@router.post("/api/stage05/labs/{lab_id}/analysis")
def save_analysis(lab_id: str, request: Request, body: AnalysisRequest):
    student = _require_student(request)
    _unique(body.metric_refs, "指标引用")
    _unique(body.limitation_tags, "局限性标签")
    claim_keys = [claim.metric for claim in body.metric_claims]
    _unique(claim_keys, "数值指标引用")
    with _database(write=True) as connection:
        row = _read_lab(connection, lab_id, student["student_id"])
        state = json.loads(row["state_json"])
        if state["validation"] is None:
            raise HTTPException(status_code=409, detail="完成结果校验后才能保存综合分析")
        state["analysis"] = body.model_dump()
        state["completed_stages"] = sorted(set(state["completed_stages"] + [1, 2, 3, 4, 5]))
        state["stage"] = 5
        return _public_lab(connection, _save_state(connection, row, student["student_id"], state, "analysis_saved", state["analysis"]))


def _observed_outcome(execution: dict) -> str:
    before, after = execution["before"]["ber"], execution["after"]["ber"]
    return "improved" if after < before else "worsened" if after > before else "unchanged"


def _snapshot(connection: sqlite3.Connection, row: sqlite3.Row, private: dict, state: dict, score: dict) -> dict:
    events = connection.execute("SELECT action, payload_json, created_at FROM lab_events WHERE lab_id = ? ORDER BY event_id", (row["lab_id"],)).fetchall()
    return {"lab_id": row["lab_id"], "lab_code": row["lab_code"], "mode": row["mode"], "seed": private["seed"],
        "answer_key": {"scenario": private["scenario"], "dc_offset": private["dc_offset"], "epsilon": private["epsilon"]},
        "parameters": {"n_symbols": private["n_symbols"], "eb_n0_db": private["eb_n0_db"], "ber_theoretical": private["ber_theoretical"]},
        "initial_data": {"bits": private["bits"], "symbols": private["symbols"], "received_iq": private["received"], "paired_clean_iq": private["clean_reference"]},
        "initial_metrics": {"faulted": private["before"], "paired_clean": private["clean_reference_metrics"]},
        "observation": state["observation"], "measurements": state["measurements"],
        "initial_plan": state.get("initial_plan"), "plan_revisions": state.get("plan_revisions", []),
        "decision_plan": state["plan"],
        "execution": ({key: value for key, value in state["execution"].items() if key != "private_corrected"} if state["execution"] is not None else None),
        "validation": state["validation"], "analysis": state["analysis"], "score": score,
        "operation_log": [{"action": e["action"], "payload": json.loads(e["payload_json"]), "at": e["created_at"]} for e in events]}


@router.post("/api/stage05/labs/{lab_id}/submit")
def submit_lab(lab_id: str, request: Request):
    student = _require_student(request)
    with _database(write=True) as connection:
        row = _read_lab(connection, lab_id, student["student_id"])
        private, state = json.loads(row["private_json"]), json.loads(row["state_json"])
        if any(state[key] is None for key in ("observation", "plan", "execution", "validation", "analysis")):
            raise HTTPException(status_code=409, detail="五个阶段均须完成后才能提交")
        attempt = connection.execute("SELECT COUNT(*) AS n FROM submissions WHERE student_id = ? AND lab_id = ? AND mode = ?", (student["student_id"], lab_id, row["mode"])).fetchone()["n"]
        if row["mode"] == "assignment" and attempt >= ASSIGNMENT_SUBMISSIONS:
            raise HTTPException(status_code=409, detail="作业模式最多提交两次；本实验的提交次数已用完")
        score = calculate_scores(private, state, row["mode"])
        attempt_number, submitted_at, submission_id = int(attempt) + 1, _now(), str(uuid.uuid4())
        outcome = _observed_outcome(state["execution"])
        _log_event(connection, lab_id, student["student_id"], "submission_created", {"submission_id": submission_id, "attempt_number": attempt_number, "total_score": score["dimensions"]["total"], "mode": row["mode"]})
        connection.execute("""INSERT INTO submissions(submission_id, student_id, lab_id, lab_code, mode, attempt_number,
            total_score, dimension_scores_json, outcome, snapshot_json, submitted_at)
            VALUES(?, ?, ?, 'stage05', ?, ?, ?, ?, ?, ?, ?)""",
            (submission_id, student["student_id"], lab_id, row["mode"], attempt_number, score["dimensions"]["total"], _json(score), outcome, _json(_snapshot(connection, row, private, state, score)), submitted_at))
        best = connection.execute("SELECT MAX(total_score) FROM submissions WHERE student_id = ? AND lab_code = 'stage05' AND mode = ?", (student["student_id"], row["mode"])).fetchone()[0]
        public_criteria = dict(score["criteria"])
        if row["mode"] == "assignment":
            public_criteria.pop("ber_recovery_fraction", None)
        result = {"mode": row["mode"], "submission_id": submission_id, "attempt_number": attempt_number, "total_score": score["dimensions"]["total"],
            "machine_verifiable_total": score["dimensions"]["total"], "grade_status": "provisional_teacher_review", "final_confirmed_score": None,
            "dimension_scores": score["dimensions"], "scoring_criteria": public_criteria, "scoring_rationale": score["rationale"],
            "review": score["review"],
            "best_score": best, "submissions_remaining": max(0, ASSIGNMENT_SUBMISSIONS - attempt_number) if row["mode"] == "assignment" else None,
            "outcome": outcome, "submitted_at": submitted_at}
        if row["mode"] == "practice":
            result["practice_review"] = {"actual_fault": {"scenario": private["scenario"], "dc_offset": private["dc_offset"], "epsilon": private["epsilon"]},
                "paired_clean_metrics": private["clean_reference_metrics"], "coaching": "先用区段和测量证据区分基线偏移与相位旋转；联合故障应避免让残余 DC 污染频偏估计。所有 BER 均以本次同一组发送比特为分母。"}
        return result


@router.get("/api/student/grades")
def student_grades(request: Request):
    student = _require_student(request)
    with _database() as connection:
        rows = connection.execute("""SELECT submission_id, lab_id, lab_code, mode, attempt_number, total_score,
            dimension_scores_json, outcome, submitted_at FROM submissions WHERE student_id = ? ORDER BY submitted_at DESC""", (student["student_id"],)).fetchall()
        groups: dict[tuple[str, str, str], list[sqlite3.Row]] = {}
        for item in rows:
            key = (item["lab_code"], item["mode"], item["lab_id"] if item["mode"] == "practice" else "")
            groups.setdefault(key, []).append(item)
        records = []
        for item in rows:
            key = (item["lab_code"], item["mode"], item["lab_id"] if item["mode"] == "practice" else "")
            group = groups[key]
            records.append({"submission_id": item["submission_id"], "lab_id": item["lab_id"],
                "experiment_name": "复基带通信链路：多故障诊断与联合补偿", "mode": item["mode"],
                "attempt_number": item["attempt_number"], "attempt_count": len(group),
                "dimension_scores": json.loads(item["dimension_scores_json"])["dimensions"],
                "total_score": float(item["total_score"]), "machine_verifiable_total": float(item["total_score"]),
                "grade_status": "provisional_teacher_review", "final_confirmed_score": None,
                "best_score": max(float(x["total_score"]) for x in group),
                "outcome": item["outcome"], "submitted_at": item["submitted_at"]})
        return {"student": _student_view(student), "records": records}


def _student_score_projection(score: dict, mode: str) -> dict:
    projected = dict(score)
    if isinstance(projected.get("criteria"), dict):
        projected["criteria"] = dict(projected["criteria"])
        if mode == "assignment":
            projected["criteria"].pop("ber_recovery_fraction", None)
    return projected


def _assignment_snapshot_for_student(snapshot: dict) -> dict:
    """Explicit history allow-list; never serialize the private assignment ledger."""
    allowed = ("lab_id", "lab_code", "mode", "parameters", "initial_metrics", "observation", "measurements",
               "decision_plan", "initial_plan", "plan_revisions", "execution", "validation", "analysis", "score", "operation_log")
    result = {key: snapshot[key] for key in allowed if key in snapshot}
    if isinstance(result.get("parameters"), dict):
        result["parameters"] = {key: result["parameters"][key] for key in ("n_symbols", "eb_n0_db") if key in result["parameters"]}
    if isinstance(result.get("initial_metrics"), dict):
        result["initial_metrics"] = {key: result["initial_metrics"][key] for key in ("faulted",) if key in result["initial_metrics"]}
    if isinstance(result.get("execution"), dict):
        result["execution"] = _public_execution(result["execution"])
    if isinstance(result.get("score"), dict):
        result["score"] = _student_score_projection(result["score"], "assignment")
    return result


def _student_safe_operation_log(events: list[dict]) -> list[dict]:
    safe = []
    for event in events:
        payload = event.get("payload")
        if event.get("action") == "lab_started" and isinstance(payload, dict):
            payload = {key: value for key, value in payload.items() if key != "seed"}
        safe.append({**event, "payload": payload})
    return safe


@router.get("/api/student/grades/{submission_id}")
def student_grade_detail(submission_id: str, request: Request):
    student = _require_student(request)
    with _database() as connection:
        row = connection.execute("SELECT * FROM submissions WHERE submission_id = ? AND student_id = ?", (submission_id, student["student_id"])).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="成绩记录不存在")
        snapshot = json.loads(row["snapshot_json"])
        practice_answer = snapshot.get("answer_key")
        practice_clean_metrics = snapshot.get("initial_metrics", {}).get("paired_clean")
        snapshot.pop("answer_key", None)
        snapshot.pop("seed", None)
        if isinstance(snapshot.get("execution"), dict):
            snapshot["execution"].pop("private_corrected", None)
        if row["mode"] == "assignment":
            snapshot = _assignment_snapshot_for_student(snapshot)
        snapshot["operation_log"] = _student_safe_operation_log(snapshot["operation_log"])
        result = {"submission_id": row["submission_id"], "experiment_name": "复基带通信链路：多故障诊断与联合补偿",
            "mode": row["mode"], "attempt_number": row["attempt_number"],
            "attempt_count": connection.execute("SELECT COUNT(*) FROM submissions WHERE student_id = ? AND lab_id = ? AND mode = ?", (student["student_id"], row["lab_id"], row["mode"])).fetchone()[0],
            "total_score": row["total_score"], "machine_verifiable_total": _student_score_projection(json.loads(row["dimension_scores_json"]), row["mode"])["dimensions"]["total"],
            "grade_status": "provisional_teacher_review", "final_confirmed_score": None,
            "dimension_scores": _student_score_projection(json.loads(row["dimension_scores_json"]), row["mode"]),
            "outcome": row["outcome"], "submitted_at": row["submitted_at"], "snapshot": snapshot, "operation_log": snapshot["operation_log"]}
        if row["mode"] == "practice":
            result["practice_review"] = {"actual_fault": practice_answer,
                "paired_clean_metrics": practice_clean_metrics,
                "coaching": "比较区段均值与相位斜率证据，再只针对已识别的故障配置估计器和补偿步骤。配对 BER 使用同一发送比特帧；有限帧、AWGN 与估计偏差仍需在不同样本上复核。"}
        snapshot.pop("answer_key", None)
        return result

