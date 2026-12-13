# CommDoctor Stage09：多径信道与码间干扰均衡实验室技术方案

日期：2026-10-25  
仓库：D:\CommDoctor\projects\CommDoctor-main  
范围：只读源码调查、架构设计、数学验证与实施计划  
状态：本轮未修改生产源码、测试、配置或依赖；未执行 Git 写操作

## 1. 结论先行

建议进入 Stage09 正式实施，但必须以“先独立 oracle、后生产实现”为门槛。MVP 采用与 Stage08 相同的实数 BPSK/RRC 过采样链路，在采样级加入静态、整数采样延迟的两径信道，再在匹配滤波后的符号率序列上比较训练辅助的短窗 ZF 与 MMSE，首选 MMSE。

推荐教学模型：

\[
x[n]=\sum_k a_k h[n-kS],\qquad
r[n]=\sum_{\ell=0}^{L-1}c_\ell x[n-d_\ell]+w[n]
\]

其中 a_k∈{-1,+1}，S=16 samples/symbol，h 是 Stage08 的单位能量 RRC 脉冲，d_l 是 samples 单位的路径延迟。默认两径为直达径 d0=0 与一符号回波 d1=16，系数例如 c=[1,0.7]/||[1,0.7]||2。该模型能直接展示相邻符号造成的 ISI，同时不引入时变衰落、分数延迟、MIMO 或 OFDM 的额外变量。

实施前必须锁定以下不变量：

- 训练序列、payload、保护符号和接收数组在均衡前后完全相同。
- 信道卷积使用 full 边界，保留最大路径延迟和滤波尾部；不得通过定长截断掩盖尾部。
- BER 分子是固定 payload 索引上的判错数，分母是同一 payload 的完整有效长度；不得删除困难样本。
- 所有采样索引由后端返回或由单一共享函数计算，前端不得猜测群时延。
- “均衡后 BER 下降”只能作为本次固定数据的结果，不能作为所有信道和 SNR 条件下的保证。

## 2. 当前基线与源码调查

### 2.1 Git 与工作区

本轮开始时已核实：

- 分支：main
- HEAD：06ff8d7a2e8961def8ab9d573aec4422b53cb71d
- origin/main：06ff8d7a2e8961def8ab9d573aec4422b53cb71d
- 暂存区：空
- 工作区已有未跟踪内容：.agents/、.codex/、AGENTS.md、Stage01–07 审计报告和 Stage08 方案报告。本轮应全部保留。
- artifacts/stage08-timing-synchronization-acceptance.md 已存在；其中的 537 passed、浏览器和发布数字属于 Stage08 实施验收历史证据，不作为本轮重新执行的测试结果。

### 2.2 Stage08 可复用的真实实现

已核实文件：backend/timing_sync.py。

- 第 9–19 行：SAMPLES_PER_SYMBOL=16、ROLLOFF=0.35、SPAN_SYMBOLS=8、64-symbol pilot、4-symbol frame guard、-7..7 phase 网格。
- rrc_taps（约第 22–47 行）生成 129 taps 的对称 RRC，并做单位能量归一化。
- sample_symbols（约第 65–81 行）统一检查采样范围和有限值。
- estimate_timing（约第 84–100 行）在匹配滤波输出上用 pilot MSE 枚举 15 个整数采样相位。
- ber_for_phase（约第 103–114 行）对固定 payload 区间做硬判决和 BER 统计。
- create_experiment（约第 117–162 行）按 seed 生成 pilot/payload，执行发送卷积、延迟、AWGN、匹配滤波并返回预览数据。

Stage09 可以直接复用这些稳定物理约定：

1. BPSK 映射 0→−1、1→+1。
2. 16 samples/symbol、RRC roll-off 0.35、span 8 symbols、129 taps。
3. 单级 FIR 群时延 64 samples，Tx/Rx 级联群时延 D=128 samples。
4. 固定 seed 的 NumPy RNG 与 payload 范围约束。
5. 训练序列、payload、frame guard 分离的帧结构。
6. Pydantic 严格输入校验、FastAPI 状态门控、内存 challenge cache 的错误语义。

