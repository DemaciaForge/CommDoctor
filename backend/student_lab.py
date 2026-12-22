"""Persistent student workbench for the Stage05 multi-fault communications lab."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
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
from pydantic import BaseModel, ConfigDict, Field, field_validator

from frequency_offset import compensate_bpsk_frequency_offset, estimate_bpsk_frequency_offset
from multi_fault import DC_MAGNITUDE, FAULT_SCENARIOS, FREQUENCY_MAGNITUDE, calculate_bpsk_ber, simulate_multi_fault
from assignment_evidence import AssignmentPublicEvidence, is_forbidden_assignment_key
from assignment_scoring import AssignmentPolicyPending, score_assignment

router = APIRouter(tags=["student-lab"])
SESSION_COOKIE = "commdoctor_student_session"
SESSION_DAYS = 14
ASSIGNMENT_SUBMISSIONS = 2
N_SYMBOLS = 4096
EB_N0_DB = 8.0
REGION_COUNT = 8
REGION_SIZE = N_SYMBOLS // REGION_COUNT
PASSWORD_ITERATIONS = 240_000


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


class TeacherBootstrapRequest(StrictModel):
    teacher_id: str = Field(min_length=3, max_length=32)
    display_name: str = Field(min_length=1, max_length=48)
    password: str = Field(min_length=10, max_length=128)
    bootstrap_token: str = Field(min_length=1, max_length=256)


class TeacherLoginRequest(StrictModel):
    teacher_id: str = Field(min_length=3, max_length=32)
    password: str = Field(min_length=1, max_length=128)


class TeacherReviewRequest(StrictModel):
    status: Literal["APPROVED", "RETURNED"]
    comment: str = Field(min_length=10, max_length=2000)
    expected_revision: int = Field(ge=0)
    idempotency_key: str = Field(min_length=8, max_length=128)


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
    risk_acknowledgements: list[Literal["finite_sample", "estimator_bias", "uncompensated_fault", "frequency_aliasing"]] = Field(max_length=4)
    rationale: str = Field(min_length=20, max_length=2000)


class ExecutionRequest(StrictModel):
    actions: list[Literal["remove_dc", "derotate"]] = Field(max_length=2)
    dc_gain: float = Field(ge=0.0, le=1.5)
    frequency_gain: float = Field(ge=0.0, le=1.5)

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
        CREATE TABLE IF NOT EXISTS teacher_accounts (
            teacher_id TEXT PRIMARY KEY, display_name TEXT NOT NULL, password_salt TEXT NOT NULL,
            password_hash TEXT NOT NULL, scope_lab_code TEXT NOT NULL DEFAULT 'stage05', active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS teacher_sessions (
            token_hash TEXT PRIMARY KEY, teacher_id TEXT NOT NULL REFERENCES teacher_accounts(teacher_id) ON DELETE CASCADE,
            expires_at INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS review_records (
            submission_id TEXT PRIMARY KEY REFERENCES submissions(submission_id) ON DELETE CASCADE,
            status TEXT NOT NULL CHECK(status IN ('WAITING','APPROVED','RETURNED')),
            revision INTEGER NOT NULL DEFAULT 0, teacher_id TEXT REFERENCES teacher_accounts(teacher_id),
            reviewed_at TEXT, comment TEXT, last_request_id TEXT, updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS review_events (
            review_event_id INTEGER PRIMARY KEY AUTOINCREMENT,
            submission_id TEXT NOT NULL REFERENCES submissions(submission_id) ON DELETE CASCADE,
            teacher_id TEXT NOT NULL REFERENCES teacher_accounts(teacher_id), from_status TEXT NOT NULL,
            to_status TEXT NOT NULL, revision INTEGER NOT NULL, comment TEXT NOT NULL,
            request_id TEXT NOT NULL UNIQUE, created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS review_records_status_idx ON review_records(status, updated_at);
        CREATE INDEX IF NOT EXISTS review_events_submission_idx ON review_events(submission_id, revision);
    """)
    connection.execute("INSERT OR IGNORE INTO app_meta(key, value) VALUES('assignment_seed_secret', ?)", (secrets.token_hex(32),))
    connection.execute("""INSERT OR IGNORE INTO review_records(submission_id, status, revision, updated_at)
        SELECT submission_id, 'WAITING', 0, submitted_at FROM submissions WHERE mode = 'practice'""")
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


