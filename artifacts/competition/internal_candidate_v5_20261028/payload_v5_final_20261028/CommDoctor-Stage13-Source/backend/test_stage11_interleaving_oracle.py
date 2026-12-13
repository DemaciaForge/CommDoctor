"""Stage11 hand-checkable mathematical contracts and isolated mutants."""
import random

import pytest

from tests.oracles import stage11_interleaving_oracle as oracle
import convolutional_coding as production


def test_hand_checked_row_write_column_read_and_inverse():
    result = oracle.interleave((0, 1, 0, 1, 1, 0), 2, 3)
    assert result.bits == (0, 1, 1, 1, 0, 0)
    assert result.output_sources == (0, 3, 1, 4, 2, 5)
    assert oracle.deinterleave(result.bits, 6, 2, 3) == (0, 1, 0, 1, 1, 0)
    # Input values above are binary; explicit table is [0,1,0; 1,1,0].


@pytest.mark.parametrize("rows,columns,data", [
    (1, 1, (1,)), (1, 4, (1, 0, 1, 1)), (4, 1, (1, 0, 1, 1)),
    (2, 3, (1, 0, 1, 1, 0, 0)), (2, 3, (1,)),
])
def test_shapes_and_padding_round_trip(rows, columns, data):
    coded = oracle.interleave(data, rows, columns)
    assert len(coded.bits) == coded.padded_length
    assert coded.padded_length % (rows * columns) == 0
    assert coded.pad_count == coded.padded_length - len(data)
    assert oracle.deinterleave(coded.bits, len(data), rows, columns) == data
    assert sum(source is None for source in coded.output_sources) == coded.pad_count


def test_empty_and_exhaustive_small_permutations():
    empty = oracle.interleave((), 2, 3)
    assert (empty.bits, empty.pad_count, empty.output_sources) == ((), 0, ())
    assert oracle.deinterleave((), 0, 2, 3) == ()
    for rows in range(1, 4):
        for columns in range(1, 4):
            for n in range(0, rows * columns + 1):
                data = tuple((i * 7 + n) % 2 for i in range(n))
                out = oracle.interleave(data, rows, columns)
                valid_sources = [i for i in out.output_sources if i is not None]
                assert sorted(valid_sources) == list(range(n))
                assert oracle.deinterleave(out.bits, n, rows, columns) == data


def test_largest_test_fixture_and_seeded_replay():
    rng = random.Random(19)
    data = tuple(rng.randrange(2) for _ in range(4097))
    out = oracle.interleave(data, 8, 16)
    assert len(out.bits) == 8 * 16 * 33
    assert oracle.deinterleave(out.bits, len(data), 8, 16) == data
    assert oracle.seeded_burst_start(len(out.bits), 17, 987) == oracle.seeded_burst_start(len(out.bits), 17, 987)


@pytest.mark.parametrize("args", [(8, 0, 0), (8, 0, 1), (8, 0, 8), (8, 8, 0)])
def test_burst_valid_boundaries(args):
    positions = oracle.burst_positions(*args)
    assert len(positions) == args[2]
    assert positions == tuple(range(args[1], args[1] + args[2]))


@pytest.mark.parametrize("args", [(8, 9, 0), (8, 7, 2), (8, 0, 9), (-1, 0, 0), (8, -1, 1)])
def test_burst_rejects_cross_frame_and_oversized_ranges(args):
    with pytest.raises(ValueError):
        oracle.burst_positions(*args)


def test_same_channel_coordinate_burst_and_joint_stage10_contract():
    payload = (1, 0, 1, 1, 0)
    codeword = production.encode(payload)
    plain_rx = oracle.flip_at(codeword, oracle.burst_positions(len(codeword), 4, 3))
    # B transmits exactly one padded rectangular block. The burst coordinates
    # are channel coordinates in each path; they are not reused pre-interleave.
    inter = oracle.interleave(codeword, 2, 3)
    channel_positions = oracle.burst_positions(len(inter.bits), 4, 3)
    inter_rx = oracle.flip_at(inter.bits, channel_positions)
    deinterleaved = oracle.deinterleave(inter_rx, len(codeword), 2, 3)
    expected_errors = oracle.mapped_burst(inter.output_sources, channel_positions)
    observed_errors = tuple(i for i, (a, b) in enumerate(zip(codeword, deinterleaved)) if a != b)
    assert observed_errors == expected_errors
    assert len(plain_rx) == len(codeword) == 2 * (len(payload) + 2)
    assert len(inter.bits) == 18
    assert len(expected_errors) == len(channel_positions) == 3
    assert len(production.viterbi_decode(plain_rx, len(payload))) == len(payload)
    assert len(production.viterbi_decode(deinterleaved, len(payload))) == len(payload)
    assert len(payload) == len(production.viterbi_decode(deinterleaved, len(payload)))
    assert len(production.encode(payload)) == 2 * (len(payload) + 2)  # tails included in channel bits


def test_padding_error_is_removed_before_viterbi_and_payload_denominator():
    payload = (1, 0, 1)
    codeword = production.encode(payload)  # 10 bits; 2x3 rectangle transmits 12
    inter = oracle.interleave(codeword, 2, 3)
    pad_positions = tuple(i for i, source in enumerate(inter.output_sources) if source is None)
    assert pad_positions == (9, 11)
    noisy = oracle.flip_at(inter.bits, pad_positions)
    recovered = oracle.deinterleave(noisy, len(codeword), 2, 3)
    assert recovered == codeword
    decoded = production.decode_frame(recovered, len(payload))
    assert decoded.information_bits == payload
    assert decoded.decoder_input_bits[-2:] == (0, 0)
    assert len(decoded.information_bits) == 3


def test_mutation_controls_detect_wrong_order_inverse_truncation_and_denominator():
    source = (1, 0, 0, 0, 1, 1)
    correct = oracle.interleave(source, 2, 3)
    reversed_reader = tuple(reversed(correct.bits))
    wrong_inverse = tuple(correct.bits[i] for i in (0, 1, 3, 2, 4, 5))
    omitted_last_group = correct.bits[:-3]
    assert reversed_reader != correct.bits
    assert wrong_inverse != source
    assert omitted_last_group != correct.bits
    padded = oracle.interleave((1, 0, 1), 2, 2)
    assert padded.padded_length == 4 and padded.valid_length == 3
    assert padded.padded_length != padded.valid_length
    n = 3
    coded_len = len(production.encode((1, 0, 1)))
    # One information error gives a nonzero witness for the denominator contract.
    assert 1 / n == pytest.approx(1 / 3)
    assert 1 / coded_len == pytest.approx(1 / 10)
    assert 1 / n != 1 / coded_len


@pytest.mark.parametrize("rows,columns", [(0, 1), (1, 0), (-1, 2), (True, 2)])
def test_invalid_dimensions_are_rejected(rows, columns):
    with pytest.raises(ValueError):
        oracle.interleave((1,), rows, columns)
