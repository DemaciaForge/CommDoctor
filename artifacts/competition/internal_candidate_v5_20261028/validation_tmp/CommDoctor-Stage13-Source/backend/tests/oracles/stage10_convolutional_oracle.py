"""Independent, deliberately small mathematical oracle for Stage10.

This module uses scalar Python operations and exhaustive path enumeration.  It
must remain independent of any production convolutional encoder/decoder.
"""

from dataclasses import dataclass
import math
import random
from typing import Iterable, Sequence


TAIL_BITS = (0, 0)
CODE_RATE = 0.5
EB_INFO = 1.0


def _bits(values: Iterable[int], *, allow_empty: bool = False) -> tuple[int, ...]:
    if isinstance(values, (str, bytes)):
        raise ValueError("bits must be a one-dimensional sequence of integer 0/1 values")
    try:
        result = tuple(values)
    except TypeError as exc:
        raise ValueError("bits must be an iterable") from exc
    if not allow_empty and not result:
        raise ValueError("bits must not be empty")
    for bit in result:
        if isinstance(bit, bool) or not isinstance(bit, int) or bit not in (0, 1):
            raise ValueError("each bit must be an integer 0 or 1; bool is not accepted")
    return result


def transition(state: int, input_bit: int) -> tuple[int, tuple[int, int]]:
    """State s=2*m1+m2; m1=u[t-1], m2=u[t-2]. Output is (g7,g5)."""
    if isinstance(state, bool) or not isinstance(state, int) or state not in range(4):
        raise ValueError("state must be integer 0..3")
    if isinstance(input_bit, bool) or not isinstance(input_bit, int) or input_bit not in (0, 1):
        raise ValueError("input_bit must be integer 0 or 1")
    m1, m2 = divmod(state, 2)
    output = (input_bit ^ m1 ^ m2, input_bit ^ m2)
    next_state = 2 * input_bit + m1
    return next_state, output


def encode(information_bits: Iterable[int], *, terminate: bool = True) -> tuple[int, ...]:
    information = _bits(information_bits)
    if not isinstance(terminate, bool):
        raise ValueError("terminate must be bool")
    inputs = information + (TAIL_BITS if terminate else ())
    state = 0
    coded: list[int] = []
    for bit in inputs:
        state, pair = transition(state, bit)
        coded.extend(pair)
    if terminate and state != 0:
        raise AssertionError("two zero tail bits must return the encoder to state zero")
    return tuple(coded)


@dataclass(frozen=True)
class Path:
    information: tuple[int, ...]
    encoder_inputs: tuple[int, ...]
    coded: tuple[int, ...]
    distance: int


def enumerate_paths(received_bits: Iterable[int], information_length: int) -> tuple[Path, ...]:
    """Exhaust all payloads, append tails, encode, and score by Hamming distance."""
    received = _bits(received_bits)
    if isinstance(information_length, bool) or not isinstance(information_length, int) or information_length < 1:
        raise ValueError("information_length must be a positive integer")
    expected = 2 * (information_length + 2)
    if len(received) != expected:
        raise ValueError(f"received length must be {expected}")
    paths: list[Path] = []
    for value in range(1 << information_length):
        payload = tuple((value >> shift) & 1 for shift in range(information_length - 1, -1, -1))
        inputs = payload + TAIL_BITS
        coded = encode(payload)
        distance = sum(a != b for a, b in zip(received, coded))
        paths.append(Path(payload, inputs, coded, distance))
    return tuple(paths)


def optimal_paths(received_bits: Iterable[int], information_length: int) -> tuple[Path, ...]:
    paths = enumerate_paths(received_bits, information_length)
    best = min(path.distance for path in paths)
    return tuple(path for path in paths if path.distance == best)


def expected_lengths(information_length: int) -> dict[str, int | float]:
    if isinstance(information_length, bool) or not isinstance(information_length, int) or information_length < 1:
        raise ValueError("information_length must be a positive integer")
    n = information_length
    return {
        "information_bits": n,
        "tail_bits": 2,
        "encoder_input_bits": n + 2,
        "encoded_bits": 2 * (n + 2),
        "encoded_payload_bits": 2 * n,
        "encoded_tail_bits": 4,
        "decoded_input_bits": n + 2,
        "decoded_information_bits": n,
        "effective_frame_rate": n / (2 * (n + 2)),
    }