def _new_teacher_session(connection: sqlite3.Connection, teacher_id: str, request: Request, response: Response) -> None:
    token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(token.encode("ascii")).hexdigest()
    connection.execute("INSERT INTO teacher_sessions(token_hash, teacher_id, expires_at) VALUES(?, ?, ?)",
        (token_hash, teacher_id, int(time.time()) + SESSION_DAYS * 24 * 60 * 60))
    response.set_cookie("commdoctor_teacher_session", token, max_age=SESSION_DAYS * 24 * 60 * 60,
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


def _teacher_for_request(request: Request) -> sqlite3.Row | None:
    token = request.cookies.get("commdoctor_teacher_session")
    if not token:
        return None
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    with _database() as connection:
        return connection.execute("""SELECT teacher_id, display_name, scope_lab_code
            FROM teacher_sessions JOIN teacher_accounts USING(teacher_id)
            WHERE token_hash = ? AND expires_at > ? AND active = 1""",
            (token_hash, int(time.time()))).fetchone()


def _require_teacher(request: Request) -> sqlite3.Row:
    teacher = _teacher_for_request(request)
    if teacher is None:
        raise HTTPException(status_code=401, detail="请先登录教师账号")
    return teacher


def _student_view(student: sqlite3.Row) -> dict:
    return {"student_id": student["student_id"], "display_name": student["display_name"], "created_at": student["created_at"]}


def _log_event(connection: sqlite3.Connection, lab_id: str, student_id: str, action: str, payload: object) -> None:
    connection.execute("INSERT INTO lab_events(lab_id, actor_id, action, payload_json, created_at) VALUES(?, ?, ?, ?, ?)",
        (lab_id, student_id, action, _json(payload), _now()))


def _read_lab(connection: sqlite3.Connection, lab_id: str, student_id: str) -> sqlite3.Row:
    metadata = connection.execute("SELECT mode FROM lab_runs WHERE lab_id = ? AND student_id = ? AND lab_code = 'stage05'",
        (lab_id, student_id)).fetchone()
    if metadata is None:
        raise HTTPException(status_code=404, detail="实验不存在或不属于当前学生")
    if metadata["mode"] == "assignment":
        return connection.execute("""SELECT lab_id, student_id, lab_code, mode, 'withheld' AS seed,
            'withheld' AS scenario,
            json_object('n_symbols', json_extract(private_json, '$.n_symbols'),
                'eb_n0_db', json_extract(private_json, '$.eb_n0_db'),
                'bits', json_extract(private_json, '$.bits'),
                'symbols', json_extract(private_json, '$.symbols'),
                'received', json_extract(private_json, '$.received'),
                'before', json_extract(private_json, '$.before')) AS private_json,
            state_json, created_at, updated_at FROM lab_runs
            WHERE lab_id = ? AND student_id = ? AND lab_code = 'stage05'""",
            (lab_id, student_id)).fetchone()
    return connection.execute("SELECT * FROM lab_runs WHERE lab_id = ? AND student_id = ? AND lab_code = 'stage05'",
        (lab_id, student_id)).fetchone()


def _read_assignment_submission_row(connection: sqlite3.Connection, lab_id: str, student_id: str) -> sqlite3.Row:
    """Read only assignment metadata and student state for the scoring gate."""
    row = connection.execute("""SELECT lab_id, student_id, lab_code, mode, state_json, updated_at
        FROM lab_runs WHERE lab_id = ? AND student_id = ? AND lab_code = 'stage05'""",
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


def _simulate(seed: int, scenario: str, dc_offset: float, epsilon: float, *, include_practice_reference: bool = True) -> dict:
    experiment = simulate_multi_fault(seed=seed, scenario=scenario, dc_offset=dc_offset, epsilon=epsilon,
        n_symbols=N_SYMBOLS, eb_n0_db=EB_N0_DB)
    bits = np.asarray(experiment["bits"], dtype=np.int8)
    symbols = np.asarray(experiment["symbols"], dtype=np.float64)
    noise = np.asarray(experiment["noise"], dtype=np.complex128)
    received = np.asarray(experiment["received"], dtype=np.complex128)
    result = {"n_symbols": N_SYMBOLS, "eb_n0_db": EB_N0_DB, "bits": bits.tolist(), "symbols": symbols.tolist(),
        "received": _complex_pairs(received), "before": _metrics(bits, received)}
    if include_practice_reference:
        clean = symbols.astype(np.complex128) + noise
        result.update({"seed": str(seed), "scenario": scenario, "dc_offset": float(dc_offset), "epsilon": float(epsilon),
            "clean_reference": _complex_pairs(clean), "clean_reference_metrics": _metrics(bits, clean),
            "ber_theoretical": float(experiment["ber_theoretical"])})
    return result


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
    private = _simulate(seed, scenario, dc_offset, epsilon, include_practice_reference=mode == "practice")
    stored_seed = str(seed) if mode == "practice" else "withheld"
    stored_scenario = scenario if mode == "practice" else "withheld"
    lab_id, timestamp = str(uuid.uuid4()), _now()
    initial_state = {"stage": 1, "completed_stages": [], "measurements": {}, "observation": None,
        "plan": None, "execution": None, "validation": None, "analysis": None}
    if mode == "practice":
        _versioned_state(initial_state)
    connection.execute("""INSERT INTO lab_runs(lab_id, student_id, lab_code, mode, seed, scenario, private_json,
        state_json, created_at, updated_at) VALUES(?, ?, 'stage05', ?, ?, ?, ?, ?, ?, ?)""",
        (lab_id, student_id, mode, stored_seed, stored_scenario, _json(private), _json(initial_state), timestamp, timestamp))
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


def _recover_practice(db, row, state):
    """Recover old decisions from ordered events only within the current write transaction."""
    if row["mode"] != "practice":
        return
    lid = row["lab_id"]
    if db.execute("SELECT 1 FROM submissions WHERE lab_id=?", (lid,)).fetchone():
        raise HTTPException(409, "已提交，请在成绩页查看或重新练习")
    if "plan_versions" in state:
        return
    _versioned_state(state)
    measurements = {}
    observation = plan = execution = None
    try:
        for event in db.execute("SELECT action,payload_json FROM lab_events WHERE lab_id=? ORDER BY event_id", (lid,)):
            key, value = event[0], json.loads(event[1])
            if key == "measurement_collected":
                measurements.update(value["outputs"])
                observation = plan = execution = None
                state["observation_version"] = state["plan_version"] = None
            elif key == "observation_saved":
                observation, plan, execution = value, None, None
                state["plan_version"] = None
                v = len(state["observation_versions"]) + 1
                state["observation_version"] = v
                state["observation_versions"].append(dict(version=v, observation=value, measurements=measurements.copy()))
            elif key == "decision_plan_saved":
                if not observation or not set(value["evidence_refs"]) <= set(measurements) | {"initial_ber", "region_table"}:
                    raise ValueError
                plan, execution = value, None
                v = len(state["plan_versions"]) + 1
                state["plan_version"] = v
                state["plan_versions"].append(dict(version=v, observation_version=state["observation_version"], plan=value))
            elif key == "execution_run":
                if not plan:
                    raise ValueError
                execution = value["result"]
        if (measurements, observation, plan, execution) != tuple(state[k] for k in ("measurements","observation","plan","execution")):
            raise ValueError
        if execution:
            _bind(state)
    except (KeyError, TypeError, ValueError, AttributeError):
        raise HTTPException(409, "无法唯一还原执行版本，请重新练习") from None


def _bind(state):
    state["execution_binding"] = {k: state[k] for k in (
        "observation_version", "plan_version", "measurements", "observation", "plan", "execution")}


def _bound_inputs(state):
    binding = state.get("execution_binding")
    if not binding or not binding.get("plan_version") or not binding.get("observation_version"):
        raise HTTPException(409, "无法唯一还原执行版本，请重新练习")
    return {**state, **{k: binding[k] for k in ("plan","observation","execution","measurements")}}


def _practice_frozen(state: dict) -> bool:
    return state.get("execution") is not None or state.get("execution_binding") is not None

def _versioned_state(state: dict) -> dict:
    state.setdefault("observation_versions", [])
    state.setdefault("plan_versions", [])
    state.setdefault("observation_version", None)
    state.setdefault("plan_version", None)
    state.setdefault("execution_binding", None)
    return state

def _verify_practice_run(db, lab_id, state):
    """Match the frozen result to the unique committed run in event order."""
    binding = state["execution_binding"]
    versions = {"plan_version": 0, "observation_version": 0}
    run = None
    plan = observation = None
    measurements = {}
    for action, payload in db.execute(
        "SELECT action, payload_json FROM lab_events WHERE lab_id=? ORDER BY event_id", (lab_id,)
    ):
        if action not in ("measurement_collected", "observation_saved", "decision_plan_saved", "execution_run"):
            continue
        if run is not None:
            return False
        value = json.loads(payload)
        if action == "measurement_collected":
            measurements.update(value["outputs"])
            observation = plan = None
        elif action == "observation_saved":
            versions["observation_version"] += 1
            observation, plan = value, None
        elif action == "decision_plan_saved":
            versions["plan_version"] += 1
            plan = value
        else:
            run = value
    # P1-02 events lack explicit versions. Require the ordered history to agree.
    if not run or not plan or not observation or run.get("result") != binding["execution"]:
        return False
    if any(k in run for k in versions) and any(run.get(k) != v for k, v in versions.items()):
        return False
    return (all(state[k] == binding[k] == v for k, v in versions.items())
            and binding["plan"] == plan and binding["observation"] == observation
            and binding["measurements"] == measurements
            and run.get("request") == {k: binding["execution"][k] for k in ("actions", "dc_gain", "frequency_gain")})


def _practice_order(private, inputs, required):
    execution = inputs.get("execution") or {}
    steps = execution.get("steps")
    if not isinstance(steps, list) or execution.get("replay_matches") is not True:
        return 0.0
    if any(not isinstance(step, dict) or not isinstance(step.get("parameters"), dict) for step in steps):
        return 0.0
    sequence = [step.get("operation") for step in steps]
    if sequence != execution.get("actions") or len(sequence) != len(required) or set(sequence) != required:
        return 0.0
    # Reject nominal nonzero gains that leave every sample unchanged.
    frame = _complex_array(private["received"])
    for step in steps:
        params = step["parameters"]
        if step["operation"] == "remove_dc":
            updated = frame - params["applied_offset"]
        else:
            updated = compensate_bpsk_frequency_offset(frame, params["applied_epsilon"])
        scale = max(float(np.max(np.abs(frame))), 1.0)
        material_floor = np.finfo(np.float64).eps * scale * 16
        movement = float(np.max(np.abs(updated - frame)))
        if movement <= material_floor:
            return 0.0
        frame = updated
    if hashlib.sha256(np.ascontiguousarray(frame).view(np.uint8)).hexdigest() != execution["replay_digest"]:
        return 0.0
    if sequence == ["derotate", "remove_dc"]:
        # DC subtraction and time-varying rotation do not generally commute.
        # Compare the complete complex frame, never a coincidental BER tie.
        try:
            canonical = _run_execution(private, inputs["plan"], ExecutionRequest(
                actions=["remove_dc", "derotate"], dc_gain=execution["dc_gain"],
                frequency_gain=execution["frequency_gain"]))
        except (HTTPException, ValueError):
            # An out-of-range reference run cannot prove equivalence.
            return 2.5
        if canonical["replay_digest"] != execution["replay_digest"]:
            return 2.5
    return 10.0


def _calculate_practice_scores(private: dict, state: dict) -> dict:
    """Preserve Practice's reference-based review rubric on the isolated Practice path."""
    faults = {"dc_offset", "frequency_offset"} if private["scenario"] == "both" else ({private["scenario"]} if private["scenario"] != "none" else set())
    expected_marks = {(region, fault) for region in range(REGION_COUNT) for fault in faults}
    inputs = state.get("execution_binding") or state
    observation, plan = inputs.get("observation") or {}, inputs.get("plan") or {}
    marks = {(int(mark["region_id"]), mark["fault_type"]) for mark in observation.get("marks", [])}
    mark_f1 = _score_f1(expected_marks, marks)
    fault_f1 = _score_f1(faults, set(plan.get("diagnosed_faults", [])))
    diagnosis = 30.0 * (0.65 * mark_f1 + 0.35 * fault_f1)

    actions = set(plan.get("actions", []))
    expected_actions = ({"remove_dc"} if "dc_offset" in faults else set()) | ({"derotate"} if "frequency_offset" in faults else set())
    action_f1 = _score_f1(expected_actions, actions)
    estimator_values = []
    if "dc_offset" in faults:
        estimator_values.append({"mean": 1.0, "trimmed_mean": 0.78, "median": 0.58}[plan.get("dc_estimator", "mean")])
    if "frequency_offset" in faults:
        estimator_values.append({"fft": 1.0, "phase_slope": 0.82}[plan.get("frequency_estimator", "fft")])
    estimator_quality = sum(estimator_values) / len(estimator_values) if estimator_values else 1.0
    evidence_coverage = min(len(set(plan.get("evidence_refs", []))) / 3.0, 1.0)
    risk_coverage = min(len(set(plan.get("risk_acknowledgements", []))) / 2.0, 1.0)
    rationale_coverage = min(len(plan.get("rationale", "")) / 120.0, 1.0)
    decision = 15.0 * action_f1 + 5.0 * estimator_quality + 5.0 * (0.45 * rationale_coverage + 0.30 * evidence_coverage + 0.25 * risk_coverage)

    execution = state.get("execution") or {}
    order = _practice_order(private, inputs, expected_actions)

    before = execution.get("before", private["before"])
    after = execution.get("after", before)
    clean_ber, before_ber, after_ber = private["clean_reference_metrics"]["ber"], before["ber"], after["ber"]
    ber_floor = 1.0 / max(1, private["n_symbols"])
    if faults:
        headroom = max(before_ber - clean_ber, ber_floor)
        ber_quality = max(0.0, min(1.0, (before_ber - after_ber) / headroom))
        # A frame already at its paired clean BER has no recoverable BER headroom.
        # Its result quality follows the measured residual and EVM terms instead
        # of turning a zero denominator into an automatic full result score.
        if before_ber <= clean_ber:
            ber_quality = max(0.0, min(1.0, 1.0 - max(0.0, after_ber - before_ber) / max(0.02, clean_ber + ber_floor)))
    else:
        ber_quality = max(0.0, min(1.0, 1.0 - max(0.0, after_ber - clean_ber) / max(0.02, clean_ber + ber_floor)))
    dc_residual = abs(float(execution.get("residual_dc_i", 0.0)))
    freq_residual = abs(float(execution.get("residual_frequency_fft", 0.0)))
    dc_quality = max(0.0, 1.0 - dc_residual / (DC_MAGNITUDE if "dc_offset" in faults else 0.15))
    freq_quality = max(0.0, 1.0 - freq_residual / (FREQUENCY_MAGNITUDE if "frequency_offset" in faults else 0.01))
    evm_quality = max(0.0, 1.0 - float(execution.get("constellation_evm_rms", 1.0)) / 0.55)
    check_results = (state.get("validation") or {}).get("results", [])
    required_checks = {"paired_ber", "residual_dc", "residual_frequency", "constellation_evm", "replay_consistency"}
    # Each distinct check contributes coverage and evidence independently.
    checks = {}
    for item in check_results:
        key = item.get("check")
        if key in required_checks:
            checks[key] = checks.get(key, True) and item.get("passed") is True
    validation_quality = (len(checks) + sum(checks.values())) / (2 * len(required_checks))
    result_quality = 12.0 * ber_quality + 4.0 * dc_quality + 4.0 * freq_quality + 3.0 * evm_quality + 2.0 * validation_quality

    analysis = state.get("analysis") or {}
    fields = ("finding_summary", "quality_analysis", "resolution_analysis", "tradeoff_analysis", "residual_analysis", "conclusion")
    paragraphs = {"".join(c for c in analysis.get(key, "").casefold() if c.isalnum()) for key in fields}
    substantive = sum(len(text) >= 20 and len(set(text)) >= 6 for text in paragraphs)
    completeness = substantive / len(fields)
    available = {"before_ber", "after_ber", "residual_dc", "residual_frequency", "constellation_evm"}
    cited = set(analysis.get("metric_refs", [])) & available
    citation = min(len(cited) / 3.0, 1.0)
    actual_outcome = "improved" if after_ber < before_ber else "worsened" if after_ber > before_ber else "unchanged"
    conclusion_accuracy = float(analysis.get("quality_change") == actual_outcome)
    limitation_coverage = min(len(set(analysis.get("limitation_tags", [])) & {"finite_sample", "awgn", "estimation_bias", "aliasing"}) / 2.0, 1.0)
    analysis_score = 6.0 * completeness + 2.0 * citation + conclusion_accuracy + limitation_coverage
    dimensions = {
        "problem_diagnosis": round(max(0.0, min(30.0, diagnosis)), 2),
        "solution_decision": round(max(0.0, min(25.0, decision)), 2),
        "operation_order": round(max(0.0, min(10.0, order)), 2),
        "result_quality": round(max(0.0, min(25.0, result_quality)), 2),
        "analysis_conclusion": round(max(0.0, min(10.0, analysis_score)), 2),
    }
    dimensions["total"] = round(sum(dimensions.values()), 2)
    explanation = (f"独立有效段落 {substantive}/6，指标引用 {2*citation:.2f}/2，"
                   f"误码率趋势 {conclusion_accuracy:.0f}/1，局限说明 {limitation_coverage:.2f}/1。"
                   f"实测 BER 从 {before_ber:.6g} 变为 {after_ber:.6g}。"
                   "每段至少 20 个字母、数字或汉字，至少 6 种字符，重复段落只计一次。")
    return {"dimensions": dimensions, "teacher_review_status": "NOT_REVIEWED", "criteria": {
        "diagnosis_mark_f1": round(mark_f1, 4), "fault_selection_f1": round(fault_f1, 4),
        "strategy_action_f1": round(action_f1, 4), "estimator_quality": round(estimator_quality, 4),
        "ber_recovery_fraction": round(ber_quality, 4), "residual_dc_quality": round(dc_quality, 4),
        "residual_frequency_quality": round(freq_quality, 4), "evm_quality": round(evm_quality, 4),
        "validation_quality": round(validation_quality, 4), "analysis_completeness": round(completeness, 4),
        "analysis_metric_coverage": round(citation, 4), "analysis_outcome_accuracy": round(conclusion_accuracy, 4),
        "analysis_limitations_coverage": round(limitation_coverage, 4)}, "rationale": {
        "problem_diagnosis": "按 8 个实测信号区段的故障标记 F1 与最终故障组合 F1 计算，允许漏检和误报获得部分分。",
        "solution_decision": "比较真实故障所需补偿与计划操作，结合估计器适用性、证据引用、理由完整度和风险确认。",
        "operation_order": "按正式执行步骤计分。无故障应空执行；漏做、多做或零补偿为零分。联合故障先去 DC 再补频偏，反序仅在同帧回放等效时得满分。",
        "result_quality": "根据同一数据帧的实际 BER 恢复率、残留 DC、残留频偏、星座 EVM 与所选校验结果计算。",
        "analysis_conclusion": explanation}}


def _run_execution(private: dict, plan: dict, body: ExecutionRequest) -> dict:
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
    evm = float(np.sqrt(np.mean(np.abs(corrected - symbols) ** 2)))
    residual_dc = float(np.mean(corrected.real))
    residual_fft, residual_slope = _frequency_estimate(corrected, "fft"), _phase_slope_estimate(corrected)
    replay = received.copy()
    for operation in actions:
        replay = replay - body.dc_gain * dc_hat if operation == "remove_dc" else compensate_bpsk_frequency_offset(replay, body.frequency_gain * epsilon_hat)
    return {"actions": actions, "dc_estimator": plan["dc_estimator"], "frequency_estimator": plan["frequency_estimator"],
        "dc_hat": dc_hat, "epsilon_hat": epsilon_hat, "dc_gain": float(body.dc_gain), "frequency_gain": float(body.frequency_gain),
        "before": before, "after": after,
        "residual_dc_i": residual_dc, "residual_frequency_fft": residual_fft, "residual_frequency_slope": residual_slope,
        "constellation_evm_rms": evm, "replay_digest": hashlib.sha256(np.ascontiguousarray(replay).view(np.uint8)).hexdigest(),
        "replay_matches": bool(np.array_equal(replay, corrected)), "steps": steps,
        "samples": {"i": corrected.real[::16].astype(float).tolist(), "q": corrected.imag[::16].astype(float).tolist()}}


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
    best = None
    return {"lab_id": row["lab_id"], "lab_code": row["lab_code"], "mode": row["mode"],
        "title": "复基带通信链路：多故障诊断与联合补偿",
        "background": "接收端质量突然下降。监测帧来自 BPSK 复基带链路，噪声水平与发送序列在本帧内固定；接收端可能存在 I 路直流偏置、载波频偏、两者叠加或无明显故障。",
        "objective": "从同一帧 I/Q 样本中定位异常证据，自主选择诊断与补偿方法，比较不同操作顺序的实际影响，并用可复核指标形成结论。",
        "requirements": ["至少完成一次真实测量并标记信号区段", "提交故障组合、方案理由与风险判断", "配置估计器、补偿操作顺序和参数", "运行至少两项结果校验并提交六项实验分析"],
        "stage": state["stage"], "completed_stages": state["completed_stages"], "n_symbols": private["n_symbols"], "eb_n0_db": private["eb_n0_db"],
        "before": private["before"],
        "signal": {"i": [float(v) for v in received.real], "q": [float(v) for v in received.imag],
            "constellation": [{"i": float(v.real), "q": float(v.imag)} for v in received[::16]]},
        "regions": regions, "measurements": state["measurements"], "observation": state["observation"], "plan": state["plan"],
        "execution": ({k: v for k, v in state["execution"].items() if k != "private_corrected"} if state["execution"] is not None else None),
        "validation": state["validation"], "analysis": state["analysis"],
        "submission_count": submissions,
        **({"observation_version": state.get("observation_version"), "plan_version": state.get("plan_version"),
            "observation_versions": [{"version": x["version"]} for x in state.get("observation_versions", [])],
            "plan_versions": [{"version": x["version"], "observation_version": x.get("observation_version")} for x in state.get("plan_versions", [])],
            "execution_binding": ({k: state["execution_binding"].get(k) for k in ("observation_version", "plan_version")} if state.get("execution_binding") else None)} if row["mode"] == "practice" else {}),
        "submissions_remaining": max(0, ASSIGNMENT_SUBMISSIONS - submissions) if row["mode"] == "assignment" else None,
        "best_assignment_score": best, "seed": private["seed"] if row["mode"] == "practice" else None, "saved_at": row["updated_at"]}


def _save_state(connection: sqlite3.Connection, row: sqlite3.Row, student_id: str, state: dict, action: str, payload: object) -> sqlite3.Row:
    connection.execute("UPDATE lab_runs SET state_json = ?, updated_at = ? WHERE lab_id = ? AND student_id = ?", (_json(state), _now(), row["lab_id"], student_id))
    _log_event(connection, row["lab_id"], student_id, action, payload)
    return _read_lab(connection, row["lab_id"], student_id)


def _unique(values: list[str], field_name: str) -> list[str]:
    if len(values) != len(set(values)):
        raise HTTPException(status_code=422, detail=f"{field_name} 中存在重复选项")
    return values


def _review_public(row: sqlite3.Row) -> dict:
    return {"submission_id": row["submission_id"], "status": row["status"],
        "revision": row["revision"], "reviewed_at": row["reviewed_at"],
        "updated_at": row["updated_at"]}


def _review_teacher(row: sqlite3.Row) -> dict:
    return {**_review_public(row), "teacher_id": row["teacher_id"], "comment": row["comment"]}


def _teacher_submission_detail(connection: sqlite3.Connection, submission_id: str, teacher: sqlite3.Row) -> dict:
    row = connection.execute("""SELECT s.submission_id, s.student_id, st.display_name, s.lab_id, s.mode,
        s.attempt_number, s.total_score, s.dimension_scores_json, s.outcome, s.snapshot_json, s.submitted_at,
        r.status, r.revision, r.teacher_id, r.reviewed_at, r.comment, r.updated_at
        FROM submissions s JOIN students st ON st.student_id=s.student_id
        LEFT JOIN review_records r ON r.submission_id=s.submission_id
        WHERE s.submission_id=? AND s.mode='practice' AND s.lab_code=?""",
        (submission_id, teacher["scope_lab_code"])).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="提交不存在或不在教师授权范围")
    snapshot = json.loads(row["snapshot_json"])
    snapshot.pop("answer_key", None)
    snapshot.pop("seed", None)
    snapshot["operation_log"] = _student_safe_operation_log(snapshot.get("operation_log", []))
    events = connection.execute("""SELECT teacher_id,from_status,to_status,revision,comment,created_at
        FROM review_events WHERE submission_id=? ORDER BY revision""", (submission_id,)).fetchall()
    return {"submission_id": row["submission_id"], "student": {"student_id": row["student_id"], "display_name": row["display_name"]},
        "lab_id": row["lab_id"], "mode": row["mode"], "attempt_number": row["attempt_number"],
        "total_score": row["total_score"], "dimension_scores": json.loads(row["dimension_scores_json"]),
        "outcome": row["outcome"], "submitted_at": row["submitted_at"], "snapshot": snapshot,
        "review": _review_teacher(row), "review_events": [dict(event) for event in events]}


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


@router.post("/api/teacher/bootstrap")
def bootstrap_teacher(request: Request, response: Response, body: TeacherBootstrapRequest):
    configured = os.environ.get("COMMDOC_TEACHER_BOOTSTRAP_TOKEN")
    if not configured or not hmac.compare_digest(body.bootstrap_token, configured):
        raise HTTPException(status_code=403, detail="教师账号初始化凭据无效")
    teacher_id = body.teacher_id.strip().casefold()
    with _database(write=True) as connection:
        if connection.execute("SELECT 1 FROM teacher_accounts WHERE teacher_id=?", (teacher_id,)).fetchone():
            raise HTTPException(status_code=409, detail="教师账号已存在")
        salt = secrets.token_bytes(16)
        connection.execute("""INSERT INTO teacher_accounts(teacher_id,display_name,password_salt,password_hash,scope_lab_code,created_at)
            VALUES(?,?,?,?, 'stage05',?)""", (teacher_id, body.display_name.strip(), salt.hex(), _password_hash(body.password, salt), _now()))
        _new_teacher_session(connection, teacher_id, request, response)
        row = connection.execute("SELECT teacher_id,display_name,scope_lab_code FROM teacher_accounts WHERE teacher_id=?", (teacher_id,)).fetchone()
        return {"teacher": dict(row)}


@router.post("/api/teacher/login")
def login_teacher(request: Request, response: Response, body: TeacherLoginRequest):
    teacher_id = body.teacher_id.strip().casefold()
    with _database(write=True) as connection:
        row = connection.execute("SELECT * FROM teacher_accounts WHERE teacher_id=? AND active=1", (teacher_id,)).fetchone()
        valid = row is not None and hmac.compare_digest(_password_hash(body.password, bytes.fromhex(row["password_salt"])), row["password_hash"])
        if not valid:
            raise HTTPException(status_code=401, detail="教师账号或密码不正确")
        _new_teacher_session(connection, teacher_id, request, response)
        return {"teacher": {"teacher_id": row["teacher_id"], "display_name": row["display_name"], "scope_lab_code": row["scope_lab_code"]}}


@router.get("/api/teacher/me")
def teacher_me(request: Request):
    teacher = _require_teacher(request)
    return {"teacher": {"teacher_id": teacher["teacher_id"], "display_name": teacher["display_name"], "scope_lab_code": teacher["scope_lab_code"]}}


@router.post("/api/teacher/logout")
def logout_teacher(request: Request, response: Response):
    token = request.cookies.get("commdoctor_teacher_session")
    if token:
        with _database(write=True) as connection:
            connection.execute("DELETE FROM teacher_sessions WHERE token_hash=?", (hashlib.sha256(token.encode("utf8")).hexdigest(),))
    response.delete_cookie("commdoctor_teacher_session", path="/")
    return {"status": "logged_out"}


@router.get("/api/teacher/reviews")
def teacher_reviews(request: Request, status: Literal["WAITING", "APPROVED", "RETURNED"] | None = None):
    teacher = _require_teacher(request)
    with _database() as connection:
        query = """SELECT s.submission_id,s.student_id,st.display_name,s.lab_id,s.total_score,s.submitted_at,
            COALESCE(r.status,'WAITING') AS status,COALESCE(r.revision,0) AS revision,r.reviewed_at,r.updated_at
            FROM submissions s JOIN students st ON st.student_id=s.student_id LEFT JOIN review_records r ON r.submission_id=s.submission_id
            WHERE s.mode='practice' AND s.lab_code=?"""
        args: list[object] = [teacher["scope_lab_code"]]
        if status:
            query += " AND COALESCE(r.status,'WAITING')=?"; args.append(status)
        query += " ORDER BY s.submitted_at DESC"
        rows = connection.execute(query, args).fetchall()
        return {"records": [dict(r) for r in rows]}


@router.get("/api/teacher/reviews/{submission_id}")
def teacher_review_detail(submission_id: str, request: Request):
    teacher = _require_teacher(request)
    with _database() as connection:
        return _teacher_submission_detail(connection, submission_id, teacher)


@router.post("/api/teacher/reviews/{submission_id}")
def update_teacher_review(submission_id: str, request: Request, body: TeacherReviewRequest):
    teacher = _require_teacher(request)
    with _database(write=True) as connection:
        row = connection.execute("""SELECT s.submission_id,COALESCE(r.status,'WAITING') AS status,
            COALESCE(r.revision,0) AS revision,r.last_request_id FROM submissions s
            LEFT JOIN review_records r ON r.submission_id=s.submission_id
            WHERE s.submission_id=? AND s.mode='practice' AND s.lab_code=?""", (submission_id, teacher["scope_lab_code"])).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="提交不存在或不在教师授权范围")
        if row["last_request_id"] == body.idempotency_key:
            prior = connection.execute("""SELECT to_status, comment, revision
                FROM review_events WHERE submission_id=? AND request_id=?""",
                (submission_id, body.idempotency_key)).fetchone()
            if prior is None or prior["to_status"] != body.status or prior["comment"] != body.comment.strip():
                raise HTTPException(status_code=409, detail={"code":"IDEMPOTENCY_KEY_REUSE"})
            final = connection.execute("SELECT * FROM review_records WHERE submission_id=?", (submission_id,)).fetchone()
            return {"review": _review_teacher(final), "idempotent": True}
        reused = connection.execute("SELECT submission_id FROM review_events WHERE request_id=?",
            (body.idempotency_key,)).fetchone()
        if reused is not None:
            raise HTTPException(status_code=409, detail={"code":"IDEMPOTENCY_KEY_REUSE"})
        if body.expected_revision != row["revision"]:
            raise HTTPException(status_code=409, detail={"code":"STALE_REVIEW_VERSION","current_revision":row["revision"],"status":row["status"]})
        if row["status"] != "WAITING":
            raise HTTPException(status_code=409, detail={"code":"INVALID_REVIEW_TRANSITION","status":row["status"]})
        now = _now()
        connection.execute("""UPDATE review_records SET status=?,revision=?,teacher_id=?,reviewed_at=?,comment=?,last_request_id=?,updated_at=? WHERE submission_id=?""",
            (body.status, row["revision"]+1, teacher["teacher_id"], now, body.comment.strip(), body.idempotency_key, now, submission_id))
        connection.execute("""INSERT INTO review_events(submission_id,teacher_id,from_status,to_status,revision,comment,request_id,created_at)
            VALUES(?,?,?,?,?,?,?,?)""", (submission_id, teacher["teacher_id"], row["status"], body.status, row["revision"]+1, body.comment.strip(), body.idempotency_key, now))
        final = connection.execute("SELECT * FROM review_records WHERE submission_id=?", (submission_id,)).fetchone()
        return {"review": _review_teacher(final), "idempotent": False}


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
        _recover_practice(connection, row, state)
        if row["mode"] == "practice" and _practice_frozen(state):
            raise HTTPException(status_code=409, detail="本次执行已冻结，请刷新或重新练习")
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
        if row["mode"] == "practice":
            state["observation_version"] = state["plan_version"] = state["execution_binding"] = None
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
        _recover_practice(connection, row, state)
        if row["mode"] == "practice" and _practice_frozen(state):
            raise HTTPException(status_code=409, detail="本次执行已冻结，请刷新或重新练习")
        if not state["measurements"]:
            raise HTTPException(status_code=409, detail="先运行至少一项测量工具，再提交区段判断")
        state["observation"] = {"marks": [mark.model_dump() for mark in body.marks], "note": body.note.strip()}
        if row["mode"] == "practice":
            version = len(state["observation_versions"]) + 1
            state["observation_version"] = version
            state["observation_versions"].append({"version": version, "observation": state["observation"], "measurements": state["measurements"]})
        state["stage"] = 2
        state["completed_stages"] = [1]
        if row["mode"] == "practice":
            state["plan_version"] = None
        state["plan"] = state["execution"] = state["validation"] = state["analysis"] = None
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
    for values, label in ((body.diagnosed_faults, "故障判断"), (body.actions, "方案操作"), (body.evidence_refs, "证据引用"), (body.risk_acknowledgements, "风险确认")):
        _unique(values, label)
    if not body.evidence_refs:
        raise HTTPException(status_code=422, detail="至少引用一项测量或数据证据")
    with _database(write=True) as connection:
        row = _read_lab(connection, lab_id, student["student_id"])
        state = json.loads(row["state_json"])
        _recover_practice(connection, row, state)
        if row["mode"] == "practice":
            if state["observation"] is None:
                raise HTTPException(409, "请先更新观察，再保存方案")
            current = state["plan_version"]
            expected = request.headers.get("X-Practice-Version")
            if expected is not None and expected != str(current or 0):
                raise HTTPException(409, "方案版本已变化，请刷新")

        if row["mode"] == "practice" and _practice_frozen(state):
            raise HTTPException(status_code=409, detail="本次执行已冻结，请刷新或重新练习")
        if state["observation"] is None:
            raise HTTPException(status_code=409, detail="完成问题诊断后才能提交方案")
        available_evidence = set(state["measurements"]) | {"initial_ber", "region_table"}
        if not set(body.evidence_refs) <= available_evidence:
            raise HTTPException(status_code=422, detail="所引用的测量证据尚未运行；请先采集该项数据")
        state["plan"] = body.model_dump()
        if row["mode"] == "practice":
            version = len(state["plan_versions"]) + 1
            state["plan_version"] = version
            state["plan_versions"].append({"version": version, "observation_version": state.get("observation_version"), "plan": state["plan"]})
        state["execution"] = state["validation"] = state["analysis"] = None
        state["stage"] = 3
        state["completed_stages"] = sorted(set(state["completed_stages"] + [1, 2]))
        return _public_lab(connection, _save_state(connection, row, student["student_id"], state, "decision_plan_saved", state["plan"]))