### 2.3 必须隔离的实现

Stage01–07 的主通信模型仍是每符号一个样本。Stage04–07 的频偏、DC、相位和联合故障模块不能被当作过采样多径实现；它们用于不同教学主题，改变其输入输出会破坏旧 Stage 的 BER 语义。

Stage09 应新建独立模块，例如 backend/multipath_equalization.py，不要把多径卷积、信道估计或均衡器塞入 bpsk_simulator.py 或修改 timing_sync.py。Stage08 的 _delay 是固定长度平移并填零的定时偏移工具，不能直接作为多径 full convolution；多径输出必须保留所有路径的有效尾部。

### 2.4 现有前端和 API 架构

已核实：

- frontend/src/AppShell.tsx 第 7–16 行集中维护阶段导航和 Stage 标签。
- frontend/src/Router.tsx 第 20–42 行使用 hash 路由并挂载各 Stage 页面。
- frontend/src/DataViz.tsx 第 20–57 行提供 MetricGrid、ChartFrame、图例和 SVG 容器。
- frontend/src/api.ts 第 1–33 行提供 API_BASE、apiUrl、apiRequest 和统一错误解析。
- backend/main.py 第 376–410 行体现 Stage08 的 StrictInt、范围校验和模式约束；第 1162–1265 行体现创建、测量、诊断、补偿、反馈状态机。

因此 Stage09 不应增加新的路由库、图表库或全局状态管理库；只增加独立页面和局部样式，复用 AppShell、DataViz 和 API 配置。

## 3. Stage09 信道模型

### 3.1 物理变量和 MVP 范围

| 参数 | MVP 定义 |
|---|---|
| 调制 | 实数 BPSK，a_k=2b_k−1 |
| 过采样率 | S=16 samples/symbol，Fs=16Rs |
| 发射/接收脉冲 | Stage08 RRC，α=0.35，span=8Ts，129 taps |
| 路径数 | 默认 2；内部可扩展到 3，但 UI 首版固定两径 |
| 延迟单位 | samples；MVP 只接受 0、16、32… 的整数 symbol delay |
| 路径系数 | 有限实数；默认正系数，按 l2 范数归一化 |
| 默认信道 | d=[0,16]，c=[1,0.7]/||[1,0.7]||2 |
| SNR | Eb/N0 以 dB 输入，建议沿用 0–12 dB |
| 载波 | 频偏和相位固定为 0；不与 Stage04/06 联合 |
| 帧 | 4-symbol guard + 64-symbol public pilot + payload + 4-symbol guard |

路径延迟只在 symbol 边界上取值是有意的教学限制：它仍然在过采样波形上产生回波叠加和 ISI，但让索引和 oracle 可手工复核。后续如需分数符号延迟，应新增插值/分数延迟滤波并重新验证噪声能量和边界，不应在 MVP 中混入。

### 3.2 卷积与边界

建议用显式路径叠加或等价 FIR full convolution：

h_c[n]=Σ_l c_l δ[n−d_l]，u[n]=x[n]*h_c[n]，r[n]=u[n]+w[n]，然后 z[n]=r[n]*h_RRC[−n]。

所有卷积均保留 full 输出。有效 matched-filter 采样索引必须满足：

i_k = D_tx + D_channel + D_rx + (k + frame_offset)S + q

其中 D_tx=D_rx=64，D_channel 取所选符号路径参考延迟的明确定义。对于默认直达参考路径 d0=0，回波在相邻符号窗口内体现为 ISI；如果实现改用最大路径延迟对齐，必须同时调整训练和 payload 索引，并在响应中返回实际参考点。前端永远只消费后端返回的 sample_indices、group_delay_samples、payload_symbol_start 和 payload_symbol_end_exclusive。

### 3.3 AWGN 和 SNR

沿用 Stage08 的单位能量约定：每个 BPSK symbol 的 Eb=1，N0=10^(−Eb/N0_dB/10)，实噪声标准差：