def snr_quantities(eb_n0_db: float, *, eb_info: float = EB_INFO, code_rate: float = CODE_RATE) -> dict[str, float]:
    if isinstance(eb_n0_db, bool) or not isinstance(eb_n0_db, (int, float)) or not math.isfinite(eb_n0_db):
        raise ValueError("eb_n0_db must be a finite real number")
    if isinstance(eb_info, bool) or not isinstance(eb_info, (int, float)) or not math.isfinite(eb_info) or eb_info <= 0:
        raise ValueError("eb_info must be a finite positive real number")
    if isinstance(code_rate, bool) or not isinstance(code_rate, (int, float)) or not math.isfinite(code_rate) or not 0 < code_rate <= 1:
        raise ValueError("code_rate must be in (0, 1]")
    try:
        gamma_b = 10.0 ** (eb_n0_db / 10.0)
        n0 = eb_info / gamma_b
        variance = n0 / 2.0
        std = math.sqrt(variance)
        coded_energy = code_rate * eb_info
    except (OverflowError, ZeroDivisionError) as exc:
        raise ValueError("SNR is outside the representable range") from exc
    if not all(map(math.isfinite, (gamma_b, n0, variance, std, coded_energy))) or variance <= 0:
        raise ValueError("SNR is outside the representable range")
    return {
        "gamma_b": gamma_b,
        "n0": n0,
        "noise_variance": variance,
        "noise_std": std,
        "uncoded_symbol_energy": eb_info,
        "coded_symbol_energy": coded_energy,
        "uncoded_amplitude": math.sqrt(eb_info),
        "coded_amplitude": math.sqrt(coded_energy),
    }


def reproducible_trial(information_bits: Iterable[int], eb_n0_db: float, seed: int) -> dict[str, tuple[float, ...] | tuple[int, ...]]:
    """Small deterministic reference fixture; RNG domain is fixed by call order."""
    info = _bits(information_bits)
    if isinstance(seed, bool) or not isinstance(seed, int) or not 0 <= seed <= 2**32 - 1:
        raise ValueError("seed must be an integer in [0, 2**32-1]")
    q = snr_quantities(eb_n0_db)
    coded = encode(info)
    # Separate deterministic streams prevent different vector lengths from
    # shifting the subsequent noise stream. This is an oracle fixture, not an
    # implementation prescription for the production API's RNG library.
    uncoded_rng = random.Random((seed << 2) ^ 0x2468A)
    coded_rng = random.Random((seed << 2) ^ 0x3579B)
    uncoded_noise = tuple(uncoded_rng.gauss(0.0, q["noise_std"]) for _ in info)
    coded_noise = tuple(coded_rng.gauss(0.0, q["noise_std"]) for _ in coded)
    uncoded_rx = tuple((2 * b - 1) * q["uncoded_amplitude"] + n for b, n in zip(info, uncoded_noise))
    coded_rx = tuple((2 * b - 1) * q["coded_amplitude"] + n for b, n in zip(coded, coded_noise))
    return {
        "information_bits": info,
        "coded_bits": coded,
        "uncoded_noise": uncoded_noise,
        "coded_noise": coded_noise,
        "uncoded_received": uncoded_rx,
        "coded_received": coded_rx,
    }


def ber(reference: Iterable[int], decisions: Iterable[int]) -> dict[str, int | float]:
    expected = _bits(reference)
    actual = _bits(decisions)
    if len(expected) != len(actual):
        raise ValueError("reference and decisions must have equal lengths")
    errors = sum(a != b for a, b in zip(expected, actual))
    return {"errors": errors, "compared": len(expected), "ber": errors / len(expected)}


def uncoded_ber(reference: Iterable[int], decisions: Iterable[int]) -> dict[str, int | float]:
    return ber(reference, decisions)


def decoded_information_ber(reference: Iterable[int], decoded_inputs: Iterable[int]) -> dict[str, int | float]:
    expected = _bits(reference)
    decoded = _bits(decoded_inputs)
    if len(decoded) != len(expected) + 2:
        raise ValueError("decoded input sequence must include exactly two tail decisions")
    return ber(expected, decoded[: len(expected)])


def coded_channel_ber(transmitted: Iterable[int], decisions: Iterable[int]) -> dict[str, int | float]:
    return ber(transmitted, decisions)