@router.post("/api/stage05/labs/{lab_id}/preview")
def preview_execution(lab_id: str, request: Request, body: ExecutionRequest):
    student = _require_student(request)
    with _database(write=True) as connection:
        row = _read_lab(connection, lab_id, student["student_id"])
        plan = json.loads(row["state_json"])["plan"]
        if plan is None:
            raise HTTPException(status_code=409, detail="先提交方案决策")
        result = _run_execution(json.loads(row["private_json"]), plan, body)
        public = {key: value for key, value in result.items() if key != "private_corrected"}
        _log_event(connection, lab_id, student["student_id"], "execution_previewed", {"request": body.model_dump(), "result": public})
        return {"preview": public}


@router.post("/api/stage05/labs/{lab_id}/execute")
def execute_plan(lab_id: str, request: Request, body: ExecutionRequest):
    student = _require_student(request)
    with _database(write=True) as connection:
        row = _read_lab(connection, lab_id, student["student_id"])
        private, state = json.loads(row["private_json"]), json.loads(row["state_json"])
        _recover_practice(connection, row, state)
        if row["mode"] == "practice":
            if state["observation"] is None:
                raise HTTPException(409, "请先更新观察，再保存方案")
            current = state["plan_version"]
            expected = request.headers.get("X-Practice-Version")
            if expected is not None and expected != str(current or 0):
                raise HTTPException(409, "方案版本已变化，请刷新")
            if current and current > 1 and expected is None:
                raise HTTPException(409, "请刷新后确认当前方案版本")

        if state["plan"] is None:
            raise HTTPException(status_code=409, detail="先提交方案决策")
        if row["mode"] == "practice":
            if state.get("observation_version") is None or state.get("plan_version") is None:
                raise HTTPException(status_code=409, detail="当前诊断和方案没有可执行版本")
            if _practice_frozen(state):
                raise HTTPException(status_code=409, detail="本次执行已冻结，请刷新或重新练习")
        state["execution"] = _run_execution(private, state["plan"], body)
        if row["mode"] == "practice":
            _bind(state)
        state["validation"] = state["analysis"] = None
        state["stage"] = 4
        state["completed_stages"] = [1, 2, 3]
        public = {key: value for key, value in state["execution"].items() if key != "private_corrected"}
        event = {"request": body.model_dump(), "result": public}
        if row["mode"] == "practice":
            event.update(plan_version=state["plan_version"], observation_version=state["observation_version"])
        return _public_lab(connection, _save_state(connection, row, student["student_id"], state, "execution_run", event))


