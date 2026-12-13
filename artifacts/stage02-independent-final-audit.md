# CommDoctor 阶段02第三轮独立最终复验报告

**STAGE02 FINAL FAIL — DO NOT COMMIT**

- 审计日期：2026-10-16，Asia/Shanghai（UTC+08:00）；开始约16:59，完成时间见末尾完整性记录。
- 项目：`D:\CommDoctor\projects\CommDoctor`。
- HEAD：`86f3c101a8c72a5fb91462cc7f054a2e0e0062ab`。
- 本轮为只读审计：没有修改源码、测试、README或配置，没有commit、stage及任何禁止的Git操作。按用户指定路径更新本报告，是唯一项目文件写入；临时脚本、独立断言、原始日志及构建副本均在项目之外。
- 证据目录：`D:\CommDoctor\artifacts\stage02-third-audit-20261016`。旧版本审计报告另存为该目录的 `previous-audit-report.md`。

## 1. 放行结论

现有165项测试确实全部执行并通过，但五组P2均仍存在未覆盖的入口，另有两个独立发现：BER数组广播错误、负随机种子HTTP状态不符合本轮契约。全部按P2列出，均需回炉。本轮未发现新的P0/P1。

| 检查 | 结果 |
|---|---|
| 阶段01 | 91/91 PASS；原测试逐字节等同HEAD，8个原数学方法AST不变 |
| 阶段02 | 74/74 PASS；数学48项、API26项 |
| 全量 | 165/165 PASS；实际收集165项，无skip/xfail |
| P2-1 非有限数组 | FAIL：DC注入信号、发送比特等仍漏检 |
| P2-2 空输入 | FAIL：空发送比特仍返回NaN BER |
| P2-3 诊断样本数 | FAIL：Python True被接受为1 |
| P2-4 有限值溢出 | FAIL：DC加法、诊断方差仍可输出Infinity |
| P2-5 complex | FAIL：NumPy复数标量与object数组仍可绕过 |
| 新P2：数组形状 | FAIL：广播产生错误BER，最高已复现3.0 |
| API非法用户输入 | 已测异常数值等为422；负seed为400，整体FAIL |
| 真实RuntimeError | PASS：三个端点、两种传输均为合法JSON 500 |
| P1建议门限闭包 | PASS：原TSX按钮实际请求使用suggested_threshold |
| 3σ数学与反事实 | PASS |
| 10dB固定参考实验 | PASS：误码数0 / 962 / 0；独立计算一致 |
| TypeScript / Build / Lint | PASS / PASS / PASS（完整外部副本） |
| 测试回归能力 | 五类保护及错误公式均被现有测试捕获；边界覆盖不足 |
| Git及文件完整性 | HEAD、暂存、源码及测试均保持；只更新指定报告 |

“现有测试PASS”与“满足完整验收契约”是分别验证的结果。不能据165/165推断最终放行。

## 2. 环境

Windows 11 10.0.26200，Python 3.12.10（项目 `backend\venv\Scripts\python.exe`）。NumPy 2.1.3、SciPy 1.14.1、pytest 8.3.3、FastAPI 0.115.5、Starlette 0.41.3、Pydantic 2.9.2、HTTPX 0.27.2、Uvicorn 0.32.1。

前端使用既存便携Node `D:\CommDoctor\tools\nodejs\node.exe` v24.21.0、npm 11.19.0、既有锁定依赖；实际Vite版本8.3.4。没有安装或升级依赖。

Python运行使用 `-B` / `PYTHONDONTWRITEBYTECODE=1`，pytest禁用cacheprovider。分组测试隔离外部pytest插件；另在项目根目录保留默认插件自动加载完整运行，仍165/165。已安装pytest11插件只有anyio，无项目自定义插件。

## 3. 初始Git及污染基线

初始暂存区为空。未暂存修改为：

```text
README.md
backend/bpsk_simulator.py
backend/main.py
frontend/src/main.tsx
```

