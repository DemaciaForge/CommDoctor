# CommDoctor Stage12 Phase 4：独立最终验收与发布就绪评估

验收日期：2026-10-27（Asia/Shanghai）  
仓库：`D:\CommDoctor\projects\CommDoctor-main`  
目标分支：`main`  
验收类型：只读独立验收；本报告为本轮唯一新增文件

## 1. 结论

**PASS WITH LIMITATIONS**

Stage12 的核心软判决数学、配对公平性、信息位 BER 统计、API 限制、自动化回归、浏览器主要演示流程以及前端 lint、类型检查和生产构建均有本轮证据支持。未复现 P0/P1 缺陷。建议冻结 Stage12 并进入参赛提交准备；已验证功能足以完成核心演示。

限制是浏览器工具不能执行页面脚本，因此本轮没有取得三个视口的 `scrollWidth/clientWidth` 数值，也不能据此正式断言完全没有水平溢出或图表裁切；浏览器返回/前进快捷键操作未能确认路由历史变化。它们是验证缺口，不是已复现缺陷，不阻止核心参赛演示。不要把这些项目标成已通过。

## 2. 初始状态与仓库身份

- 当前分支：`main`。
- 本地 HEAD：`7d76573409a3cb1a94492e150d5a8e35f2302ddd`。
- 本地 `origin/main`：`7d76573409a3cb1a94492e150d5a8e35f2302ddd`。
- 远端：`https://github.com/DemaciaForge/CommDoctor.git`。
- 本轮 `git ls-remote ... refs/heads/main` 返回：`7d76573409a3cb1a94492e150d5a8e35f2302ddd`。
- 开始时 tracked 工作区与暂存区无差异。已有 `.agents/`、`.codex/`、`AGENTS.md`、多份 Stage 报告/Oracle/测试及 `design-system/` 均为未跟踪内容；全部保留。
- Phase 1、2、3 报告、Oracle、生产译码、API、前端页面与测试均存在。目标报告 `artifacts/stage12-phase4-independent-acceptance.md` 开始时不存在。

## 3. 数学 Oracle 与生产译码

检查了 `backend/tests/oracles/stage12_soft_viterbi_oracle.py`、其契约测试、Stage12 生产译码和测试、Stage10 编码/硬判决/能量约定，以及 Stage12 API/实验实现和测试。Oracle 使用独立标量 `(7,5)` 转移、枚举所有满足零尾终止的路径，并用 BPSK 符号平方欧氏距离打分；它不导入生产编码/译码模块。

源码核对结果：

- 生产软译码直接消费接收样本实数值，分支度量为候选 BPSK 符号的平方欧氏距离；按接收幅度和符号幅度共同缩放以处理极端有限值，逐步减去最小幸存度量不会改变最优路径。
- 每个目标状态比较相同度量时保留数值较小的前驱状态。
- 初始度量仅状态 0 有效；处理 `N+2` 个 trellis 输入，回溯终态固定为状态 0，并断言两尾位均为 0；公开信息位结果去掉两尾位。
- `paired_decode` 将单一不可变接收 tuple 交给硬、软两条路径，硬判决先符号量化，软判决保留样本幅值；两者分别同原始信息位调用同一 BER helper，`compared=N`。
- Stage10 硬译码与软译码为分开的入口；本轮 Stage10 编码、硬判决、API、BER 与 Oracle 回归通过。

本轮 Oracle/生产译码定向测试通过。没有发现数学不一致，也没有需要报告的最小反例。

## 4. 实际 API 核验

本轮启动的本地后端 `127.0.0.1:8000` 实际接收了 compare 与 BER 扫描请求。生产实现和 API 测试共同用于核对数据路径、限制与响应。

### `POST /api/stage12/compare`

请求参数：`n_information_bits=17, eb_n0_db=4, seed=2026, include_details=true`。相同请求重复两次，JSON 响应完全相同。实际结果：