σ_w=sqrt(N0/2)

路径系数归一化后，信道不会因路径数变化而无意增加总平均能量。实现前需确认 Eb 是发送 symbol 能量还是经过归一化信道后的接收能量，并把定义固定在 API 和报告中。推荐使用发送符号能量定义，并额外返回系数范数，避免比较不同信道时改变 SNR 口径。

噪声只生成一次并缓存。原始、ZF 和 MMSE 必须读取同一 received/matched 数组，不得分别重抽噪声或重新生成 payload。

### 3.4 ISI 的可见证据

默认回波 d1=S 时，符号 a_k 的 matched-filter 采样包含相邻符号的回波项。页面至少展示：

- 发送波形和信道冲激响应；
- 接收波形或 matched-filter symbol-rate samples；
- 训练/短 payload 中同一符号在理想单径和两径条件下的差异；
- 受回波影响的符号样本、判决阈值和相邻符号关系。

图表不能只显示 BER 柱状图，否则用户无法看到 ISI 的因果证据。

## 4. 训练、payload、延迟与 BER 口径

### 4.1 帧和隐私

- pilot 固定、公开、长度 64 symbols，或由确定性 seed 生成但在响应中公开其符号值。
- payload 由 server seed 生成，创建响应不返回完整 payload bits。
- challenge 模式的信道系数、回波延迟、内部 seed 和真实故障类别在反馈前隐藏；guided 模式可允许用户明确设置教学参数。
- 训练只用于信道估计/均衡器拟合，payload 只用于 BER。禁止用 payload 真值反向选择均衡器参数。

### 4.2 统一索引

建议底层返回一份不可变 FrameLayout，包含：

- pilot_start_symbol、pilot_length
- payload_start_symbol、payload_length
- guard_symbols
- tx_filter_delay、rx_filter_delay
- channel_reference_delay
- payload_sample_indices

所有算法都接收该布局，而不是自行推导起点。均衡器若使用长度 M=5 的对称符号窗口，应通过 guard、padding 或显式延迟补偿保留 payload 首尾，不能静默丢弃首尾样本。若确实需要丢弃，必须把范围从 BER 分母中明确列出，并优先避免这种设计。

### 4.3 BER 统计

对固定 payload bits b_k 和同一 payload 索引集合 K：

errors=Σ_{k∈K} 1[hat b_k≠b_k]，BER=errors/|K|

API 必须返回 n_errors、n_compared、ber、payload_symbol_start、payload_symbol_end_exclusive，以及均衡器输出延迟/对齐说明。

原始、ZF、MMSE 三组结果必须使用同一个 K。不得因为均衡器失败而删掉样本，也不得用“最容易的窗口”替代完整 payload。单个实验 BER 变差是合法结果，前端应照实显示。

## 5. ZF 与 MMSE 比较

### 5.1 统一输入

在 matched-filter 的 symbol-rate 序列 y_k 上，用已知 pilot 构造卷积回归矩阵 X。长度 M=5 的对称 FIR 输入列为 [a_{k−2},…,a_{k+2}]，输出为观测 y_k。训练区首尾用 guard 或明确的已知边界处理，生产实现必须固定矩阵行和符号索引。

信道估计模型：y≈Xg，其中 g 是从发射符号到匹配滤波采样的有效符号率信道响应。均衡器输出写作 hat a_k=w^H v_k，也可以通过估计 g 构造目标响应；实现时只能选择一种并固定接口，避免混淆信道估计与检测滤波器。

### 5.2 ZF

ZF 令目标响应中心 tap 为 1、其余为 0：

w_ZF=(X^H X)^−1 X^H t

或对估计信道矩阵使用伪逆。它尽量消除 ISI，但当 X^H X 病态、回波造成深衰落或训练不足时会放大噪声。实现必须使用稳定线性求解或 SVD/伪逆并记录条件数，禁止直接求逆而忽略数值警告。

### 5.3 MMSE

MMSE 在同一训练回归上加入噪声正则项：