初始untracked共10项：

```text
PHASE02_FINAL_VERIFICATION.md
PHASE02_FIX_REPORT.md
PHASE02_P2_ROUND2_REPORT.md
artifacts/stage02-independent-final-audit.md
backend/run_helper.py
backend/run_tests.py
backend/test_fault_diagnosis.py
backend/test_fault_diagnosis_api.py
frontend/src/FaultDiagnosis.css
frontend/src/FaultDiagnosisApp.tsx
```

跟踪文件差异为4 files changed, 593 insertions(+), 8 deletions(-)。内容与阶段02实现及报告所述本轮修复范围相符；Git差异本身无法证明Claude作者身份或拆分具体轮次。工作区本来就不应clean，本报告不以既存业务修改判失败。

既存 `.pytest_cache/`、`backend/.pytest_cache/`、`backend/__pycache__/`、`backend/venv/`、`frontend/dist/`、`frontend/node_modules/` 均已记录。两个run脚本也在审计开始前存在。因此不能声称初始目录没有辅助脚本、缓存或构建产物；没有发现这些产物被跟踪，未作任何清理。

对排除 `.git`、依赖目录 `node_modules` 和 `venv` 后的69个文件建立SHA-256基线，覆盖源码、测试、原报告、dist及现存Python/pytest缓存。更新报告前差异为零。

## 4. 测试执行及阶段01兼容

实际使用项目venv执行以下范围，均加 `-B`、`-p no:cacheprovider`：

```text
python -m pytest -q backend/test_bpsk_simulator.py backend/test_api.py backend/test_edge_cases.py backend/test_f03_f04_boundary.py
python -m pytest -q backend/test_fault_diagnosis.py backend/test_fault_diagnosis_api.py
python -m pytest -q backend
python -m pytest --collect-only -q backend
python -m pytest -q
```

| 范围 | 原始结果 |
|---|---|
| 阶段01 | 91 passed, 1 warning in 0.77s |
| 阶段02 | 74 passed, 2 warnings in 0.64s |
| 全量backend | 165 passed, 2 warnings in 0.79s |
| 收集 | 165 tests collected in 0.48s |
| 根目录、默认插件 | 165 passed, 2 warnings in 0.76s |

warning是Starlette/AnyIO弃用提示和已有overflow回归触发的NumPy RuntimeWarning；没有设置filterwarnings掩盖它们。阶段01四个测试与HEAD逐字节一致，未降低断言。原 `__init__`、`generate_bits`、`modulate_bpsk`、`add_awgn`、`demodulate_bpsk`、`calculate_ber_theoretical`、`calculate_ber_measured`、`run_simulation` 的AST与HEAD一致。

前一轮报告61项阶段02测试，本轮增加 `TestP2EdgeCases` 13项，现为74；全量152→165。新增13项均收集和执行，也逐项在新进程单独运行，13/13通过。

## 5. P2逐项发现

下列直接调用均使用 `import numpy as np`、`s = BPSKSimulator(seed=42)`。位置均为本轮实际文件行号。除特别标明的HTTP问题外，均为底层公开数学函数的问题；不声称普通合法HTTP参数会自动生成这些异常数组。

### AUD3-01 / P2：非有限信号与发送比特仍漏检（P2-1 FAIL）

**根因与位置：** `backend/bpsk_simulator.py:207-215`仅检查dc_offset标量和原生complex dtype，没有检查signals有限性。`apply_custom_threshold:504-521`只检查rx_signals，完全不验证tx_bits，再传给 `calculate_ber_measured:154-155`。

**复现与实际结果：**

```python
s.add_dc_offset([1.0, np.nan], 0.5)   # array([1.5, nan])
s.add_dc_offset((1.0, np.inf), 0.5)   # array([1.5, inf])
s.add_dc_offset([1.0, -np.inf], 0.5)  # array([1.5, -inf])
s.apply_custom_threshold(np.array([0., np.nan]), np.array([-1., 1.]), 0.)
# {'ber': 0.5, 'n_errors': 1, 'threshold': 0.0}
```