- 信息位数/译码信息位数：`17 / 17`；尾位数：`2`；编码位数：`38`。
- `same_received_samples=true`、`noise_draws=1`；接收样本、硬输入、软输入摘要均为同一 SHA-256：`8352e6dc8d276d311892d92a15496fe492ff9b3fc46673c882b8eddc87f24c38`。
- 硬判决 `0/17, BER=0`；软判决 `0/17, BER=0`；两个零尾位回传为 `[0,0]` 且 `tail_counted=false`。
- 此有限样本两条路径结果相同；没有把软判决对有限样本逐点更优作为验收条件。
- 未知字段、详情模式超过 256 信息位均返回 422。API 专项测试还验证超长帧、seed/SNR 越界、非法类型和安全的内部异常响应；内部错误消息为通用重试提示，不包含异常中的私有实现字符串。

### `POST /api/stage12/ber-sweep`

请求参数：`start_db=0, stop_db=6, step_db=2, n_information_bits=37, seed=412`。实际返回 4 个按 `0,2,4,6 dB` 排序的点，步长为 2 dB、总信息位统计量为 148；同一 payload 跨点复用，每点噪声抽样一次，每个点硬/软输入摘要一致。点结果如下：

| Eb/N0 | 派生点 seed | 硬错误/N，BER | 软错误/N，BER | 点内接收样本相同 |
|---:|---:|---:|---:|:---:|
| 0 dB | 3772641023 | 9/37，0.243243243243243 | 2/37，0.0540540540540541 | 是 |
| 2 dB | 466955424 | 2/37，0.0540540540540541 | 1/37，0.027027027027027 | 是 |
| 4 dB | 3207372185 | 0/37，0 | 0/37，0 | 是 |
| 6 dB | 2509717788 | 0/37，0 | 0/37，0 | 是 |

零误码点返回真实 `0/N`，并说明“有限样本中未观察到错误，不证明真实 BER 为零”。未知/非法网格、超过 16 点和超过 32768 总信息位的计算预算均返回 422；本轮实际验证了非整除网格、总预算超限及比较详情上限。API 专项测试覆盖其余边界和重复性。

## 5. 浏览器验收

使用本轮启动的 Vite 服务和受控启动的 Microsoft Edge/Chromium 156（Playwright）打开 `http://127.0.0.1:5173/#/stage12`。观测是本地浏览器受控回放，不代表已验证物理设备或其他浏览器。

- 页面直接加载后显示 Stage12 标题和实验控件；导航栏包含 Stage10、Stage12。Stage10 与 Stage12 哈希路由点击切换成功；再次直接加载 `#/stage12` 后页面可用。
- 默认 compare 点击后收到 `POST /api/stage12/compare` 200 并显示结果。修改信息位数、Eb/N0、seed 后重跑得到新 compare API 请求及新结果。
- 默认 BER 扫描点击后收到 `POST /api/stage12/ber-sweep` 200；修改起止范围、步长、每点信息位数、seed 后重新扫描得到新请求与结果。浏览器 DOM 显示扫描曲线、数据表、实际 errors/N、BER、点内同样本标记和零误码有限样本说明。
- 本轮单独通过 HTTP 核对了自定义扫描每个点的错误、分母和 BER；浏览器 DOM 验证默认扫描呈现了 API 数据。未要求软判决逐点优于硬判决。
- 信息位数设为 `257` 且保留详情时，浏览器实际收到 API 422，并将通用参数错误显示为 `role=alert`；直接令 HTML number 输入为 0 时浏览器自身阻止提交，没有新 API 请求。服务停止期间提交 compare 后显示“无法连接实验服务。请确认后端已启动，然后重试。”，重启服务后再次提交得到 200 并更新结果。
- 以键盘 Enter 从信息位输入框提交 compare 成功；Accessibility snapshot 可捕获。TAB 操作步骤执行，但工具没有暴露当前 `activeElement`，因此焦点顺序/焦点样式未作完整断言。
- 在 375、768、1440 CSS px 视口分别取得截图并检查。主要控件、标题和扫描表可读；375 px 表格位于可横向滚动容器内。没有观察到明显文字重叠。截图不能证明未发生文档级水平溢出或所有图表标签完全可读，故不作该结论。
- 点击路由与页面刷新已验证；浏览器后退/前进快捷键未能使本次捕获确认历史路由变更，标记为未验证。
- 页面错误事件未观察到。开发模式中的 Vite 连接消息及 React DevTools 提示不是页面错误；无与 Stage12 功能相关的控制台错误。

