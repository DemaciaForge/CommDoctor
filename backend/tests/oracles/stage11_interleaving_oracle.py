"""Independent index-set oracle for Stage11 block interleaving contracts.

This module deliberately knows nothing about production code.  A block is
written row-major into a rows-by-columns rectangle, then read column-major.
"""
from __future__ import annotations

from dataclasses import dataclass
import random
from typing import Iterable


def _bits(values: Iterable[int]) -> tuple[int, ...]:
    if isinstance(values, (str, bytes)):
        raise ValueError("bits must be an iterable of integer 0/1 values")
    try:
        result = tuple(values)
    except TypeError as exc:
        raise ValueError("bits must be iterable") from exc
    if any(type(bit) is not int or bit not in (0, 1) for bit in result):
        raise ValueError("bits must contain integer 0/1 values")
    return result


def _dimensions(rows: int, columns: int) -> tuple[int, int]:
    if type(rows) is not int or type(columns) is not int or rows < 1 or columns < 1:
        raise ValueError("rows and columns must be positive integers")
    return rows, columns


@dataclass(frozen=True)
class Interleaved:
    bits: tuple[int, ...]
    valid_length: int
    padded_length: int
    pad_count: int
    # For each transmitted output index, its original valid input index, or None for padding.
    output_sources: tuple[int | None, ...]


def interleave(values: Iterable[int], rows: int, columns: int) -> Interleaved:
    data = _bits(values)
    rows, columns = _dimensions(rows, columns)
    block = rows * columns
    size = ((len(data) + block - 1) // block) * block
    pad = size - len(data)
    padded = data + (0,) * pad
    result: list[int] = []
    sources: list[int | None] = []
    for base in range(0, size, block):
        # output column c, then row r addresses row-major input r*columns+c
        for c in range(columns):
            for r in range(rows):
                index = base + r * columns + c
                result.append(padded[index])
                sources.append(index if index < len(data) else None)
    return Interleaved(tuple(result), len(data), size, pad, tuple(sources))


def deinterleave(values: Iterable[int], valid_length: int, rows: int, columns: int) -> tuple[int, ...]:
    received = _bits(values)
    rows, columns = _dimensions(rows, columns)
    if type(valid_length) is not int or valid_length < 0:
        raise ValueError("valid_length must be a nonnegative integer")
    block = rows * columns
    expected = ((valid_length + block - 1) // block) * block
    if len(received) != expected:
        raise ValueError(f"interleaved sequence must contain exactly {expected} bits")
    restored: list[int] = []
    for base in range(0, expected, block):
        matrix = [0] * block
        cursor = 0
        for c in range(columns):
            for r in range(rows):
                matrix[r * columns + c] = received[base + cursor]
                cursor += 1
        restored.extend(matrix)
    return tuple(restored[:valid_length])


def burst_positions(sequence_length: int, start: int, length: int) -> tuple[int, ...]:
    for name, value in (("sequence_length", sequence_length), ("start", start), ("length", length)):
        if type(value) is not int:
            raise ValueError(f"{name} must be an integer")
    if sequence_length < 0 or start < 0 or length < 0:
        raise ValueError("sequence_length, start, and length must be nonnegative")
    if start > sequence_length or start + length > sequence_length:
        raise ValueError("burst must lie wholly inside the single-frame sequence")
    return tuple(range(start, start + length))


def seeded_burst_start(sequence_length: int, length: int, seed: int) -> int:
    if type(sequence_length) is not int or type(length) is not int or type(seed) is not int:
        raise ValueError("sequence_length, length, and seed must be integers")
    if length < 0 or length > sequence_length or sequence_length < 0:
        raise ValueError("burst length must fit in the sequence")
    if seed < 0:
        raise ValueError("seed must be nonnegative")
    return random.Random(seed).randrange(sequence_length - length + 1)


def flip_at(values: Iterable[int], positions: Iterable[int]) -> tuple[int, ...]:
    bits = _bits(values)
    indices = tuple(positions)
    if any(type(i) is not int or i < 0 or i >= len(bits) for i in indices):
        raise ValueError("flip position outside sequence")
    if len(set(indices)) != len(indices):
        raise ValueError("flip positions must be unique")
    changed = list(bits)
    for index in indices:
        changed[index] ^= 1
    return tuple(changed)


def mapped_burst(sources: tuple[int | None, ...], positions: Iterable[int]) -> tuple[int, ...]:
    """Map channel-coordinate flips back to valid pre-interleaver indices."""
    result = []
    for position in positions:
        if type(position) is not int or not 0 <= position < len(sources):
            raise ValueError("channel position outside sequence")
        source = sources[position]
        if source is not None:
            result.append(source)
    return tuple(sorted(result))
