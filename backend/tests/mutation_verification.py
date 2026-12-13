#!/usr/bin/env python3
"""
Round7 变异测试验证脚本
验证回归测试能够检测到已修复缺陷的重新引入
"""
import subprocess
import sys
import shutil
from pathlib import Path

# 设置输出编码
sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')

def run_targeted_tests(test_names):
    """运行指定的测试"""
    backend_dir = Path(__file__).parent.parent
    # 使用 'or' 连接多个测试名
    k_expr = " or ".join(test_names)
    cmd = ["python", "-m", "pytest", "tests/test_round6_regression.py", "-v", f"-k={k_expr}"]
    result = subprocess.run(cmd, capture_output=True, text=True, cwd=backend_dir)
    return result.returncode, result.stdout + result.stderr

def mutate_experiment_string_params():
    """变异1：实验函数重新接受字符串 Eb/N0"""
    backend_dir = Path(__file__).parent.parent
    source_file = backend_dir / "bpsk_simulator.py"
    backup_file = backend_dir / "bpsk_simulator.py.mutation_backup"

    # 备份
    shutil.copy(source_file, backup_file)

    try:
        # 读取源码
        content = source_file.read_text(encoding='utf-8')

        # 找到 _safe_scalar_to_float 中的 str 检查
        # 注释掉字符串检查
        mutated = content.replace(
            '        if isinstance(value, str):\n            raise ValueError(f"{param_name} must be numeric, not string")',
            '        # MUTATION: str check disabled\n        if False:  # isinstance(value, str):\n            raise ValueError(f"{param_name} must be numeric, not string")'
        )

        # 写回
        source_file.write_text(mutated, encoding='utf-8')

        print("=== Mutation 1: String parameter check disabled ===")
        print("Target tests: test_string_eb_n0_rejected, test_string_dc_offset_rejected")

        # 运行目标测试
        code, output = run_targeted_tests([
            "test_string_eb_n0_rejected",
            "test_string_dc_offset_rejected"
        ])

        print(output)

        if code == 0:
            print("FAIL: Mutation escaped! Tests did not detect string params re-acceptance")
            return False
        else:
            print("PASS: Tests successfully detected mutation")
            return True

    finally:
        # 恢复
        shutil.move(backup_file, source_file)

def mutate_array_string_check():
    """变异2：apply_custom_threshold 重新接受字符串数组"""
    backend_dir = Path(__file__).parent.parent
    source_file = backend_dir / "bpsk_simulator.py"
    backup_file = backend_dir / "bpsk_simulator.py.mutation_backup"

    # 备份
    shutil.copy(source_file, backup_file)

    try:
        # 读取源码
        content = source_file.read_text(encoding='utf-8')

        # 注释掉 tx_bits 的 dtype kind 检查
        mutated = content.replace(
            "        # Round6修复：拒绝非实数dtype（字符串等）\n        if tx_array.dtype.kind not in ('i', 'u', 'f', 'b'):\n            raise ValueError(f\"tx_bits must have numeric dtype (got dtype={tx_array.dtype})\")",
            "        # Round6修复：拒绝非实数dtype（字符串等） (MUTATED: check disabled)\n        # MUTATION: dtype check disabled\n        pass"
        )

        # 写回
        source_file.write_text(mutated, encoding='utf-8')

        print("\n=== Mutation 2: Array string check disabled ===")
        print("Target test: test_unicode_tx_bits_rejected")

        # 运行目标测试
        code, output = run_targeted_tests(["test_unicode_tx_bits_rejected"])

        print(output)

        if code == 0:
            print("FAIL: Mutation escaped! Tests did not detect string array re-acceptance")
            return False
        else:
            print("PASS: Tests successfully detected mutation")
            return True

    finally:
        # 恢复
        shutil.move(backup_file, source_file)

def main():
    print("CommDoctor Round7 变异测试验证")
    print("=" * 60)

    results = []

    # Mutation 1
    results.append(("String param check", mutate_experiment_string_params()))

    # Mutation 2
    results.append(("String array check", mutate_array_string_check()))

    # 总结
    print("\n" + "=" * 60)
    print("Mutation Testing Summary:")
    for name, passed in results:
        status = "PASS" if passed else "FAIL"
        print(f"  {status}: {name}")

    all_passed = all(r[1] for r in results)
    if all_passed:
        print("\nAll mutations detected! Regression tests are effective.")
        return 0
    else:
        print("\nSome mutations escaped! Regression tests incomplete.")
        return 1

if __name__ == "__main__":
    sys.exit(main())