@router.post("/api/stage05/labs/{lab_id}/validate")
def validate_execution(lab_id: str, request: Request, body: ValidationRequest):
    student = _require_student(request)
    _unique(body.checks, "校验项")
    with _database(write=True) as connection:
        row = _read_lab(connection, lab_id, student["student_id"])
        private, state = json.loads(row["private_json"]), json.loads(row["state_json"])
        _recover_practice(connection, row, state)
        if row["mode"] == "practice" and state["execution"] is not None:
            state = _bound_inputs(state)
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
                replay_request = ExecutionRequest(actions=execution["actions"], dc_gain=execution["dc_gain"],
                    frequency_gain=execution["frequency_gain"])
                replay_result = _run_execution(private, state["plan"], replay_request)
                metrics_match = replay_result["after"] == execution["after"]
                deterministic = bool(execution.get("replay_matches")) and bool(replay_result["replay_matches"])
                passed = deterministic and replay_result["replay_digest"] == execution["replay_digest"] and metrics_match
                values = {"deterministic_replay": passed, "replay_digest": execution["replay_digest"],
                    "metrics_match": metrics_match}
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
    with _database(write=True) as connection:
        row = _read_lab(connection, lab_id, student["student_id"])
        state = json.loads(row["state_json"])
        _recover_practice(connection, row, state)
        if row["mode"] == "practice" and state["execution"] is not None:
            state = _bound_inputs(state)
        if state["validation"] is None:
            raise HTTPException(status_code=409, detail="完成结果校验后才能保存综合分析")
        state["analysis"] = body.model_dump()
        state["completed_stages"] = sorted(set(state["completed_stages"] + [1, 2, 3, 4, 5]))
        state["stage"] = 5
        return _public_lab(connection, _save_state(connection, row, student["student_id"], state, "analysis_saved", state["analysis"]))