发送比特中的±Infinity也得到同样貌似合法的0.5 BER；object NaN同样绕过。DC注入对float32/float64 ndarray、NumPy非有限标量、0维ndarray也没有拦截。

**期望：** 进入注入/比较/BER计算前明确拒绝非法信号或比特；发送比特遵循既有0/1整数/布尔数学约束。

**165项未阻止原因：** `TestBottomLevelNonFiniteRejection`检查了dc_offset参数，而非add_dc_offset的signals；apply测试只覆盖接收端数组。第二轮修复报告称四个函数均增加isfinite数组检查，与当前add_dc_offset实际源码不符。

**是否回炉：是。**

### AUD3-02 / P2：空发送比特仍产生NaN（P2-2 FAIL）

**根因与位置：** `calculate_ber_measured:154-155`除以 `len(tx_bits)`，没有检查非空及配对长度；apply入口只拒绝空接收数组。

```python
s.apply_custom_threshold(np.array([], dtype=int), np.array([1.]), 0.)
# {'ber': nan, 'n_errors': 0, 'threshold': 0.0}
s.calculate_ber_measured(np.array([]), np.array([]))
# (np.float64(nan), 0)
s.add_dc_offset([], .5)  # array([], dtype=float64)，也未拒绝
```

**期望：** 空实验数据明确拒绝，不产生NaN、Infinity或伪造有效BER。

**165项未阻止原因：** 三个新空数组测试只给rx_signals或mean输入传空，未给tx_bits传空，也未直接检查空BER。最小合法单样本的mean、门限解调、门限应用与诊断仍可正常工作。

**是否回炉：是。**

### AUD3-03 / P2：True被接受为诊断样本数（P2-3 FAIL）

**根因与位置：** `diagnose_dc_offset:275`使用 `isinstance(n_samples, (int, np.integer))`，没有排除Python bool。

```python
s.diagnose_dc_offset(.5, True, .3)
# 正常返回；evidence.n_samples == 1
# std_error == 1.044030650891055
```

**期望：** 真正的正整数样本数；True/False明确拒绝。False虽被正数校验拒绝，True仍绕过。

**边界实测：** 1、np.int64(1)、np.uint64(1)正常；-1、0、-10、1.0、10.0、1.5、NaN、±Infinity、np.bool_(True)、0维整数ndarray被拒绝。`10**100`无需分配样本，返回有限SE约1.044030650891055e-50，不能无依据判非法；`10**400`在浮点转换时抛OverflowError，应识别计算表示边界，不建议任意业务上限。

**165项未阻止原因：** 新测试只检查0、-10、10.5，没有bool。

**是否回炉：是。**

### AUD3-04 / P2：有限输入仍可溢出（P2-4 FAIL）

**根因与位置：** `add_dc_offset:215`未验证加法结果；`diagnose_dc_offset:285-301`未保护noise_std平方、方差、SE和门限的有限性。

```python
s.add_dc_offset(np.array([1e308]), 1e308)  # array([inf])
s.diagnose_dc_offset(.5, 100, np.float64(1e308))
# evidence.std_error == inf
# evidence.threshold_3sigma == inf
# has_dc_offset == False，返回貌似正常的“无显著偏移”
s.diagnose_dc_offset(.5, 100, 1e308)
# Python float版本抛OverflowError，未转成明确参数错误
```

**期望：** 数学上有可表示结果时稳定计算，否则明确拒绝；不得输出非有限统计量或据其诊断。不能用nan_to_num伪造有限结果。

**已经修好的部分：** `calculate_rx_mean([1e308,1e308])`抛ValueError；`[1e308,-1e308]`返回正确0.0；单个±1e308均正常，合理正常范围结果没有漂移。源码无nan_to_num。

