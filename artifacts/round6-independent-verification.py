#!/usr/bin/env python3
"""
Round6 独立验证脚本
验证全部12项失败是否已修复
"""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'backend'))

import numpy as np
from bpsk_simulator import BPSKSimulator
from main import SimulationRequest, FaultDiagnosisRequest
from pydantic import ValidationError

def test_category_1_scalar_type_bypass():
    """类别1：_safe_scalar_to_float 绕过（4项）"""
    S = BPSKSimulator(42)
    results = []

    # 1.1: 字符串 '0.5'
    try:
        S.demodulate_bpsk_with_threshold([1.0, -1.0], '0.5')
        results.append(('1.1', False, 'String accepted'))
    except ValueError as e:
        if 'threshold must be' in str(e).lower() or 'string' in str(e).lower():
            results.append(('1.1', True, 'String rejected'))
        else:
            results.append(('1.1', False, f'Wrong error: {e}'))
    except Exception as e:
        results.append(('1.1', False, f'Unexpected: {type(e).__name__}'))

    # 1.2: object dtype 零维数组
    try:
        S.demodulate_bpsk_with_threshold([1.0, -1.0], np.array(0.5, dtype=object))
        results.append(('1.2', False, 'Object array accepted'))
    except ValueError as e:
        if 'threshold must be' in str(e).lower() or 'object' in str(e).lower():
            results.append(('1.2', True, 'Object array rejected'))
        else:
            results.append(('1.2', False, f'Wrong error: {e}'))
    except Exception as e:
        results.append(('1.2', False, f'Unexpected: {type(e).__name__}'))

    # 1.3: 复数
    try:
        S.demodulate_bpsk_with_threshold([1.0, -1.0], 0.5+0j)
        results.append(('1.3', False, 'Complex accepted'))
    except ValueError as e:
        if 'complex' in str(e).lower() or 'threshold must be' in str(e).lower():
            results.append(('1.3', True, 'Complex rejected'))
        else:
            results.append(('1.3', False, f'Wrong error: {e}'))
    except Exception as e:
        results.append(('1.3', False, f'Unexpected: {type(e).__name__}'))

    # 1.4: NaN
    try:
        S.demodulate_bpsk_with_threshold([1.0, -1.0], float('nan'))
        results.append(('1.4', False, 'NaN accepted'))
    except ValueError as e:
        if 'finite' in str(e).lower() or 'nan' in str(e).lower():
            results.append(('1.4', True, 'NaN rejected'))
        else:
            results.append(('1.4', False, f'Wrong error: {e}'))
    except Exception as e:
        results.append(('1.4', False, f'Unexpected: {type(e).__name__}'))

    return results

def test_category_2_string_array_typeerror():
    """类别2：字符串数组泄漏 TypeError（2项）"""
    S = BPSKSimulator(42)
    results = []

    # 2.1: demodulate_bpsk_with_threshold 接收信号
    try:
        S.demodulate_bpsk_with_threshold(np.array(['0','1']), 0)
        results.append(('2.1', False, 'String array accepted'))
    except ValueError as e:
        if 'numeric dtype' in str(e) or 'string' in str(e).lower():
            results.append(('2.1', True, 'String array rejected'))
        else:
            results.append(('2.1', False, f'Wrong ValueError: {e}'))
    except TypeError as e:
        results.append(('2.1', False, f'TypeError leaked: {e}'))

    # 2.2: 其他入口
    try:
        S.demodulate_bpsk(np.array(['1.0','-1.0'], dtype='U1'))
        results.append(('2.2', False, 'String array accepted in demodulate_bpsk'))
    except ValueError as e:
        results.append(('2.2', True, 'String array rejected'))
    except TypeError as e:
        results.append(('2.2', False, f'TypeError leaked'))

    return results

