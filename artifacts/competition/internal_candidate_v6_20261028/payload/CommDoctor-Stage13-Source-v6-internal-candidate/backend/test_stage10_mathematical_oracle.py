"""Formal Stage10 contracts: expected values come from hand math / enumeration."""

import ast
from pathlib import Path
import sys

import pytest

from tests.oracles import stage10_convolutional_oracle as oracle


def test_hand_worked_convolutional_vectors_and_step_tables():
    assert oracle.encode((0, 0, 0)) == (0,) * 10
    assert oracle.encode((1, 0)) == (1, 1, 1, 0, 1, 1, 0, 0)
    assert oracle.encode((1, 1, 1)) == (1, 1, 0, 1, 1, 0, 0, 1, 1, 1)
    assert oracle.encode((1, 0, 1, 0)) == (1, 1, 1, 0, 0, 0, 1, 0, 1, 1, 0, 0)

    # Hand-derived rows for payload 101 followed by the two zero tail bits.
    steps = []
    state = 0
    for bit in (1, 0, 1, 0, 0):
        before = state
        state, output = oracle.transition(state, bit)
        steps.append((bit, before, output, state))
    assert steps == [
        (1, 0, (1, 1), 2),
        (0, 2, (1, 0), 1),
        (1, 1, (0, 0), 2),
        (0, 2, (1, 0), 1),
        (0, 1, (1, 1), 0),
    ]
    assert oracle.encode((1, 0, 1)) == (1, 1, 1, 0, 0, 0, 1, 0, 1, 1)


def test_complete_four_state_trellis_is_hand_checkable():
    expected = {
        (0, 0): (0, (0, 0)), (0, 1): (2, (1, 1)),
        (1, 0): (0, (1, 1)), (1, 1): (2, (0, 0)),
        (2, 0): (1, (1, 0)), (2, 1): (3, (0, 1)),
        (3, 0): (1, (0, 1)), (3, 1): (3, (1, 0)),
    }
    assert len({state for state, _ in expected}) == 4
    assert {key: oracle.transition(*key) for key in expected} == expected
    # Start state is known, so only state zero has finite initial path metric.
    initial_metrics = (0, float("inf"), float("inf"), float("inf"))
    assert initial_metrics == (0, float("inf"), float("inf"), float("inf"))
    assert oracle.transition(0, 0)[0] == 0  # zero input preserves zero state
    assert oracle.transition(0, 1)[0] == 2  # one input leaves zero state
    # Two tail-zero transitions return every reachable state to zero:
    # s=(m1,m2) -> (0,m1) -> (0,0).
    for state in range(4):
        after_one, _ = oracle.transition(state, 0)
        after_two, _ = oracle.transition(after_one, 0)
        assert after_two == 0


@pytest.mark.parametrize("n", range(1, 7))
def test_lengths_and_all_short_noiseless_paths(n):
    lengths = oracle.expected_lengths(n)
    assert lengths["encoder_input_bits"] == n + 2
    assert lengths["encoded_bits"] == 2 * (n + 2)
    assert lengths["encoded_payload_bits"] == 2 * n
    assert lengths["encoded_tail_bits"] == 4
    assert lengths["decoded_information_bits"] == n
    assert lengths["tail_bits"] == 2
    for value in range(1 << n):
        info = tuple((value >> shift) & 1 for shift in range(n - 1, -1, -1))
        received = oracle.encode(info)
        best = oracle.optimal_paths(received, n)
        assert len(best) == 1
        assert best[0].information == info
        assert best[0].encoder_inputs == info + (0, 0)
        assert best[0].distance == 0


def test_exhaustive_short_hard_decision_error_and_competing_path():
    info = (1, 0, 1)
    codeword = oracle.encode(info)
    # Every single hard-decision bit error is hand-locally enumerated against
    # all 8 payload paths and retains the transmitted path as unique optimum.
    for index in range(len(codeword)):
        received = list(codeword)
        received[index] ^= 1
        optimum = oracle.optimal_paths(received, len(info))
        assert len(optimum) == 1
        assert optimum[0].information == info
        assert optimum[0].distance == 1

    # A competing legal codeword is a counterexample to any promise that ML
    # always recovers the transmitted payload: its own path has distance 0.
    competitor = (0, 0, 0)
    optimum = oracle.optimal_paths(oracle.encode(competitor), len(info))
    assert optimum == (oracle.Path(competitor, competitor + (0, 0), oracle.encode(competitor), 0),)
    assert optimum[0].information != info


