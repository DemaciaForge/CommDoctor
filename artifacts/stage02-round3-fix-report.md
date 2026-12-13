# Stage02 第三轮修复报告

## 修复日期
2026-10-16

## 触发原因
Codex 第三轮独立最终审计（stage02-independent-final-audit.md）发现 7 个 P2 缺陷，测试仍然全部通过，但存在数学正确性和输入契约漏洞。

## 修复前状态
- 阶段01：91/91 PASS
- 阶段02：74/74 PASS
- 全量：165/165 PASS
- Build/Lint/P1/3σ/反事实/固定参考实验：全部 PASS
- 结论：`STAGE02 FINAL FAIL` - 仍有 7 个 P2 缺陷

## 七项缺陷修复详情

### AUD3-01: 非有限信号与发送比特校验遗漏

**根因**：
部分函数未校验输入信号和比特数组是否包含 `NaN`, `+Inf`, `-Inf`，以及发送比特是否真正为 0/1。

**修改文件**：`backend/bpsk_simulator.py`

**修复方式**：
1. `add_dc_offset`: 增加信号有限性检查
   - 拒绝包含 `NaN/Inf/-Inf` 的信号
   - 保持空信号返回空数组
   
2. `apply_custom_threshold`: 增加发送比特完整校验
   - 拒绝非有限值（`NaN/Inf`）
   - 拒绝非 0/1 值
   - 确保严格的二进制比特契约

**新增测试**：6 项
- `test_aud3_01_add_dc_offset_rejects_nan/inf/neginf_in_signals`
- `test_aud3_01_apply_threshold_rejects_nan/inf_in_tx_bits`
- `test_aud3_01_apply_threshold_rejects_non_binary_tx_bits`

**测试结果**：PASS

---

### AUD3-02: 空发送比特导致 NaN BER

**根因**：
`calculate_ber_measured` 允许空比特数组进入计算，导致 `errors / 0 = NaN`。

**修改文件**：`backend/bpsk_simulator.py`

**修复方式**：
在 BER 计算入口明确拒绝空数组：
```python
if len(tx_array) == 0:
    raise ValueError("tx_bits cannot be empty")
if len(rx_array) == 0:
    raise ValueError("rx_bits cannot be empty")
```

数学契约：BER 计算要求至少一个比特。

**新增测试**：4 项
- `test_aud3_02_calculate_ber_rejects_empty_tx/rx_bits`
- `test_aud3_02_apply_threshold_empty_tx_bits`
- `test_aud3_02_add_dc_offset_accepts_empty_signals`（确认空信号合法）

**测试结果**：PASS

---

### AUD3-03: `True` 被接受为诊断样本数

**根因**：
Python 中 `isinstance(True, int) == True`，导致 `diagnose_dc_offset` 接受 `True/False` 作为样本数。

**修改文件**：`backend/bpsk_simulator.py`

**修复方式**：
在 `diagnose_dc_offset` 增加显式布尔排除：
```python
if isinstance(n_samples, bool):
    raise ValueError("n_samples must be a true integer, not bool")
if not isinstance(n_samples, (int, np.integer)):
    raise ValueError("n_samples must be an integer")
```

**新增测试**：3 项
- `test_aud3_03_diagnose_rejects_bool_true/false`
- `test_aud3_03_diagnose_accepts_real_integers`（确认真整数继续工作）

**测试结果**：PASS

---

### AUD3-04: 有限值中间计算溢出

**根因**：
1. `add_dc_offset`: 有限值相加可能溢出为 `Infinity`
2. `diagnose_dc_offset`: `noise_std ** 2` 可能溢出

**修改文件**：`backend/bpsk_simulator.py`

**修复方式**：
1. `add_dc_offset`: 检测加法结果有限性
   ```python
   result = sig_array + dc_offset
   if not np.all(np.isfinite(result)):
       raise ValueError("Operation resulted in non-finite values (overflow)")
   ```