def test_category_3_numpy_integer_range():
    """类别3：NumPy 计数范围差异（2项）"""
    S = BPSKSimulator(42)
    results = []

    # 3.1: np.int64(10**16)
    try:
        S.diagnose_dc_offset(.5, np.int64(10**16), .1)
        results.append(('3.1', False, 'np.int64(10**16) accepted'))
    except ValueError as e:
        if 'exceeds' in str(e) or 'range' in str(e):
            results.append(('3.1', True, 'Large np.int64 rejected'))
        else:
            results.append(('3.1', False, f'Wrong error: {e}'))

    # 3.2: np.uint64(10**16)
    try:
        S.diagnose_dc_offset(.5, np.uint64(10**16), .1)
        results.append(('3.2', False, 'np.uint64(10**16) accepted'))
    except ValueError as e:
        if 'exceeds' in str(e) or 'range' in str(e):
            results.append(('3.2', True, 'Large np.uint64 rejected'))
        else:
            results.append(('3.2', False, f'Wrong error: {e}'))

    return results

def test_category_4_api_sample_size():
    """类别4：API sample_size 强制转换（4项）"""
    results = []

    # 4.1: sample_size=true
    try:
        req = SimulationRequest(eb_n0_db=10, n_bits=1000, sample_size=True)
        results.append(('4.1', False, f'bool True accepted as {req.sample_size}'))
    except ValidationError as e:
        if any('bool' in str(err).lower() for err in e.errors()):
            results.append(('4.1', True, 'bool True rejected'))
        else:
            results.append(('4.1', False, f'Wrong validation error'))

    # 4.2: sample_size=false
    try:
        req = SimulationRequest(eb_n0_db=10, n_bits=1000, sample_size=False)
        results.append(('4.2', False, f'bool False accepted as {req.sample_size}'))
    except ValidationError as e:
        if any('bool' in str(err).lower() for err in e.errors()):
            results.append(('4.2', True, 'bool False rejected'))
        else:
            results.append(('4.2', False, f'Wrong validation error'))

    # 4.3: sample_size=500.9
    try:
        req = FaultDiagnosisRequest(eb_n0_db=10, n_bits=1000, sample_size=500.9)
        results.append(('4.3', False, f'float 500.9 accepted as {req.sample_size}'))
    except ValidationError as e:
        if any('float' in str(err).lower() or 'integer' in str(err).lower() for err in e.errors()):
            results.append(('4.3', True, 'float rejected'))
        else:
            results.append(('4.3', False, f'Wrong validation error'))

    # 4.4: sample_size="500"
    try:
        req = SimulationRequest(eb_n0_db=10, n_bits=1000, sample_size="500")
        results.append(('4.4', False, f'string "500" accepted as {req.sample_size}'))
    except ValidationError as e:
        if any('string' in str(err).lower() or 'integer' in str(err).lower() for err in e.errors()):
            results.append(('4.4', True, 'string rejected'))
        else:
            results.append(('4.4', False, f'Wrong validation error'))

    return results

if __name__ == '__main__':
    print("=" * 70)
    print("Round6 独立验证 - 全部 12 项失败")
    print("=" * 70)

    all_results = []

    print("\n[类别1] _safe_scalar_to_float 绕过 (4项)")
    cat1 = test_category_1_scalar_type_bypass()
    all_results.extend(cat1)
    for test_id, passed, msg in cat1:
        status = "PASS" if passed else "FAIL"
        print(f"  {status} {test_id}: {msg}")

    print("\n[类别2] 字符串数组泄漏 TypeError (2项)")
    cat2 = test_category_2_string_array_typeerror()
    all_results.extend(cat2)
    for test_id, passed, msg in cat2:
        status = "PASS" if passed else "FAIL"
        print(f"  {status} {test_id}: {msg}")

    print("\n[类别3] NumPy 计数范围差异 (2项)")
    cat3 = test_category_3_numpy_integer_range()
    all_results.extend(cat3)
    for test_id, passed, msg in cat3:
        status = "PASS" if passed else "FAIL"
        print(f"  {status} {test_id}: {msg}")

    print("\n[类别4] API sample_size 强制转换 (4项)")
    cat4 = test_category_4_api_sample_size()
    all_results.extend(cat4)
    for test_id, passed, msg in cat4:
        status = "PASS" if passed else "FAIL"
        print(f"  {status} {test_id}: {msg}")

    # 总结
    total = len(all_results)
    passed = sum(1 for _, p, _ in all_results if p)
    failed = total - passed

    print("\n" + "=" * 70)
    print(f"总计: {passed}/{total} 通过, {failed}/{total} 失败")
    print("=" * 70)

    sys.exit(0 if failed == 0 else 1)