**165项未阻止原因：** 唯一新增有限溢出测试仅覆盖mean求和溢出，没有覆盖DC加法或诊断方差，也没有比较Python/NumPy标量路径。

**是否回炉：是。**

### AUD3-05 / P2：NumPy复数标量及object绕过（P2-5 FAIL）

**根因与位置：** 门限174/504、偏移207、诊断267/269的标量白名单包含 `np.number`，其中包含NumPy复数；np.isfinite对有限复数为True。后续 `float(threshold)`、`float(rx_mean)`等丢弃虚部。array检查的np.iscomplexobj也无法识别object容器内的complex。

```python
s.apply_custom_threshold(np.array([0,1]), np.array([-1.,1.]), np.complex128(1+2j))
# 返回 threshold: 1.0，同时ComplexWarning：丢弃虚部
s.apply_custom_threshold(np.array([0,1]), np.array([-1.,1.]), np.complex128(1+0j))
# 仍接受，返回threshold 1.0
s.diagnose_dc_offset(np.complex64(1+2j), 100, .3)
# estimated_offset及suggested_threshold均为1.0，虚部丢弃
s.add_dc_offset(np.array([1.]), np.complex128(1+2j))
# 产生complex接收信号
s.add_dc_offset(np.array([1+2j], dtype=object), .5)
# array([(1.5+2j)], dtype=object)
```

`noise_std=np.complex64(1+2j)`也能进入复数平方、SE及比较，再转成实数证据；复杂度不是仅仅显示问题。tx_bits中的complex也可进入BER，`[1+0j]`可能直接获得BER=0。

**期望：** 所有实数模型入口拒绝Python/NumPy complex，包括零虚部、复数标量和object包装；转换前验证原始类型。

**已经修好的部分：** 四个目标函数的普通complex dtype信号数组均拒绝，mean/解调/apply的原生complex scalar信号也拒绝；Python complex门限本身被拒绝。object输入在mean/解调/apply接收端由isfinite抛TypeError，没有发生数值绕过，但错误来自NumPy ufunc，尚非统一显式dtype校验。

**165项未阻止原因：** 新complex测试集中在接收信号数组，零虚部仅测mean；没有np.complex64/128标量参数或object容器。

**是否回炉：是。**

### AUD3-06 / P2：发送/接收数组广播导致错误BER（新增）

**根因与位置：** `apply_custom_threshold:520-521`与 `calculate_ber_measured:154-155`未校验配对长度和维度，直接使用NumPy广播不等比较，再以发送数组第一维长度作分母。

```python
s.apply_custom_threshold(np.array([0]), np.array([1.,1.,1.]), 0.)
# {'ber': 3.0, 'n_errors': 3, 'threshold': 0.0}
s.apply_custom_threshold(np.array([0,1]), np.array([[-1.],[1.]]), 0.)
# {'ber': 1.0, 'n_errors': 2, 'threshold': 0.0}
# 对应一维正确配对原本为0误码
```

**期望：** 对支持的输入统一为明确的比特序列契约，并拒绝长度/维度不匹配；BER必须在[0,1]。

**165项未阻止原因：** 测试都由同一次仿真生成同形数组，未测广播及不同长度。

**是否回炉：是。**

### AUD3-07 / P2：非法seed返回400而非要求的422（新增API契约发现）

**根因与位置：** `main.py:154`的seed字段没有非负约束；`BPSKSimulator(seed=-1)`在NumPy中抛ValueError，`main.py:332-333`捕获为HTTP400。阶段01 `/api/simulate`在137、265-266也有同样既存行为，不把它描述为本轮引入的回归。

```http
POST /api/fault-diagnosis
Content-Type: application/json

{"eb_n0_db":10,"n_bits":100,"seed":-1}
```

**实际：** 400，合法JSON `{"detail":"Invalid parameters: expected non-negative integer"}`。TestClient和真实TCP均复现；两个仿真端点一致。

