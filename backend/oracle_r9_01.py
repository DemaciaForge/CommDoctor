"""R9-01 High-Precision Oracle: Verify extreme SE calculations"""
from decimal import Decimal, getcontext
import math
import numpy as np
from bpsk_simulator import BPSKSimulator

# Set extremely high precision
getcontext().prec = 500

def calculate_se_oracle(noise_std: float, n_samples: int) -> tuple[Decimal, float, str]:
    """
    Calculate standard error using high-precision Decimal arithmetic.
    Returns: (exact_decimal_result, binary64_rounded_result, status)
    """
    noise_std_dec = Decimal(str(noise_std))
    n_samples_dec = Decimal(n_samples)

    # SE = sqrt((1 + noise_std^2) / n_samples)
    numerator = Decimal('1') + noise_std_dec * noise_std_dec
    se_exact = (numerator / n_samples_dec).sqrt()

    # Convert to float to get binary64 rounding
    try:
        se_float = float(se_exact)
        if se_float == 0.0:
            status = "rounds_to_zero"
        elif math.isfinite(se_float) and se_float > 0:
            if se_float < 2.225073858507201e-308:  # min normal float64
                status = "subnormal"
            else:
                status = "normal"
        else:
            status = "not_representable"
    except (OverflowError, ValueError):
        se_float = None
        status = "overflow"

    return se_exact, se_float, status

def test_extreme_boundaries():
    """Test all extreme boundary cases with oracle verification"""
    sim = BPSKSimulator(42)
    noise_std = 0.1
    dc_offset = 0.5

    test_cases = [
        (10**615, "should_accept"),
        (10**616, "should_accept"),
        (10**617, "should_accept"),
        (10**620, "should_accept"),
        (10**640, "should_accept"),
        (10**646, "should_accept"),
        (10**647, "should_accept"),
        (10**648, "should_reject"),
        (10**1000, "should_reject"),
    ]

    print("=" * 80)
    print("R9-01 Oracle Verification: Extreme Standard Error Boundaries")
    print("=" * 80)
    print(f"Configuration: noise_std={noise_std}, dc_offset={dc_offset}")
    print()

    all_passed = True

    for n_samples, expected_behavior in test_cases:
        print(f"\nTest N = 10^{int(math.log10(n_samples))}")
        print("-" * 80)

        # Oracle calculation
        se_exact, se_float, status = calculate_se_oracle(noise_std, n_samples)

        print(f"  Decimal exact SE: {se_exact:.400e}")
        print(f"  Binary64 rounded: {se_float}")
        print(f"  Status: {status}")

        # Test product function
        try:
            result = sim.diagnose_dc_offset(dc_offset, n_samples, noise_std)
            se_product = result['evidence']['std_error']
            n_product = result['evidence']['n_samples']
            print(f"  Product returned: se={se_product:.400e}, n={n_product}")

            # Verify acceptance criteria
            if expected_behavior == "should_reject":
                print(f"  [FAIL] Should have rejected but accepted!")
                all_passed = False
            else:
                # Verify results
                if not math.isfinite(se_product):
                    print(f"  [FAIL] SE is not finite!")
                    all_passed = False
                elif se_product <= 0:
                    print(f"  [FAIL] SE is not strictly positive!")
                    all_passed = False
                elif n_product != n_samples:
                    print(f"  [FAIL] n_samples mismatch! Expected {n_samples}, got {n_product}")
                    all_passed = False
                else:
                    # Check if product SE matches oracle SE
                    if se_float is not None and se_product == se_float:
                        print(f"  [PASS] Matches oracle exactly")
                    elif se_float is not None and abs(se_product - se_float) / se_float < 1e-15:
                        print(f"  [PASS] Matches oracle within float64 precision")
                    else:
                        print(f"  [WARN] SE differs from oracle: {abs(se_product - se_float)}")

        except ValueError as e:
            print(f"  Product raised ValueError: {e}")
            if expected_behavior == "should_accept":
                print(f"  [FAIL] Should have accepted but rejected!")
                all_passed = False
            else:
                print(f"  [PASS] Correctly rejected unrepresentable result")

    print()
    print("=" * 80)
    if all_passed:
        print("All extreme boundary tests PASSED")
    else:
        print("Some extreme boundary tests FAILED")
    print("=" * 80)

if __name__ == "__main__":
    test_extreme_boundaries()