w_MMSE=(X^H X+λI)^−1 X^H t

λ 由已知噪声方差和训练符号功率确定；推荐 λ=σ_w² 乘以明确的功率尺度，最终常量必须写进代码和 API 说明。MMSE 接受一定残余 ISI，以降低 ZF 噪声放大，通常更适合有限 SNR 的教学默认值。

### 5.4 对照表

| 维度 | ZF | MMSE |
|---|---|---|
| 目标 | 直接消除估计的 ISI | 在 ISI 与噪声之间折中 |
| 训练 | 需要已知 pilot 和可辨识回归矩阵 | 同样需要 pilot，并额外需要噪声方差 |
| 已知信道 | 可由 pilot 估计；也可在 oracle 中给定 | 可由 pilot 估计；噪声方差必须一致 |
| 复杂度 | 解一次 M×M 线性系统 | 解一次 M×M 线性系统 |
| 风险 | 病态矩阵和深衰落导致噪声放大 | λ 失配会残留 ISI 或过度平滑 |
| 边界 | 需处理 FIR 窗口延迟和 payload 首尾 | 同样需要，不能靠删样本掩盖 |
| 教学 | 易说明“反演”，但容易被误解为总能变好 | 能说明工程上的稳定折中 |
| MVP 位置 | 独立数学对照和风险展示 | 默认生产均衡器 |

MVP 推荐 MMSE：它对 AWGN 和深衰落更稳健，能以正则项解释为什么不盲目求逆。ZF 保留为同一实验中的对照结果，而不是继续扩展更多算法。若实施资源不足，先交付 MMSE + 独立 ZF oracle/离线对照，避免同时引入自适应均衡或盲估计。

## 6. 独立数学 oracle 与测试设计

生产均衡器不得生成自己的期望答案。oracle 应使用独立标量卷积、显式矩阵计算和手工可解释的小例子。

### 6.1 必测类别

1. 确定性卷积：对 [1,2,0] 与 [1,0.5] 等短序列写出 full convolution 期望值，逐元素比较生产输出。
2. 单径/无 ISI：c=[1]、d=[0]、无噪声时，正确群时延处恢复 payload；确认均衡器不会制造额外误码。
3. 已知两径 ISI：选择 [+1,−1,+1]，设置 c=[1,0.7]、d=[0,S]，手工显示某个符号含有前一符号回波项；验证 matched samples。
4. 延迟/索引：分别检查 Tx 64、Rx 64、路径参考延迟、均衡器中心延迟和 payload 起点；用正负方向 mutant 验证定义。
5. BER 统计：手工 bits/decisions 验证错误数和分母；确认 pilot、guard、卷积尾部未计入；原始、ZF、MMSE 使用相同 n_compared。
6. 均衡器小矩阵：用可手算的 X 和 t 独立计算 ZF/MMSE，比较生产输出、残差和线性求解结果；oracle 不调用生产均衡函数。
7. 不利条件：高噪声、回波系数接近抵消、条件数很大、pilot 太短、信道估计错误时，允许 BER 不改善或恶化；只验证结果被如实报告。
8. 参数校验：空路径、路径系数全零、NaN/Infinity、重复/负延迟、非整数 symbol delay、维度不匹配、非法 Eb/N0、非法 seed、空 payload 和过短 pilot；拒绝 bool 冒充整数。
9. 隐私与状态机：challenge 创建/测量响应不得泄露真实路径系数、内部 seed 或 payload bits；乱序请求 409，未知 ID 404，非法输入 422。
10. 回归保护：实施后运行 Stage01–08 后端全量测试、前端 lint/build；旧路由、API 和 Stage08 索引行为保持不变。

### 6.2 验收统计

正式验收使用与开发 seed 不同的 seed 集，并按 SNR、回波强度、路径延迟分组报告原始/ZF/MMSE 平均 BER 和置信区间、ZF 病态矩阵案例、MMSE 不改善反例，以及 n_errors、n_compared、索引和输出长度一致性。

不要根据单个 seed 或为了通过门槛而删除困难样本、改变参考 bits 或挑选最好参数。