**期望：** 按本轮明确的“用户输入错误→422”契约返回422；内部RuntimeError继续500。

**165项未阻止原因：** 无负seed回归测试，seed错误绕过Pydantic范围校验，进入业务ValueError分支。

**是否回炉：是。** 这是状态及错误结构的一致性问题，不是新发现500或服务崩溃。

## 6. 数学内核全面扫描与合法类型

已检查整个数学内核所有方法及数值入口、mean/sum、噪声功率、平方、门限、bit转换和诊断路径，完成317组直接调用，结果保存在 `direct-probes.json`。

除上述阶段02目标，还确认原有阶段01直接接口存在历史未校验边界：`demodulate_bpsk`会将NaN比较成0并接受原生complex数组；`add_awgn`可传递非有限或complex信号；`run_simulation(..., eb_n0_db=np.nan)`可返回NaN信号/理论BER，-Infinity触发除零，极端有限Eb/N0可溢出。这些方法AST与HEAD一致，是既存局限；API受范围和非有限验证保护，未证明普通有效HTTP会触发。它们进一步说明“整个数学内核所有入口都安全”不能成立。

合法list、tuple、float32/float64 ndarray及单个有限样本，在mean/门限解调/DC注入/apply接收端均可正常处理。NumPy float32/64标量及有限0维信号数组亦正常；标量参数位置的0维ndarray会明确拒绝。诊断和门限标量支持正常NumPy实数。故障实验的np.float32 Eb/N0或offset会被其显式类型检查拒绝；没有把这种未声明支持类型强行纳入合法契约。

整数/布尔bit数组的阶段01语义保留：int64、uint64、uint8的0/1正常；浮点bit数组、object、complex及非二进制值由modulate在窄化前拒绝。apply绕过相同bit校验是AUD3-01/05的问题。没有发现本轮修复使既有阶段01合法类型回归。

dtype=object不应整体声称安全或合法：三个受保护接收端目前TypeError拒绝；DC注入和发送比特仍可绕过。所有支持类型应有明确拒绝/接受策略。

## 7. HTTP与RuntimeError独立验证

直接导入本轮源码，独立启动Uvicorn于127.0.0.1随机空闲端口63091，使用HTTPX真实TCP，并对同一app使用 `TestClient(raise_server_exceptions=False)`。结束后server线程正常停止，没有占用8000或连接未知既有服务。

156项已记录HTTP断言：每种传输72次422、2次400、3次500、1次200。另有有效实验创建和P1真实请求。严格JSON解析禁止非标准NaN/Infinity，全部响应为合法JSON，无Traceback。

已测三个端点中的NaN、±Infinity、±1e308、空数组字段、复数字符串/对象、嵌套非有限值、root NaN/Infinity/null/数组、非法JSON和UTF-8均422。两个仿真端点的非法n_bits（bool、负值、0、过小数值、非整数、非有限和巨大整数）均422。

原生Python/NumPy complex不是JSON数值，不能直接编码为合法JSON请求；本轮检验其可传输的字符串/对象表达，均拒绝，底层complex另行直接验证。API没有允许上传原始发送/接收数组的契约，不能将底层异常样本伪称为现有HTTP数组接口漏洞。

通过 `unittest.mock.patch.object` 令三个真实业务方法分别抛出 `RuntimeError('independent audit internal sentinel')`，确认mock实际调用，并自动恢复；三个端点在两种传输均500，响应为带detail的合法JSON，无traceback。当前契约允许detail包含异常描述；没有把该500误判为失败。

负seed是本轮已测用户输入状态唯一不符合422的路径，详AUD3-07；非法输入错误结构也因此是字符串detail而非验证错误列表。

证据：`api-probes.json`、`api_probe.py`。

## 8. P1建议门限闭包