def _assert_practice_consistency(state: dict) -> None:
    binding = state.get("execution_binding")
    if not binding or state.get("execution") is None:
        raise HTTPException(status_code=409, detail="无法唯一还原执行版本，请重新练习")
    if binding.get("measurements") != state.get("measurements"):
        raise HTTPException(409, "测量证据已变化，请重新练习")
    if binding.get("execution") != state.get("execution"):
        raise HTTPException(status_code=409, detail="执行快照已变化，请重新练习")
    if binding.get("plan_version") != state.get("plan_version") or binding.get("observation_version") != state.get("observation_version"):
        raise HTTPException(status_code=409, detail="执行版本已变化，请重新练习")
    if binding.get("plan") != state.get("plan") or binding.get("observation") != state.get("observation"):
        raise HTTPException(status_code=409, detail="提交依据已变化，请重新练习")


def _observed_outcome(execution: dict) -> str:
    before, after = execution["before"]["ber"], execution["after"]["ber"]
    return "improved" if after < before else "worsened" if after > before else "unchanged"


def _snapshot(connection: sqlite3.Connection, row: sqlite3.Row, private: dict, state: dict, score: dict) -> dict:
    events = connection.execute("SELECT action, payload_json, created_at FROM lab_events WHERE lab_id = ? ORDER BY event_id", (row["lab_id"],)).fetchall()
    return {"lab_id": row["lab_id"], "lab_code": row["lab_code"], "mode": row["mode"], "seed": private["seed"],
        "plan_version": state["plan_version"], "observation_version": state["observation_version"],
        "answer_key": {"scenario": private["scenario"], "dc_offset": private["dc_offset"], "epsilon": private["epsilon"]},
        "parameters": {"n_symbols": private["n_symbols"], "eb_n0_db": private["eb_n0_db"], "ber_theoretical": private["ber_theoretical"]},
        "initial_data": {"bits": private["bits"], "symbols": private["symbols"], "received_iq": private["received"], "paired_clean_iq": private["clean_reference"]},
        "initial_metrics": {"faulted": private["before"], "paired_clean": private["clean_reference_metrics"]},
        "observation": state["observation"], "measurements": state["measurements"], "decision_plan": state["plan"],
        "execution": ({key: value for key, value in state["execution"].items() if key != "private_corrected"} if state["execution"] is not None else None),
        "validation": state["validation"], "analysis": state["analysis"], "score": score,
        "operation_log": [{"action": e["action"], "payload": json.loads(e["payload_json"]), "at": e["created_at"]} for e in events]}