## 7. Stage09 API 契约草案

以下是实施前设计，不是当前已存在的 API。

### 7.1 创建实验

POST /api/stage09/experiments

请求建议：

- mode：guided 或 challenge
- guided 可选 path_delays_samples、path_gains、eb_n0_db、n_payload_symbols、seed
- challenge 只接受公开范围参数，不接受真实信道系数或内部 seed
- MVP 固定 samples_per_symbol=16、roll-off=0.35、pilot 长度 64、均衡窗 5 taps

响应包含 experiment_id、status、公开物理常量、波形短预览、信道冲激响应教学视图、pilot 描述、group_delay_samples、payload 起止和初始未均衡 BER。challenge 不返回真实路径系数、内部 seed 或完整 payload bits。

### 7.2 测量、均衡与复盘

- POST /api/stage09/experiments/{id}/estimate：用 pilot 估计有效符号率信道，返回估计 taps、残差、条件数和索引说明，不返回隐藏真值。
- POST /api/stage09/experiments/{id}/equalize：请求 algorithm 为 zf 或 mmse，返回 BER、误码数、有效长度、均衡器 taps、中心延迟、是否改善和数值诊断。
- GET /api/stage09/experiments/{id}/feedback：在允许的教学步骤后返回真实信道、seed、算法解释和限制。若首版不做诊断挑战，可简化流程，但仍保留 challenge 隐私边界。

### 7.3 校验和状态

使用 Pydantic StrictInt、有限实数验证和 extra=forbid。延迟必须是非负整数且 MVP 为 S 的倍数；系数长度与延迟长度一致，至少一个非零系数。拒绝 NaN、Infinity、bool、越界 SNR、过短 payload 和重复实验 ID。状态建议 observe → estimated → equalized → reviewed。重复 equalize 读取缓存数组，不能重建实验。内存 cache 可沿用最多 20 项的 Stage08 模式，但必须说明多进程部署限制。

## 8. #/stage09 前端方案

### 8.1 页面结构

新增独立的 MultipathEqualizationApp.tsx 和局部 MultipathEqualization.css，并在 AppShell/Router 增加 Stage09 导航与 hash 分支。

页面分为：

1. 创建实验：guided/challenge、Eb/N0、payload 长度和默认信道说明。
2. 观察：发送波形、两径冲激响应、接收/matched-filter 波形和采样索引。
3. 测量：pilot 估计的有效信道 taps、残差、条件数、训练窗口。
4. 均衡：原始/ZF/MMSE 的误码数、BER、taps 和输出延迟并排比较。
5. 复盘：解释路径叠加、ISI、ZF 噪声放大、MMSE 正则项，以及本次结果为什么改善或恶化。

复用 ChartFrame、MetricGrid、apiRequest；图表使用现有 SVG/React，不添加图表依赖。图例、线型、文字标签不能只依赖颜色。

### 8.2 响应式与可访问性验收

- 375 px：单列；控制项和主要按钮在图表前；波形预览限制长度；tap/BER 表允许自身横向滚动，不让 body 横向溢出；触控目标至少 44 px。
- 768 px：参数和指标双列，主波形图跨行，均衡顺序保持垂直编号。
- 1440 px：波形/操作/指标双栏；复盘说明限制行宽。
- 所有请求有空闲、加载、成功、失败、重试和过期状态；按钮在请求期间禁用；错误使用 role=alert 或 role=status。
- SVG 带可访问名称，并提供数值表/文本摘要；键盘 Tab 焦点可见。
- 浏览器验收真正创建实验、观察波形、估计信道、分别执行 ZF/MMSE、刷新/导航后重新创建、验证错误重试，并检查 console、网络响应和 payload 隐私。

## 9. 分阶段实施与完成条件

### 阶段 1：独立 oracle 与小型案例

新增独立测试辅助，完成 full convolution、单径、两径 ISI、群时延、索引、BER 和 ZF/MMSE 小矩阵案例。完成条件：oracle 不调用生产函数，负向索引 mutant 能被测试抓住。