def test_tied_minimum_paths_do_not_impose_an_unspecified_unique_answer():
    received = (0, 0, 0, 0, 0, 1, 1, 1)
    winners = oracle.optimal_paths(received, 2)
    assert {path.information for path in winners} == {(0, 0), (1, 1)}
    assert {path.distance for path in winners} == {3}
    assert all(path.encoder_inputs[-2:] == (0, 0) for path in winners)
    # Production implementation may choose either minimum path unless its
    # declared tie-break is being tested separately.


def test_ber_counts_only_valid_information_interval_and_retains_denominator():
    truth = (1, 0, 1, 1, 0)
    uncoded = oracle.uncoded_ber(truth, (1, 1, 1, 0, 0))
    assert uncoded == {"errors": 2, "compared": 5, "ber": 0.4}
    decoded_with_tail_errors = (1, 0, 0, 1, 0, 1, 1)
    decoded = oracle.decoded_information_ber(truth, decoded_with_tail_errors)
    assert decoded == {"errors": 1, "compared": 5, "ber": 0.2}
    coded = oracle.coded_channel_ber(oracle.encode(truth), oracle.encode(truth)[:-1] + (1,))
    assert coded["compared"] == 2 * (len(truth) + 2)
    assert coded["errors"] == 1
    assert oracle.uncoded_ber(truth, truth) == {"errors": 0, "compared": 5, "ber": 0.0}
    assert oracle.expected_lengths(5)["encoded_bits"] == 14


def test_ebn0_noise_and_rate_energy_contract():
    q = oracle.snr_quantities(0.0)
    assert q["gamma_b"] == 1.0
    assert q["n0"] == 1.0
    assert q["noise_variance"] == 0.5
    assert q["noise_std"] == pytest.approx(2**-0.5)
    assert q["noise_std"] ** 2 == pytest.approx(q["noise_variance"])
    assert q["uncoded_symbol_energy"] == 1.0
    assert q["coded_symbol_energy"] == 0.5
    assert q["uncoded_amplitude"] == 1.0
    assert q["coded_amplitude"] == pytest.approx(2**-0.5)
    assert 2 * q["coded_symbol_energy"] == q["uncoded_symbol_energy"]
    n = 5
    lengths = oracle.expected_lengths(n)
    total_coded_energy = lengths["encoded_bits"] * q["coded_symbol_energy"]
    tail_energy = lengths["encoded_tail_bits"] * q["coded_symbol_energy"]
    assert total_coded_energy == n + 2
    assert tail_energy == 2.0
    assert total_coded_energy - tail_energy == n

    at_6_db = oracle.snr_quantities(6.0)
    assert at_6_db["gamma_b"] == pytest.approx(10**0.6)
    assert at_6_db["noise_variance"] == pytest.approx(1 / (2 * 10**0.6))
    for rate in (1.0, 0.5, 0.25):
        assert oracle.snr_quantities(3.0, code_rate=rate)["coded_symbol_energy"] == rate
    assert oracle.snr_quantities(4.0)["noise_variance"] == oracle.snr_quantities(4.0, code_rate=1.0)["noise_variance"]


def test_seeded_noise_is_reproducible_and_distinct_streams_are_length_matched():
    one = oracle.reproducible_trial((0, 1, 1, 0), 4.0, 42)
    two = oracle.reproducible_trial((0, 1, 1, 0), 4.0, 42)
    assert one == two
    assert len(one["uncoded_noise"]) == 4
    assert len(one["coded_noise"]) == 12
    assert one["uncoded_noise"] != one["coded_noise"][:4]
    assert oracle.reproducible_trial((0, 1, 1, 0), 4.0, 43) != one
    assert oracle.expected_lengths(4)["encoded_bits"] == 12