@router.post("/api/stage05/labs/{lab_id}/submit")
def submit_lab(lab_id: str, request: Request):
    student = _require_student(request)
    with _database(write=True) as connection:
        row = _read_assignment_submission_row(connection, lab_id, student["student_id"])
        state = json.loads(row["state_json"])
        _recover_practice(connection, row, state)
        if row["mode"] == "practice" and state["execution"] is not None:
            _assert_practice_consistency(state)
            state = _bound_inputs(state)
        if any(state[key] is None for key in ("observation", "plan", "execution", "validation", "analysis")):
            raise HTTPException(status_code=409, detail="五个阶段均须完成后才能提交")
        attempt = connection.execute("SELECT COUNT(*) AS n FROM submissions WHERE student_id = ? AND lab_id = ? AND mode = ?", (student["student_id"], lab_id, row["mode"])).fetchone()["n"]
        if row["mode"] == "assignment" and attempt >= ASSIGNMENT_SUBMISSIONS:
            raise HTTPException(status_code=409, detail="作业模式最多提交两次；本实验的提交次数已用完")
        if row["mode"] == "assignment":
            evidence = AssignmentPublicEvidence.from_student_state({key: state.get(key) for key in (
                "measurements", "observation", "plan", "execution", "validation", "analysis")})
            try:
                score_assignment(evidence)
            except AssignmentPolicyPending:
                raise HTTPException(status_code=409, detail={"code": "POLICY_APPROVAL_PENDING",
                    "message": "正式作业评分政策尚未批准；本次没有生成成绩或正式评分历史。"}) from None
            raise AssertionError("Assignment scorer returned without an approved policy")

        row = _read_lab(connection, lab_id, student["student_id"])
        private = json.loads(row["private_json"])
        try:
            verified = _verify_practice_run(connection, lab_id, state)
            validation = analysis = None
            for action, payload, actor in connection.execute(
                "SELECT action,payload_json,actor_id FROM lab_events WHERE lab_id=? ORDER BY event_id", (lab_id,)
            ):
                if actor != student["student_id"]:
                    verified = False
                if action == "execution_run":
                    validation = analysis = None
                elif action == "result_validation_run":
                    validation, analysis = json.loads(payload), None
                elif action == "analysis_saved":
                    analysis = json.loads(payload)
            verified = verified and validation == state["validation"] and analysis == state["analysis"]
        except (ValueError, KeyError, TypeError, AttributeError):
            verified = False
        if not verified:
            raise HTTPException(409, "操作记录与执行版本不一致，请重新练习")
        connection.execute("UPDATE lab_runs SET state_json=? WHERE lab_id=?", (_json(state), lab_id))
        score = _calculate_practice_scores(private, state)
        attempt_number, submitted_at, submission_id = int(attempt) + 1, _now(), str(uuid.uuid4())
        outcome = _observed_outcome(state["execution"])
        _log_event(connection, lab_id, student["student_id"], "submission_created", {"submission_id": submission_id, "attempt_number": attempt_number, "total_score": score["dimensions"]["total"], "mode": row["mode"]})
        connection.execute("""INSERT INTO submissions(submission_id, student_id, lab_id, lab_code, mode, attempt_number,
            total_score, dimension_scores_json, outcome, snapshot_json, submitted_at)
            VALUES(?, ?, ?, 'stage05', ?, ?, ?, ?, ?, ?, ?)""",
            (submission_id, student["student_id"], lab_id, row["mode"], attempt_number, score["dimensions"]["total"], _json(score), outcome, _json(_snapshot(connection, row, private, state, score)), submitted_at))
        connection.execute("""INSERT INTO review_records(submission_id,status,revision,updated_at)
            VALUES(?, 'WAITING', 0, ?) ON CONFLICT(submission_id) DO NOTHING""", (submission_id, submitted_at))
        # Practice history groups attempts by lab, not across independent frames.
        best = score["dimensions"]["total"]
        result = {"plan_version": state["plan_version"], "submission_id": submission_id, "attempt_number": attempt_number, "total_score": score["dimensions"]["total"],
            "dimension_scores": score["dimensions"], "scoring_criteria": score["criteria"], "scoring_rationale": score["rationale"],
            "best_score": best, "submissions_remaining": max(0, ASSIGNMENT_SUBMISSIONS - attempt_number) if row["mode"] == "assignment" else None,
            "outcome": outcome, "submitted_at": submitted_at}
        if row["mode"] == "practice":
            result["practice_review"] = {"teacher_review_status": "NOT_REVIEWED", "review_status": "WAITING",
                "analysis_explanation": score["rationale"]["analysis_conclusion"], "actual_fault": {"scenario": private["scenario"], "dc_offset": private["dc_offset"], "epsilon": private["epsilon"]},
                "paired_clean_metrics": private["clean_reference_metrics"], "coaching": "先用区段和测量证据区分基线偏移与相位旋转；联合故障应避免让残余 DC 污染频偏估计。所有 BER 均以本次同一组发送比特为分母。"}
        return result