### 阶段 2：后端信道与均衡器

新增隔离模块，实现路径校验、full convolution、固定 seed、匹配滤波、pilot 回归、ZF/MMSE、统一布局和 BER。完成条件：阶段 1 oracle 全通过；不改变 Stage01–08 行为。

### 阶段 3：API 与自动化测试

增加 Stage09 Pydantic 请求模型、状态机、隐私约束和错误语义。完成条件：创建→测量→均衡→反馈顺序可用；挑战真值不提前泄露；同一 challenge 重复均衡得到同一数组/BER。

### 阶段 4：前端 #/stage09

接入 AppShell、Router、ChartFrame 和 API 配置。完成条件：页面展示波形、冲激响应、tap/条件数、三组 BER 和复盘；不新增依赖。

### 阶段 5：浏览器端到端

使用真实本地后端和前端逐步操作，记录 HTTP 状态、请求 payload、响应字段、console、键盘焦点和三种 viewport。完成条件：375/768/1440 px 无横向溢出，流程和 API 数据一致，刷新/导航可恢复到可观察状态。

### 阶段 6：完整回归与发布

运行 Stage09 定向测试、全量后端 pytest、前端 lint、production build、git diff --check，再检查 Git diff、作者、远端和报告。完成条件：所有数字来自本轮执行；只提交授权范围内文件；待验证项被更新为证据或明确保留。

## 10. 最小修改文件清单

建议首版只触及：

- 新建 backend/multipath_equalization.py
- 修改 backend/main.py：Stage09 请求模型、cache、API
- 新建 backend/test_stage09_multipath_oracle.py
- 新建 backend/test_stage09_multipath_equalization.py
- 新建 frontend/src/MultipathEqualizationApp.tsx
- 新建 frontend/src/MultipathEqualization.css
- 修改 frontend/src/Router.tsx
- 修改 frontend/src/AppShell.tsx

不应在 MVP 中修改 bpsk_simulator.py、Stage01–08 算法、全局 CSS 设计系统或依赖清单。

## 11. 风险、假设与阻断项

### 已核实事实

- Stage08 的 RRC、过采样、匹配滤波、群时延、pilot MSE、固定 payload BER 和 API 状态门控如第 2 节所列。
- 现有前端使用 hash 路由、共享 AppShell、SVG ChartFrame/MetricGrid 和统一 API helper。
- 现有仓库未发现可直接复用的多径信道或均衡器实现。
- 当前 Git HEAD 与 origin/main 一致，工作区已有未跟踪历史文件。

### 实施前必须解决的阻断项

1. 确认有效符号率信道的观测定义：以 matched-filter 中心采样为基准，还是保留完整符号间响应；必须由 oracle 固定。
2. 锁定路径系数归一化和 Eb/N0 口径，避免路径数变化偷偷改变 SNR。
3. 锁定均衡器训练矩阵边界、中心 tap、输出延迟和 payload 首尾处理。
4. 先以独立 oracle 验证索引，再允许前端展示 BER。
5. 明确 challenge 隐私：真实路径参数和 payload bits 不得在反馈前泄露。

### 可延后的 P2/P3

- 时变多径、分数延迟、多普勒和自适应 LMS/RLS。
- MIMO、OFDM、信道编码、复杂盲估计。
- 自动算法排名、跨 worker 持久 cache、服务端任务队列。
- 更丰富的眼图、音频化教学和长帧性能优化。

## 12. 是否建议进入正式实施

建议进入，但以阶段 1 oracle 通过作为实施闸门。

当前报告已完成源码调查和设计；尚未实现 Stage09，也没有对 ZF/MMSE 生产实现、API 或浏览器页面作通过性声明。正式开发时如果阶段 1 发现符号率回归模型不能同时解释两径 ISI 和 full-convolution 边界，应先修订模型与布局，再继续后端实现，不应通过调整 BER 分母或删除困难样本绕过问题。

本轮交付文件为 artifacts/stage09-multipath-equalization-proposal.md。