阅读 `frontend/src/FaultDiagnosisApp.tsx:131-164,345-370`。建议按钮先把 `result.diagnosis.suggested_threshold`保存为局部suggestedValue，setState后，定时回调请求直接发送该局部值；没有再调用读取旧customThreshold的applyCustomThreshold。无useCallback依赖问题；仍有setTimeout，但不再导致旧state门限。

独立用现有TypeScript转译器在内存执行原始TSX，以最小React hook/JSX桩模拟重新渲染，找到原按钮回调；fetch实际发往上述独立Uvicorn，后端真实执行。没有修改TSX或固定返回数学结果。两次刻意将旧state设为错误值：

| DC | 旧customThreshold | suggested / 请求threshold / 后端返回threshold | 误码数 |
|---|---|---|---|
| +0.8 | -1.25 | 0.7870124722156866，三者相同 | 0 |
| -0.8 | +1.25 | -0.8129875277843135，三者相同 | 0 |

结论PASS。此证据验证实际源码handler到真实HTTP数学路径；没有声称进行浏览器点击、布局或React DOM端到端测试。证据 `p1_handler.cjs`、`p1-handler-results.json`。

## 9. 3σ数学独立验证

本模型随机等概率BPSK符号方差为1，噪声方差为sigma_n²，故接收样本均值标准误差为：

```text
noise_variance = 1 / (2 * 10**(EbN0_dB/10))
SE(mean) = sqrt((1 + noise_variance) / N)
threshold_3sigma = 3 * SE
has_offset = abs(rx_mean) > threshold_3sigma
```

这是以零均值为原假设的双侧诊断，不是把观测均值再加3σ作为判断自身的门限。均值±3σ的通用表达不应误套到这里。源码285-290与独立推导相符。

8dB、N=10000：noise_std=0.2815042799373673，SE=0.010388670076689583，3SE=0.03116601023006875。直接调用实测一致。现有两项公式回归测试均通过。

进程内分别把方差改为noise_std²（漏符号方差），或把SE改为noise_std/sqrt(N)，现有 `test_diagnosis_uses_correct_formula`均失败；独立纯公式测试仍通过。证明至少一项回归断言真实检查生产函数，不是只验证测试内部抄写的公式。

## 10. 固定参考实验实际数值

BPSK，Eb/N0=10dB，n_bits=10000，seed=42，DC offset=0.8。使用标准库math推导噪声、理论BER和SE，独立创建NumPy RNG生成bit与噪声，使用 `math.fsum`计算均值、独立比较计数。完整tx_bits和rx_with_fault数组与生产结果逐元素完全相等；两种HTTP路径重复确认0/962/0。

| 项目 | 实际结果 |
|---|---|
| noise_std | 0.22360679774997896 |
| normal BER / n_errors | 0.0 / 0 |
| with_fault BER / n_errors | 0.0962 / 962 |
| repaired BER / n_errors | 0.0 / 0 |
| rx_mean / suggested_threshold | 0.7870124722156866 |
| std_error | 0.010246950765959599 |
| threshold_3sigma | 0.030740852297878797 |
| theoretical BER（SciPy） | 3.872108215522035e-06 |
| theoretical BER（独立math.erfc） | 3.872108215522038e-06 |

误码计数要求精确相等；均值允许绝对误差1e-14，SE及3σ为1e-15，理论BER为1e-18。当前均值、SE及3σ与独立值相等，理论BER差约3.4e-21。没有发现正常参考漂移；0个实测错误与非零理论BER不矛盾。既有8dB参考2/1230/2及T=0.7的3误码回归也通过。

证据 `reference.json`、`probe.py`。

## 11. 测试质量与反事实

读取现有测试源码及配置，未发现skip、xfail、filterwarnings、项目pytest插件、条件环境变量绕过、固定生产返回或mock数学核心让正常测试通过。RuntimeError测试的mock仅用于异常契约。阶段01测试未改；阶段02正常数学测试直接调用核心。