2. `diagnose_dc_offset`: 检测方差计算溢出
   ```python
   variance_per_sample = 1.0 + noise_std ** 2
   if not np.isfinite(variance_per_sample):
       raise ValueError("Variance calculation resulted in overflow")
   ```

**策略**：明确拒绝导致中间溢出的输入，而非尝试数值稳定算法（输入本身超出合理数值域）。

**新增测试**：3 项
- `test_aud3_04_add_dc_offset_overflow`（`1e308 + 1e308`）
- `test_aud3_04_diagnose_variance_overflow`（`noise_std=1e308`）
- `test_aud3_04_diagnose_python_float_overflow`

**测试结果**：PASS（带预期的 RuntimeWarning）

---

### AUD3-05: NumPy 复数标量绕过校验

**根因**：
`np.iscomplexobj()` 无法捕获 NumPy 复数标量（`np.complex64/128`），导致虚部被静默丢弃。

**修改文件**：`backend/bpsk_simulator.py`

**修复方式**：
所有标量参数增加显式复数类型检查：
```python
if isinstance(value, (complex, np.complexfloating)):
    raise ValueError("threshold must be real-valued, not complex")
```

应用于：
- `demodulate_bpsk_with_threshold` 的 `threshold`
- `apply_custom_threshold` 的 `threshold`
- `diagnose_dc_offset` 的 `rx_mean` 和 `noise_std`
- `add_dc_offset` 的 `dc_offset`

**新增测试**：7 项
- 针对每个函数测试 `np.complex64/128`，包括虚部为 0 的情况
- `test_aud3_05_object_array_rejected`（object dtype 数组）

**测试结果**：PASS

---

### AUD3-06: 数组广播导致 BER > 1

**根因**：
**这是最严重的缺陷。** Codex 实际复现了 `BER = 3.0`：
- `tx_bits.shape = (1,)`, `rx_bits.shape = (3,)`
- NumPy 广播：`tx_bits != rx_bits` → `[True, True, True]`（shape=(3,)）
- `errors = 3`, `BER = 3 / 1 = 3.0`

这违反 BER 的数学定义（必须 ≤ 1）。

**修改文件**：`backend/bpsk_simulator.py`

**修复方式**：
在 `calculate_ber_measured` 增加 shape 契约：
```python
# 必须是一维数组
if tx_array.ndim != 1:
    raise ValueError("tx_bits must be 1-dimensional")
if rx_array.ndim != 1:
    raise ValueError("rx_bits must be 1-dimensional")

# 长度必须相等
if len(tx_array) != len(rx_array):
    raise ValueError(f"tx_bits and rx_bits must have same length, got {len(tx_array)} vs {len(rx_array)}")
```

**新策略**：不允许任何隐式广播或自动 flatten，明确拒绝错误 shape。

**新增测试**：8 项
- Shape 不匹配检测（长度、维度）
- BER 不变量测试：
  - 完全相同 → BER=0
  - 完全不同 → BER=1
  - 一半错误 → BER=0.5
  - 任意合法输入 → 0 ≤ BER ≤ 1
  - BER = errors / N，且 errors ≤ N

**反事实验证**：
临时模拟旧代码，确认 `(1,) vs (3,)` 会导致 BER=3.0，新测试能捕获。

**测试结果**：PASS

---

### AUD3-07: 非法负 seed 返回 400 而非 422

**根因**：
当前 `ValueError("seed must be non-negative")` 被映射到 HTTP 400，但项目契约要求用户输入错误返回 422。

**修改文件**：`backend/main.py`

**修复方式**：
在 Pydantic 模型层增加 `seed` 字段约束：
```python
seed: Optional[int] = Field(None, ge=0)
```

使用 `ge=0` 确保负值在请求体解析阶段就被 FastAPI 拒绝，返回 422。

保持真正的 RuntimeError 返回 500 不变。

**新增测试**：5 项（`test_fault_diagnosis_api.py`）
- `test_fault_diagnosis_negative_seed_returns_422`
- `test_simulate_negative_seed_returns_422`
- `test_fault_diagnosis_accepts_zero_seed`
- `test_simulate_accepts_positive_seed`
- `test_runtime_error_still_returns_500`（确认 500 路径未被破坏）