def test_input_boundaries_are_explicit():
    for invalid in ((0, 2), (True,), (0.0,), (), "01", ((0, 1),)):
        with pytest.raises(ValueError):
            oracle.encode(invalid)
    for invalid in (True, -1, 0, 1.0):
        with pytest.raises(ValueError):
            oracle.expected_lengths(invalid)
    for invalid in (float("nan"), float("inf"), float("-inf"), True, "4", 10000.0, -10000.0):
        with pytest.raises(ValueError):
            oracle.snr_quantities(invalid)
    for invalid_seed in (-1, 2**32, True, 1.0):
        with pytest.raises(ValueError):
            oracle.reproducible_trial((1,), 0.0, invalid_seed)
    with pytest.raises(ValueError):
        oracle.optimal_paths((0, 1), 1)
    with pytest.raises(ValueError):
        oracle.ber((0, 1), (0,))
    with pytest.raises(ValueError):
        oracle.decoded_information_ber((1, 0), (1, 0, 0))


def test_oracle_imports_no_production_algorithm_or_statistics():
    source = Path(oracle.__file__).read_text(encoding="utf-8")
    tree = ast.parse(source)
    imports = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imports.append(node.module or "")
    assert set(imports) <= {"dataclasses", "math", "random", "typing"}
    assert "bpsk_simulator" not in source
    assert "stage10_coding" not in source


def test_isolated_mutation_controls_are_detected():
    # This fixture is intentionally separated from all production files. Each
    # mutant must disagree with a hand-locked expected fact.
    expected = oracle.encode((1, 0, 1))

    def swapped_generators(bits):
        # Valid equation, but (g5,g7) output ordering.
        state = 0
        result = []
        for bit in bits + (0, 0):
            next_state, pair = oracle.transition(state, bit)
            result.extend(pair[::-1])
            state = next_state
        return tuple(result)

    def reversed_memory(bits):
        # Mutant shifts the older delay into the newer-delay slot.
        state = 0
        result = []
        for bit in bits + (0, 0):
            m1, m2 = divmod(state, 2)
            result.extend((bit ^ m2 ^ m1, bit ^ m2))
            state = 2 * bit + m2
        return tuple(result)

    assert swapped_generators((1, 0, 1)) != expected
    assert reversed_memory((1, 0, 1)) != expected
    one_tail_only = expected[:-2]  # mutant appends only one zero tail input
    assert one_tail_only != expected and len(one_tail_only) == len(expected) - 2
    assert oracle.transition(2, 0)[0] == 1 and oracle.transition(1, 0)[0] == 0

    # For this receive word, dropping the required final-state-zero constraint
    # admits a zero-distance path ending at state 2; valid terminated paths
    # have minimum distance 2. The fixed endpoint therefore matters.
    received = (0, 0, 0, 0, 1, 1)
    terminated_min = min(path.distance for path in oracle.enumerate_paths(received, 1))
    unrestricted = []
    for value in range(1 << 3):
        inputs = tuple((value >> shift) & 1 for shift in (2, 1, 0))
        state = 0
        coded = []
        for bit in inputs:
            state, pair = oracle.transition(state, bit)
            coded.extend(pair)
        unrestricted.append((sum(a != b for a, b in zip(received, coded)), state))
    assert terminated_min == 2
    assert min(distance for distance, _ in unrestricted) == 0
    assert any(distance == 0 and state != 0 for distance, state in unrestricted)

    # Wrong BER denominator (encoded bit count) yields a different BER.
    info = (1, 0, 1)
    wrong_denominator = 1 / len(oracle.encode(info))
    correct = oracle.decoded_information_ber(info, (1, 0, 0, 0, 0))
    assert wrong_denominator != correct["ber"]

    q = oracle.snr_quantities(0.0)
    no_rate_scaling_energy = 1.0
    assert no_rate_scaling_energy != q["coded_symbol_energy"]
    assert q["noise_std"] != q["noise_variance"]