def _practice_grade(row, snapshot=None):
    try:
        score = json.loads(row["dimension_scores_json"])
        dims = score.get("dimensions", {})
        if "total" in dims and dims["total"] != row["total_score"]:
            raise ValueError
        if "teacher_review_status" in score:
            limits = dict(problem_diagnosis=30, solution_decision=25, operation_order=10,
                          result_quality=25, analysis_conclusion=10)
            if any(not 0 <= dims[k] <= v for k, v in limits.items()):
                raise ValueError
            if round(sum(dims[k] for k in limits), 2) != dims["total"]:
                raise ValueError
        if snapshot is not None and "score" in snapshot and snapshot["score"] != score:
            raise ValueError
        return score
    except (KeyError, TypeError, ValueError, AttributeError):
        raise HTTPException(409, "成绩与记录不一致，请联系教师核对") from None


@router.get("/api/student/grades")
def student_grades(request: Request):
    student = _require_student(request)
    with _database() as connection:
        rows = connection.execute("""SELECT s.submission_id, s.lab_id, s.lab_code, s.mode, s.attempt_number,
            CASE WHEN mode = 'practice' THEN total_score ELSE NULL END AS total_score,
            CASE WHEN mode = 'practice' THEN dimension_scores_json ELSE NULL END AS dimension_scores_json,
            s.outcome, s.submitted_at, COALESCE(r.status, 'WAITING') AS review_status
            FROM submissions s LEFT JOIN review_records r ON r.submission_id=s.submission_id
            WHERE s.student_id = ? ORDER BY s.submitted_at DESC""", (student["student_id"],)).fetchall()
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
                "status": "POLICY_APPROVAL_PENDING" if item["mode"] == "assignment" else item["review_status"],
                "dimension_scores": None if item["mode"] == "assignment" else _practice_grade(item).get("dimensions"),
                "total_score": None if item["mode"] == "assignment" else float(item["total_score"]),
                "best_score": None if item["mode"] == "assignment" else max(float(x["total_score"]) for x in group),
                "outcome": item["outcome"], "submitted_at": item["submitted_at"]})
        return {"student": _student_view(student), "records": records}


def _student_safe_operation_log(events: list[dict]) -> list[dict]:
    safe = []
    for event in events:
        payload = event.get("payload")
        if event.get("action") == "lab_started" and isinstance(payload, dict):
            payload = {key: value for key, value in payload.items() if key != "seed"}
        safe.append({**event, "payload": payload})
    return safe


class _AssignmentSnapshotInvalid(ValueError):
    pass


# Closed schemas describe every public object boundary. Arrays retain order and
# project each member through the declared item schema. Unknown keys are dropped.
_ASSIGNMENT_SCHEMAS = {
    "root": {"lab_id": "str", "lab_code": "str", "mode": "str", "parameters": "parameters",
        "initial_metrics": "initial_metrics", "observation": "observation", "measurements": "measurements",
        "decision_plan": "decision_plan", "execution": "execution", "validation": "validation", "analysis": "analysis"},
    "parameters": {"sample_rate": "number", "carrier_frequency": "number", "symbol_rate": "number", "eb_n0_db": "number",
        "n_symbols": "int", "snr_db": "number", "noise_std": "number", "modulation": "str"},
    "initial_metrics": {"faulted": "metric_set"},
    "metric_set": {"n_errors": "int", "n_bits": "int", "ber": "number", "residual_dc_i": "number",
        "residual_frequency_fft": "number", "residual_frequency_slope": "number", "constellation_evm_rms": "number"},
    "observation": {"marks": ("array", "mark"), "note": "str"},
    "mark": {"region_id": "int", "fault_type": "str"},
    "measurements": "measurement_map",
    "measurement_map": {"i_mean": "measurement", "iq_balance": "measurement", "phase_spectrum": "measurement",
        "region_table": "measurement", "initial_ber": "measurement"},
    "measurement": {"value": "any_scalar", "unit": "str", "description": "str", "regions": ("array", "region_measurement"),
        "n_errors": "int", "n_bits": "int", "ber": "number", "mean_i": "number", "mean_q": "number",
        "rms_i": "number", "rms_q": "number", "standard_error": "number", "fft_epsilon_hat": "number",
        "phase_slope_epsilon_hat": "number", "unambiguous_interval": ("array", "number"),
        "frequency_hz": "number", "slope": "number", "segments": ("array", "region_measurement")},
    "region_measurement": {"region_id": "int", "mean_i": "number", "mean_q": "number", "ber": "number",
        "n_errors": "int", "n_bits": "int", "phase_slope": "number", "frequency_hz": "number"},
    "decision_plan": {"diagnosed_faults": ("array", "str"), "dc_estimator": "str", "frequency_estimator": "str",
        "actions": ("array", "str"), "evidence_refs": ("array", "str"), "risk_acknowledgements": ("array", "str"), "rationale": "str"},
    "execution": {"actions": ("array", "str"), "dc_estimator": "str", "frequency_estimator": "str", "dc_hat": "number",
        "epsilon_hat": "number", "dc_gain": "number", "frequency_gain": "number", "before": "metric_set", "after": "metric_set",
        "residual_dc_i": "number", "residual_frequency_fft": "number", "residual_frequency_slope": "number",
        "constellation_evm_rms": "number", "replay_digest": "str", "replay_matches": "bool", "steps": ("array", "step")},
    "step": {"operation": "str", "before": "metric_set", "after": "metric_set", "dc_hat": "number", "epsilon_hat": "number",
        "residual_dc_i": "number", "residual_frequency_fft": "number", "residual_frequency_slope": "number", "constellation_evm_rms": "number"},
    "validation": {"checks": ("array", "str"), "results": ("array", "validation_result"), "passed_count": "int", "total_count": "int"},
    "validation_result": {"check": "str", "passed": "bool", "n_errors": "int", "n_bits": "int", "ber": "number",
        "residual_dc_i": "number", "residual_frequency_fft": "number", "constellation_evm_rms": "number",
        "before_ber": "number", "after_ber": "number", "errors": "int", "compared_bits": "int",
        "residual_frequency": "number", "evm_rms": "number", "replay_matches": "bool", "deterministic_replay": "bool",
        "metrics_match": "bool", "replay_digest": "str", "expected": "number", "actual": "number", "tolerance": "number", "unit": "str"},
    "analysis": {"summary": "str", "finding_summary": "str", "quality_change": "str", "quality_analysis": "str", "resolution_analysis": "str",
        "tradeoff_analysis": "str", "residual_analysis": "str", "conclusion": "str", "metric_refs": ("array", "str"),
        "limitation_tags": ("array", "str")},
}