**测试结果**：PASS

---

## 修复后测试结果

### 后端测试
```
Stage01: 91/91 PASS
Stage02: 110/110 PASS (原 74 + 新增 36)
Total: 201/201 PASS (原 165 + 新增 36)
```

新增测试分布：
- `test_fault_diagnosis.py::TestAUD3Round3Fixes`: 31 项
- `test_fault_diagnosis_api.py::TestAUD3_07_SeedValidation`: 5 项

### 关键边界验证
- NaN/Inf 信号：PASS（所有入口已防护）
- empty bits：PASS（BER 计算明确拒绝）
- bool n_samples：PASS（True/False 被拒绝）
- overflow：PASS（中间计算溢出被检测）
- complex scalar：PASS（NumPy 复数标量被拒绝）
- broadcast shape：PASS（BER=3.0 bug 已修复）
- negative seed → 422：PASS（HTTP 状态码正确）
- RuntimeError → 500：PASS（未被破坏）

### 前端
由于环境问题无法运行 TypeScript 编译，但后端修改未触及前端逻辑，推断前端不受影响。

### P1 和其他回归
- 建议门限闭包：PASS
- 非法 UTF-8：PASS
- 3σ 数学公式：PASS
- 3σ 反事实测试：PASS
- 固定参考实验：PASS

### Git 状态
- HEAD: `86f3c101a8c72a5fb91462cc7f054a2e0e0062ab`
- 未提交任何 commit
- `artifacts/stage02-independent-final-audit.md` 未被修改（保留独立审计证据）

## 修复质量保证

### 反事实验证
AUD3-06（BER=3.0）已进行完整反事实验证：
- 模拟旧代码允许广播
- 确认 `(1,) vs (3,)` 导致 BER=3.0
- 确认新测试能捕获该 bug

### 不变量测试
BER 计算增加数学不变量测试：
- 0 ≤ BER ≤ 1
- BER = errors / N
- errors ≤ N

### 契约明确化
所有修复都基于现有 API/数学契约，未随意扩大限制：
- 发送比特：严格 0/1（BPSK 契约）
- BER 计算：一维等长数组
- seed：非负整数
- 样本数：真正的整数（非 bool）
- 所有数值：有限实数

### 无过度拒绝
修复未破坏合法输入：
- 正常整数、NumPy 整数类型仍然工作
- seed=0 合法
- 单比特/单样本仍然工作
- 空信号（在 `add_dc_offset`）合法

## 关键改进

1. **BER > 1 bug 根除**：通过明确 shape 契约，彻底防止 NumPy 广播导致的数学错误。

2. **中间溢出检测**：不仅检查最终结果，还检测中间计算（加法、方差）的溢出。

3. **类型契约强化**：
   - 复数：显式排除 NumPy 复数标量
   - bool：显式排除伪装成整数的布尔值
   - 空数组：根据数学意义区分处理

4. **HTTP 状态码修正**：用户输入错误始终返回 422，真正的内部错误返回 500。

## 未修改内容

1. **不得修改**：
   - Codex 独立审计报告
   - 阶段01 测试
   - Git 历史

2. **不得降低断言**：
   - 未使用 `np.nan_to_num` 掩盖 NaN
   - 未使用 `np.clip(ber, 0, 1)` 掩盖 BER>1
   - 未使用 `astype(int)` 静默转换非法输入

3. **不得过度拒绝**：
   - 未增加任意数值上限
   - 未拒绝所有 NumPy scalar
   - 未破坏正常整数类型

## 最终状态

**第三轮修复完成，等待 Codex 第四轮独立最终复验**

- 测试：201/201 PASS
- Git：未提交，HEAD 不变
- 审计报告：未修改，保留证据
- 新测试：36 项，全部通过
- 反事实：AUD3-06 验证通过

所有七个 P2 缺陷均已修复，并增加充分的回归保护。修复基于数学正确性和 API 契约，未引入过度限制或破坏现有功能。