对原数学模块AST在内存中定向移除检查，重新编译执行后运行原有74项阶段02测试；不落盘替换项目文件。各变体独立进程，不会互相污染：

| 进程内反事实 | 现有测试结果 |
|---|---|
| 删除数组非有限校验 | 6 failed, 68 passed |
| 删除空rx_array检查 | 3 failed, 71 passed |
| 删除n_samples检查 | 3 failed, 71 passed |
| 删除mean结果overflow保护 | 1 failed, 73 passed |
| 删除complex数组拒绝 | 5 failed, 69 passed |
| 错误方差公式，仅两项公式测试 | 1 failed, 1 passed |
| 错误SE公式，仅两项公式测试 | 1 failed, 1 passed |

现有74项倒序运行仍全部通过，新增13项分别独立运行仍全部通过。API测试使用模块级TestClient及生产内存cache，没有统一清空fixture，存在共享生产状态；但本轮倒序和独立执行没有发现依赖该状态或顺序才能通过的实例，不将其误报为已发生污染。缓存测试每次创建自己的11个实验验证FIFO。

测试文件约315-319行有重复except和pytest.fail后的不可达语句，属于质量瑕疵，未造成跳过失败或此轮结论。未发现测试造假证据。

测试回归保护有效，覆盖面仍不足：上述五类已有用例只保护被选中的入口。项目外编写14项基于本轮明确契约的独立断言，对7组发现运行，**14 failed**，全部暴露当前实现的遗漏；这些失败是审计发现，不包含在项目165项中，未修改项目测试以改变其结果。

证据 `mutants.py`、`mutant-*.txt`、`mutants-summary.json`、`isolated-p2-tests.json`、`test_independent_contract.py`、`independent-contract.txt`。

## 12. 前端最终检查

将完整frontend及现有依赖复制到项目外 `frontend-copy`，仅排除源根dist，不排除依赖内部dist。18个前端非依赖非产物文件逐字节相同。所有tsbuildinfo和新dist只写外部副本，原项目dist及缓存保留。

```text
node node_modules/typescript/bin/tsc -b --force    exit 0
npm run build                                    exit 0
npm run lint                                     exit 0
```

Build实际执行 `tsc -b && vite build`，18 modules transformed，输出JS约231.72kB，CSS约10.03kB；Lint为项目配置oxlint。原源码扫描未发现console.log、@ts-ignore、@ts-nocheck或显式any逃逸；项目编译配置的严格性未被擅自提高。结论为相同源码及已安装依赖在隔离副本通过，不声称重新安装依赖验证或浏览器完整交互验收。

证据 `typescript.txt`、`build.txt`、`lint.txt`、`frontend_checks.py`。

## 13. 最终Git与文件完整性

HEAD仍为 `86f3c101a8c72a5fb91462cc7f054a2e0e0062ab`；暂存区仍为空；4个已跟踪业务文件差异逐字节等同初始git diff；untracked路径集合等同初始。没有本轮commit、stage、修复或项目内临时文件。

本轮按用户要求只更新既存 `artifacts/stage02-independent-final-audit.md`。其余68个基线文件（包括源码、测试、README、配置、原dist和原Python/pytest缓存）SHA-256不变，无新增/删除项目文件。node_modules及venv未运行安装、构建或缓存写入操作；前端所有可写构建操作在外部完整副本。最终 `git diff --check`通过，仅LF/CRLF转换提示。

最终核验机器记录见项目外 `final-integrity.json` 及 `final-git-status.txt`。

## 14. 最终判定

AUD3-01至AUD3-07均需回炉；本轮不修复。必须补齐缺失的数学入口及API输入契约，并用针对这些反例的测试重新独立验收。不要因165项全绿而提交阶段02。

**STAGE02 FINAL FAIL — DO NOT COMMIT**

完整性核验完成时间：2026-10-16T17:10:36+08:00（Asia/Shanghai）。
