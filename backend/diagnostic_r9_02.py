"""R9-02 Diagnostic: Verify exact np.ones(2) input reaches the function"""
import numpy as np
from bpsk_simulator import BPSKSimulator

def test_case1_trace():
    """Original case 1: np.ones(2) with string threshold '0.5'"""
    print("=== Case 1: String threshold ===")
    sim = BPSKSimulator(42)
    rx_signals = np.ones(2)

    print(f"Input rx_signals type: {type(rx_signals)}")
    print(f"Input rx_signals value: {rx_signals}")
    print(f"Input rx_signals repr: {repr(rx_signals)}")
    print(f"Input rx_signals is np.ndarray: {isinstance(rx_signals, np.ndarray)}")
    print(f"Input rx_signals.dtype: {rx_signals.dtype}")
    print(f"Input rx_signals.shape: {rx_signals.shape}")

    threshold = '0.5'
    print(f"Threshold type: {type(threshold)}")
    print(f"Threshold value: {repr(threshold)}")

    try:
        result = sim.demodulate_bpsk_with_threshold(rx_signals, threshold)
        print(f"ERROR: Should have raised ValueError, got: {result}")
    except ValueError as e:
        print(f"[OK] Correctly raised ValueError: {e}")
    print()

def test_case2_trace():
    """Original case 2: np.ones(2) with object-dtype threshold"""
    print("=== Case 2: Object dtype threshold ===")
    sim = BPSKSimulator(42)
    rx_signals = np.ones(2)

    print(f"Input rx_signals type: {type(rx_signals)}")
    print(f"Input rx_signals value: {rx_signals}")
    print(f"Input rx_signals repr: {repr(rx_signals)}")
    print(f"Input rx_signals is np.ndarray: {isinstance(rx_signals, np.ndarray)}")
    print(f"Input rx_signals.dtype: {rx_signals.dtype}")
    print(f"Input rx_signals.shape: {rx_signals.shape}")

    threshold = np.array(.5, dtype=object)
    print(f"Threshold type: {type(threshold)}")
    print(f"Threshold value: {repr(threshold)}")
    print(f"Threshold dtype: {threshold.dtype}")
    print(f"Threshold shape: {threshold.shape}")

    try:
        result = sim.demodulate_bpsk_with_threshold(rx_signals, threshold)
        print(f"ERROR: Should have raised ValueError, got: {result}")
    except ValueError as e:
        print(f"[OK] Correctly raised ValueError: {e}")
    print()

if __name__ == "__main__":
    test_case1_trace()
    test_case2_trace()
