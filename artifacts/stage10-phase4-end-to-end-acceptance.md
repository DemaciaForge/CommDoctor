# CommDoctor Stage10 Phase 4 独立端到端验收与发布质量检查

日期：2026-10-25（Asia/Shanghai）  
仓库：`D:\CommDoctor\projects\CommDoctor-main`  
分支：`main`  
验收范围：Stage10 Phase 3 从实验参数输入、后端编码与 AWGN 信道、Viterbi 译码、BER 统计到前端展示和教学复盘的独立复核。

## 结论

本轮未发现 P0 或 P1 缺陷。算法契约、能量口径、BER 分母、API 返回值、前端主流程和教学复盘均通过本次独立核验；Stage01–Stage09 定向回归、完整后端测试、前端 lint、TypeScript/生产构建和 `git diff --check` 均通过。Stage10 具备进入下一阶段/发布验收的条件。

仍有跨浏览器/真实设备覆盖、专门压力基准和工具化 UI critique 未完成，均不影响当前主流程交付，列为 P2 或 P3。

## 初始 Git 状态与范围纪律

本轮开始前实际核对结果：

- 当前分支：`main`。
- 本地 `HEAD`：`2fcd5c9600d99b4eaa32e330446c54ed988f0a5e`。
- `origin/main`：`2fcd5c9600d99b4eaa32e330446c54ed988f0a5e`。
- GitHub 远端 `refs/heads/main`：`2fcd5c9600d99b4eaa32e330446c54ed988f0a5e`。
- tracked 工作区和暂存区：干净。
- 本轮开始前已有未跟踪项目：`.agents/`、`.codex/`、`AGENTS.md`、`artifacts/stage01-07-uiux-audit-2026-10-23.md`、`artifacts/stage02-p2-round15-browser-acceptance.md`、`artifacts/stage08-timing-synchronization-proposal.md`、`artifacts/stage09-multipath-equalization-proposal.md`、`artifacts/stage10-channel-coding-proposal.md`、`artifacts/stage10-phase1-mathematical-oracle.md`、`backend/test_stage10_mathematical_oracle.py`、`backend/tests/oracles/`、`design-system/`。

已阅读 `AGENTS.md`、Stage10 Phase 1/2/3 报告、Phase 1 Oracle、`backend/convolutional_coding.py`、Stage10 API 和 `frontend/src/Stage10CodingApp.tsx`。本轮没有修改生产源码、既有测试、Oracle、配置或依赖，没有执行 `git add`、`commit`、`push`、`reset`、`checkout`、`restore` 或删除操作。

## 算法、能量和 BER 契约

### 编码器与 Viterbi

- 生产编码器固定为约束长度 `K=3`、生成多项式八进制 `(7,5)`、码率 `R=1/2`，状态为四状态 trellis。
- 状态从零开始，每个输入位输出顺序为 `(g0,g1)`；信息序列后追加两个零尾位，编码长度为 `2*(N+2)`，终态回到零。
- Viterbi 使用逐时刻四状态动态规划和 Hamming 分支度量，初态和终态均约束为零；相同路径度量按已锁定规则选择数值更小的前驱状态。
- 完整回溯后确认末两个译码输入为零尾位，并剔除尾位，返回长度为 `N` 的信息序列。
- 使用 Phase 1 Oracle 和生产测试复核了 `N=1..6` 全部短帧组合、无噪声回译、单码位翻转最优路径及平局前驱规则；结果与 Oracle 一致。

### AWGN 与能量公平性

- 信息位能量 `Eb_info=1`；未编码 BPSK 符号能量为 `1`，编码符号能量为 `R*Eb=0.5`。
- `N0=Eb/10^(Eb/N0/10)`，实值噪声方差为 `N0/2`，标准差为其平方根。0 dB 手工核对得到方差 `0.5`，与生产计算一致。
- 编码增加的尾位和冗余符号没有增加原始信息位能量预算；未编码和编码链路使用相同信息位 Eb/N0，并以独立、可复现的随机流生成噪声。
- 相同参数和 seed 的请求返回完全一致的输入比特、接收样本、硬判决、译码结果和统计字段；改变比特数、Eb/N0 或 seed 会产生对应变化。

### BER 统计

生产结果的三个统计口径均与手工构造核对一致：

| 统计项 | 误码比较对象 | 有效分母 |
| --- | --- | ---: |
| 未编码信息 BER | 原始信息位 vs 未编码硬判决 | `N` |
| 编码接收 BER | 全部编码码位（含两个尾位）vs 编码信道硬判决 | `2*(N+2)` |
| 译码后信息 BER | 原始信息位 vs Viterbi 信息输出 | `N` |

零误码时 BER 为 `0`；尾位不进入译码后信息 BER。

## 真实 HTTP API 验收

实际启动 FastAPI 服务于 `http://127.0.0.1:8001`，请求路径为 `POST /api/stage10/experiments`。接口是无状态的单次实验接口，没有实验资源 ID，因此“不存在的实验 ID”行为不适用。

### 合法请求与响应