def _assignment_project(value, schema_name):
    """Build a fresh public DTO from an internal historical JSON value."""
    if value is None:
        return None
    schema = _ASSIGNMENT_SCHEMAS[schema_name]
    if isinstance(schema, str):
        schema = _ASSIGNMENT_SCHEMAS[schema]
    if not isinstance(value, dict):
        raise _AssignmentSnapshotInvalid(f"{schema_name} must be an object")
    result = {}
    for key, kind in schema.items():
        if key not in value:
            continue
        item = value[key]
        if isinstance(kind, tuple):
            if not isinstance(item, list):
                raise _AssignmentSnapshotInvalid(f"{schema_name}.{key} must be an array")
            result[key] = [_assignment_project_array_item(element, kind[1]) for element in item]
        elif kind in _ASSIGNMENT_SCHEMAS:
            result[key] = _assignment_project(item, kind)
        elif kind == "any_scalar":
            if isinstance(item, (dict, list)):
                raise _AssignmentSnapshotInvalid(f"{schema_name}.{key} must be scalar")
            result[key] = item
        elif kind == "number":
            if isinstance(item, bool) or not isinstance(item, (int, float)):
                raise _AssignmentSnapshotInvalid(f"{schema_name}.{key} must be numeric")
            result[key] = item
        elif kind == "int":
            if isinstance(item, bool) or not isinstance(item, int):
                raise _AssignmentSnapshotInvalid(f"{schema_name}.{key} must be integer")
            result[key] = item
        elif kind == "str":
            if not isinstance(item, str):
                raise _AssignmentSnapshotInvalid(f"{schema_name}.{key} must be string")
            result[key] = item
        elif kind == "bool":
            if not isinstance(item, bool):
                raise _AssignmentSnapshotInvalid(f"{schema_name}.{key} must be boolean")
            result[key] = item
    return result


def _assignment_project_array_item(value, schema_name):
    if schema_name in _ASSIGNMENT_SCHEMAS:
        return _assignment_project(value, schema_name)
    if schema_name == "str":
        if not isinstance(value, str):
            raise _AssignmentSnapshotInvalid("array member must be string")
        return value
    if schema_name == "number":
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise _AssignmentSnapshotInvalid("array member must be numeric")
        return value
    raise _AssignmentSnapshotInvalid(f"unknown array schema {schema_name}")


def _assignment_public_projection(snapshot):
    if not isinstance(snapshot, dict):
        raise _AssignmentSnapshotInvalid("snapshot must be an object")
    if snapshot.get("mode") not in (None, "assignment"):
        raise _AssignmentSnapshotInvalid("invalid Assignment snapshot mode")
    # Snapshot mode and operation logs are response-owned constants. Never reuse
    # an internal object as the outward DTO.
    dto = _assignment_project(snapshot, "root")
    dto["mode"] = "assignment"
    dto["operation_log"] = []
    return dto


@router.get("/api/student/grades/{submission_id}")
def student_grade_detail(submission_id: str, request: Request):
    student = _require_student(request)
    with _database() as connection:
        row = connection.execute("""SELECT s.submission_id, s.lab_id, s.mode, s.attempt_number,
            CASE WHEN mode = 'practice' THEN total_score ELSE NULL END AS total_score,
            CASE WHEN mode = 'practice' THEN dimension_scores_json ELSE NULL END AS dimension_scores_json,
            s.outcome, s.submitted_at, COALESCE(r.status, 'WAITING') AS review_status
            FROM submissions s LEFT JOIN review_records r ON r.submission_id=s.submission_id
            WHERE s.submission_id = ? AND s.student_id = ?""", (submission_id, student["student_id"])).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="成绩记录不存在")
        if row["mode"] == "assignment":
            # The repository reads the stored JSON only as an internal value.
            # No JSON subtree is SQL-projected into the response. A fresh DTO is
            # assembled below from closed schemas before serialization.
            safe_json = connection.execute("""SELECT snapshot_json AS internal_snapshot
                FROM submissions WHERE submission_id = ? AND student_id = ?""",
                (submission_id, student["student_id"])).fetchone()
            try:
                internal_snapshot = json.loads(safe_json["internal_snapshot"])
                snapshot = _assignment_public_projection(internal_snapshot)
            except (json.JSONDecodeError, _AssignmentSnapshotInvalid, TypeError, ValueError):
                raise HTTPException(status_code=409, detail="历史 Assignment 快照结构无效")
            practice_answer = practice_clean_metrics = None
        elif row["mode"] == "practice":
            snapshot = json.loads(connection.execute("SELECT snapshot_json FROM submissions WHERE submission_id = ? AND student_id = ?",
                (submission_id, student["student_id"])).fetchone()["snapshot_json"])
            practice_answer = snapshot.get("answer_key")
            practice_clean_metrics = snapshot.get("initial_metrics", {}).get("paired_clean")
            snapshot.pop("answer_key", None)
            snapshot.pop("seed", None)
            if isinstance(snapshot.get("execution"), dict):
                snapshot["execution"].pop("private_corrected", None)
            snapshot["operation_log"] = _student_safe_operation_log(snapshot.get("operation_log", []))
        else:
            raise HTTPException(status_code=409, detail="历史成绩类型无法识别")
        result = {"submission_id": row["submission_id"], "experiment_name": "复基带通信链路：多故障诊断与联合补偿",
            "mode": row["mode"], "attempt_number": row["attempt_number"],
            "attempt_count": connection.execute("SELECT COUNT(*) FROM submissions WHERE student_id = ? AND lab_id = ? AND mode = ?", (student["student_id"], row["lab_id"], row["mode"])).fetchone()[0],
            "status": "POLICY_APPROVAL_PENDING" if row["mode"] == "assignment" else row["review_status"],
            "total_score": None if row["mode"] == "assignment" else row["total_score"],
            "dimension_scores": None if row["mode"] == "assignment" else _practice_grade(row, snapshot),
            "outcome": row["outcome"], "submitted_at": row["submitted_at"], "snapshot": snapshot, "operation_log": snapshot["operation_log"]}
        if row["mode"] == "practice":
            version = snapshot.get("plan_version")
            result["version_label"] = f"计分方案 v{version}" if version else "历史记录未标注版本"
            saved = snapshot.get("score") or {}
            result["practice_review"] = {"teacher_review_status": "NOT_REVIEWED" if (row["review_status"] or "WAITING") == "WAITING" else row["review_status"],
                "review_status": row["review_status"] or "WAITING",
                "analysis_explanation": (saved.get("rationale") or {}).get("analysis_conclusion"),
                "actual_fault": practice_answer,
                "paired_clean_metrics": practice_clean_metrics,
                "coaching": "比较区段均值与相位斜率证据，再只针对已识别的故障配置估计器和补偿步骤。配对 BER 使用同一发送比特帧；有限帧、AWGN 与估计偏差仍需在不同样本上复核。"}
        snapshot.pop("answer_key", None)
        return result