## 6. 自动化回归

以下命令均在 `backend/` 中运行，退出码为 0：

| 范围/命令 | 结果 |
|---|---:|
| `python -m pytest -q test_stage12_soft_viterbi_oracle.py test_stage12_soft_viterbi.py` | 34 passed，0 failed，0 warnings |
| `python -m pytest -q test_stage12_experiments_api.py` | 6 passed，0 failed，0 warnings |
| `python -m pytest -q test_stage10_mathematical_oracle.py test_stage10_convolutional_coding.py test_stage10_api.py test_stage10_ber_sweep.py` | 47 passed，0 failed，0 warnings |
| Stage01–Stage11 回归：`python -m pytest -q test_api.py test_aud4_fixes.py test_b07_b09_reproduction.py test_bpsk_simulator.py test_edge_cases.py test_f03_f04_boundary.py test_fault_diagnosis_api.py test_fault_diagnosis.py test_frequency_offset.py test_multi_fault.py test_p2_fixes.py test_p2_issue_reproduction.py test_p2_round_next_fixes.py test_stage03_challenges.py test_stage06_phase_offset.py test_stage07_triple_fault.py test_stage08_timing_oracle.py test_stage08_timing_sync.py test_stage09_multipath_equalization.py test_stage09_multipath_oracle.py test_stage11_api.py test_stage11_interleaving_oracle.py test_stage11_interleaving.py tests` | 629 passed，0 failed，5 warnings |
| `python -m pytest -q` | 716 passed，0 failed，5 warnings |

全量套件 5 条 warning 均在既有测试路径：3 条 NumPy 浮点溢出边界测试（`test_fault_diagnosis.py`、`test_p2_round_next_fixes.py`）和 2 条 httpx 原始文本上传弃用警告（`tests/test_p2_round4_fixes.py`）；不是 Stage12 测试警告，本轮未修改处理。

前端命令均在 `frontend/` 中运行，退出码为 0：

| 命令 | 结果 |
|---|---|
| `npm run lint` | oxlint 通过，无 lint 输出 |
| `npx tsc --noEmit -p tsconfig.app.json` | 通过，无诊断 |
| `npm run build` | TypeScript build 与 Vite 生产构建通过，46 modules transformed |
| `git diff --check` | 通过，无空白错误 |

## 7. 缺陷、未验证与发布建议

- **P0：** 未发现经复现问题。
- **P1：** 未发现经复现问题。
- **P2：** 未发现经复现问题。精确 viewport 溢出/图表裁切量化、键盘焦点当前位置、浏览器前进/后退路由历史属于未完成验证，不是已确认缺陷。
- **P3：** 未验证其他浏览器、真实移动设备、负载与更多信道模型；不影响当前范围的参赛演示判断。

建议冻结 Stage12 并进入参赛提交准备。提交前如需将浏览器限制关闭，应补做浏览器历史导航和实际页面 `scrollWidth/clientWidth`、图表可视区域测量；本报告不要求为这些非核心缺口启动修复。

## 8. 本轮变更与最终 Git 状态

本轮没有修改生产源码、测试、API、前端、配置或依赖；没有暂存、提交、推送、重置或清理。没有启动 Stage13。只启动并停止了本轮自己的后端和 Vite 服务；没有终止其他服务。

结束时已核对：分支、HEAD、`origin/main` 和 GitHub `main` 仍为 `7d76573409a3cb1a94492e150d5a8e35f2302ddd`，tracked diff 与暂存区仍为空；原有未跟踪文件仍保留。新增本验收报告是本轮唯一额外未跟踪文件。