- 默认请求 `{"n_information_bits":256,"eb_n0_db":4,"seed":2026}` 返回 HTTP `200`。关键结果为：未编码 `4/256`，编码接收 `31/516`，译码后信息 `1/256`；编码符号能量 `0.5`；噪声方差约 `0.1990536`；尾位 `[0,0]`。
- 较短合法帧、较长合法帧（包括关闭详情时的最大规模）、不同 Eb/N0 和不同 seed 均返回 HTTP `200`，长度字段、BER 分母和响应结果与直接调用生产 `run_experiment` 一致。
- 相同参数和 seed 重复请求的响应内容一致，证明规定范围内的可复现性。
- `include_details=true` 的完整细节请求在 `N<=256` 时成功；超过 256 位时被限制，避免超大 JSON 详情。

### 非法与边界请求

以下实际请求均返回 HTTP `422 Unprocessable Entity`，且响应没有内部堆栈或敏感信息：

- 信息比特数小于 1、超过 4096、非整数或布尔值。
- Eb/N0 超出 `-10..30 dB`、非数值、NaN/Infinity。
- seed 超出 `0..2^32-1`、非整数或布尔值。
- 缺失字段、错误类型、未知字段、错误的 `include_details` 类型。
- 空体、畸形 JSON、非对象 JSON、错误/缺失 JSON Content-Type、非法 UTF-8，以及超限的完整详情请求。

请求日志中合法用例为 `200`，上述验证用例为 `422`；未观察到意外 `500`。

## 真实浏览器端到端验收

使用 Codex In-app Browser 打开 `http://127.0.0.1:5174/#/stage10`，通过页面表单而非直接改 API 响应完成以下步骤：

1. 输入合法信息比特数、Eb/N0 和 seed，运行默认实验。
2. 确认页面显示真实实验结果、三类 BER、码字长度、尾位数量、编码符号能量、噪声方差、接收样本和 Viterbi 输出。
3. 查看教学复盘，确认文本引用本轮实际误码数、分母、编码冗余、路径度量、尾位和有限样本限制；复盘没有把单次结果表述为编码必然改善。
4. 修改 Eb/N0 和 seed 后重新运行，确认结果与噪声参数更新。
5. 打开完整细节并输入 `257` 位，页面在发起请求前显示明确错误：“完整比特细节最多支持 256 个信息位”，没有伪造结果。
6. 通过公共导航从 Stage10 返回 Stage01，再回到 Stage10；刷新、后退和前进导航均完成，页面状态和错误提示正常。

页面实际显示了默认实验的 `4/256`、`31/516`、`1/256`，并显示码长 `516`、编码符号能量 `0.5` 和约 `0.1991` 的噪声方差。最终浏览器日志没有 error/warn；初始页面出现过测试环境 Statsig 初始化提示，未影响 Stage10 操作。

## 响应式、可访问性与状态

在真实浏览器中分别检查 375 px、768 px 和 1440 px 宽度：未观察到横向溢出，表单、按钮、统计卡片、图表和长序列预览保持可操作和可读。Tab 键移动时可见焦点环；表单使用关联标签，失败状态使用可见错误区域，运行中按钮显示加载状态，成功状态显示结果，失败后保留输入值。

未进行独立物理设备触控测试，也未覆盖其他浏览器内核。

## 自动化与质量门禁

以下命令均在本轮重新执行，数字为本次实际结果：

| 检查 | 结果 |
| --- | --- |
| Stage10 API + 生产核心 + Phase 1 Oracle 专项 | `41 passed` |
| Stage08/09 定向回归 | `31 passed` |
| 完整后端 pytest | `590 passed, 5 warnings` |
| `npm run lint` | 通过 |
| TypeScript 检查与 `npm run build` | 通过 |
| `git diff --check` | 通过 |

5 个 warning 为既有 NumPy 溢出边界测试和 httpx 弃用提示；没有影响 Stage10 核心行为，也没有为清除无关 warning 修改源码。

## 缺陷分级与未验证项目

### P0/P1：未发现

没有发现编码/译码错误、能量预算错误、BER 分母错误、API 与生产模块不一致、关键流程失败、Stage01–Stage09 回归、严重输入验证/资源限制问题或伪造教学结果。

### P2：记录但不阻断发布

- 未覆盖独立浏览器内核、物理移动设备和触控输入；建议后续在发布矩阵中补充。
- 未执行专门的并发/压力基准；当前请求边界和 `4096` 位规模限制已验证，建议后续发布前按部署容量补充压测。
- Impeccable 的 `audit`/`critique` 工具在本环境返回 `Unknown command`，因此工具化 UI critique 未完成；本轮仍完成了浏览器渲染、交互、响应式和键盘焦点实测。

### P3：明确暂缓

批量性能曲线、软判决 Viterbi、可配置码族和实验历史持久化不属于本轮发布门槛。

### 未验证项目

除上述跨浏览器/真实设备、压力基准和 Impeccable 工具化检查外，没有将历史报告数字当作本轮证据；所有本报告中的通过数字、HTTP 状态和浏览器结果均来自本轮实际执行。

## 最终 Git 状态

报告写入后重新检查：tracked 文件和暂存区仍干净；本轮唯一新增路径为 `artifacts/stage10-phase4-end-to-end-acceptance.md`。此前已有的未跟踪文件清单保持原样，没有被覆盖、删除或纳入暂存区。`git diff --check` 仍通过。

本轮不提交、不推送，后续如需修复应另开定点变更和验收轮次。
