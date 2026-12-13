# Stage08 技术方案：符号定时偏移与采样同步

日期：2026-10-24  
范围：只读架构调查、数学模型、算法比较、接口与验收计划。本文未修改生产代码、测试、依赖或 Git 状态。

## 1. 当前架构调查

### Git 基线

- 分支：main。
- HEAD：596faed2a234e096cae9459f015282b1155d2c42。
- 本地 origin/main：596faed2a234e096cae9459f015282b1155d2c42；本轮没有 fetch，因此这是本地远端跟踪引用，不代表刚刚查询了 GitHub 服务器。
- 工作区开始时已有未跟踪的 .agents/、.codex/、AGENTS.md，以及 artifacts/stage01-07-uiux-audit-2026-10-23.md 和 artifacts/stage02-p2-round15-browser-acceptance.md。本轮保留，未覆盖或清理。

### 信号模型

1. backend/bpsk_simulator.py 的 BPSK 映射是 0→−1、1→+1（modulate_bpsk，约第220行）；每个 bit 生成一个实数符号样本。AWGN 直接加到同长度符号数组（add_awgn，约第288行），接收端按 real sample > 0 硬判决（demodulate_bpsk，约第358行）。这是每符号一个样本的离散基带模型。
2. Stage01–03 继续复用上述单样本模型；主模拟请求在 backend/main.py 的 SimulationRequest 中校验 Eb/N0、比特数、seed 与 sample size。
3. backend/frequency_offset.py（Stage04）将 BPSK 映射到复数，但数组仍是一符号一个复样本，模型为 r[n]=a[n]exp(j2πεn)+w[n]，ε 单位 cycles/symbol。Stage05–07 的 DC、频偏和相位模型也以每符号一个复样本为基础。
4. 本仓库没有发现已实现的过采样信号链、脉冲成形、接收匹配滤波或符号定时恢复。Stage04 的复数样本不等于过采样信号；Stage07 的绘图抽样步长也不是脉冲成形或定时恢复。
5. 直接对既有每符号样本做数组移位，只会改变符号对齐或丢弃样本，不能表示符号周期内部的采样相位，也无法展示眼图/脉冲间干扰，因此不足以支撑 Stage08 的物理教学目标。

### 可复用架构

- 后端：FastAPI、Pydantic v2 请求模型、Stage04–07 的独立实验函数与 challenge cache。已有模式包括创建 challenge、返回 measurement、提交 diagnosis、提交 compensation、完成后返回 feedback；错误使用 422 参数校验、404 challenge 不存在或过期、409 状态顺序不符。Stage06/07 cache 限制为最多 20 项。
- 前端：hash 路由集中在 frontend/src/Router.tsx；frontend/src/AppShell.tsx 持有阶段导航和“观察→测量→诊断→补偿→复盘”提示；frontend/src/api.ts 提供 API_BASE、apiUrl 与 apiRequest，保留统一 base URL 和错误消息。
- 图表：frontend/src/DataViz.tsx 提供 ChartFrame、ChartLegend、MetricCard/MetricGrid；实际系列由 SVG/React 绘制。package.json 没有图表库依赖。Stage08 可以沿用 ChartFrame 和现有手绘 SVG 图表模式，无需新增依赖。
- 测试：pytest 测试主要位于 backend/test_*.py，另有 backend/tests/；API 测试使用 FastAPI TestClient/httpx。前端 package scripts 提供 lint 与 build，没有已配置的前端单元测试脚本。既有验收记录使用浏览器实测补足页面交互和响应式验证。

### 结论

必须新增隔离的过采样/脉冲模型。应放入新模块，避免改变 BPSKSimulator 及 Stage01–07 的输入输出和 BER 语义。挑战状态、API 阶段和页面模式可复用既有实验架构；物理信号生成与同步估计不可从旧单采样实现中“伪复用”。

## 2. 推荐物理模型

### MVP 参数

| 参数 | MVP 固定值或范围 | 单位/含义 |
|---|---:|---|
| 符号率 | Rs=1/Ts | Hz；界面可只用归一化 symbol time |
| 过采样率 | S=16 | samples/symbol；Fs=16Rs |
| Tx 脉冲 | 根升余弦 RRC | 滚降 α=0.35，截断跨度 8Ts |
| 脉冲能量 | Σh[n]²=1 | 归一化，使每个 BPSK bit 能量 Eb=1 |
| 定时偏移 | q∈{−7,…,+7} | 接收波形延迟的离散样本数；δ=q/S 个符号周期，τ=q/Fs 秒 |
| Eb/N0 | 0–12 dB 初始建议 | 超出此范围是否需要支持，按教学和运行时间再定 |
| 训练序列 | 固定公开的 64 个 BPSK 符号 | 定时估计使用；它不是隐藏 payload |
| payload | 512–4096 bit 建议范围 | 只用于 BER；bits 不随 challenge 创建响应返回 |

离散模型：

\[
a_k=2b_k-1,\qquad
x[n]=\sum_k a_k h[n-kS],\qquad
r[n]=x[n-q]+w[n].
\]

其中 h 是以 RRC 连续时间公式在 S=16 网格采样、截断后归一化的脉冲，w[n] 为实高斯白噪声。按离散脉冲能量归一化后，输入噪声样本标准差可取 σ=√(N0/2)，Eb=1 且 Eb/N0=10^(Eb/N0_dB/10)。本轮教学设置载波频偏 ε=0、载波相位 φ=0；这不是对其它链路现象的估计。

接收端用同一 RRC 脉冲做匹配滤波：

\[
z[n]=(r*h_{\mathrm{MF}})[n],\qquad
y_k(q_c)=z[D+kS+q_c],\qquad
\hat b_k=\mathbf{1}\{\operatorname{Re}(y_k)>0\}.
\]

q_c 是接收机当前采用的补偿采样相位。Tx/Rx 两个跨度各为 8Ts/2 的滤波器合成总群延迟 8Ts，即 128 个样本；实现必须用实际滤波器长度返回/计算索引，不能由前端猜测。生成帧两端各加 4 个符号的零保护；训练序列首尾各 8 符号不参与估计，以隔离有限脉冲截断和块边界。BER 只统计 payload 的同一组 512–4096 个有效符号，不计训练位、保护位、滤波未覆盖区或对齐失败后被删除的位。

固定 S=16 的教学 MVP 把时间相位分辨率限定为 Ts/16；不声称实现连续时间上的无限分辨率采样。若后续要展示样本间的细分时延，需新增分数延迟插值/多相滤波并重新验证噪声与滤波延迟。

### 必须区分的物理量

- **符号定时偏移 τ**：接收波形相对符号中心的静态到达延迟，单位秒；归一化 δ=τ/Ts，或离散 q 个过采样点。它改变匹配滤波输出的取样位置。
- **载波频率偏移 Δf**：载波相位随时间线性累积；Stage04 的 ε=Δf·Ts，单位 cycles/symbol。MVP 中固定为零。
- **载波相位偏移 φ**：常数载波旋转角；Stage06 讨论的变量，内部用弧度。MVP 中固定为零。
- **采样时钟频率偏差**：采样周期误差 ΔTs/Ts（常可用 ppm 表示），使采样相位随符号序号持续漂移，不是固定 τ。MVP 不实现；否则需要时钟环路、插值器和长帧漂移测试。

## 3. 两种估计/补偿算法

| 维度 | 已知训练序列的有限网格搜索（推荐） | Gardner 定时误差检测器与闭环 |
|---|---|---|
| 原理 | 在匹配滤波输出上枚举 q∈[−7,7]，对训练符号集 K 计算 J(q)=Σₖ∈K|z[D+kS+q]−aₖ|²，取使 J 最小的 q̂。补偿时在同一 z 上将 payload 采样相位设为 q̂。 | 对约 2 samples/symbol 的匹配滤波输出构造 eₖ=Re{(y(kT+T/2)−y(kT−T/2))y*(kT)}，用环路滤波器和插值器逐步校正采样相位/时钟。 |
| 输入 | 已知、足够长且不高度周期重复的训练序列；过采样信号；脉冲和群延迟；MVP 假设载波相位/频率已校正。 | 过采样、脉冲成形、匹配滤波、分数间隔采样；需要插值器和环路状态。 |
| 复杂度 | 固定 15 个候选时刻、48 个有效 pilot 点，仅约 720 次复/实误差项；计算线性于候选数×pilot 长度。 | 每符号常数级运算，渐近 O(N)，但需设计和调试环路带宽、阻尼、增益及插值更新。 |
| 敏感性 | 低 SNR 或短训练序列会产生错误峰；重复训练码可能有多峰；当前候选范围不能捕获超过 ±7 个样本的初始延迟；载波误差会污染误差度量。 | roll-off、SNR、码型和环路参数会影响锁定；可能慢锁、抖动或错误锁定。较适合连续时钟漂移，不应包装成无条件最优。 |
| 教学价值 | 用户能逐个比较候选采样时刻及误差分数，直接看到“已知参考 + 取样相位搜索”的因果关系。 | 是实用的非数据辅助同步算法，但需要先理解反馈环路和插值器，MVP 同时引入太多主题。 |
| 独立测试 | 用独立标量 RRC 公式、直接卷积和预设 q 重建接收序列；逐点核算 15 个候选目标函数与 argmin；不用生产估计函数生成参考答案。 | 用独立生成的随机码型、静态偏差和逐符号漂移序列测试环路的捕获范围、稳态误差、失锁和抖动。 |
| 最小成本/风险 | 新同步模块和小范围网格扫描；主要风险是 pilot 不够区分、边界/符号索引错位。 | 更高；需 loop/interpolator 状态、稳定性测试和持续漂移实验，超出本轮单一概念。 |

推荐有限网格搜索。它不依赖新库，可解释、可重复，且与“一个接收数据集、多个采样相位对照”的教学目标吻合。输出应明确称为“本候选范围内的 pilot 估计”，不是普适最优估计器，也不保证所有噪声/偏移都恢复。

### 独立数值探索（方案校准，不是生产实现）

本轮在仓库外的临时 Python 进程中，用独立 NumPy 代码按上述 RRC 卷积/噪声公式做了小型探索；没有写入源文件，也没有调用生产函数。配置为 α=0.35、span=8、S=16、64-symbol 固定 pilot、512 个 payload bit、q∈{−7,−4,−1,0,1,4,7}、Eb/N0∈{0,6,12} dB；每个 SNR/偏移组合使用 64 个确定性 seed。估计器在 15 个整数采样相位上最小化 pilot MSE。

| Eb/N0 | 平均绝对估计误差 | 未补偿平均 BER | 用估计相位补偿后平均 BER |
|---:|---:|---:|---:|
| 0 dB | 1.011 sample | 约 0.136 | 约 0.084 |
| 6 dB | 0.379 sample | 约 0.061 | 约 0.0025 |
| 12 dB | 0.123 sample | 约 0.044 | 0（本次有限样本未观察到误码） |

该小实验支持“高 SNR 下网格估计更稳定、明显非零偏移通常可被同一数据上的补偿改善”的方向，但样本量不足以建立普遍成功率。原型实际采用的是归一化 pilot 相关分数而非 MSE；本表据此校准估计难度和 BER 趋势，不作为推荐 MSE 实现的通过证明。q=0 单独分组在 0 dB 时估计 MAE 为 1.156 sample，BER 从约 0.0784 变为 0.0867；6 dB 时 BER 也略升。故意保留这些反例：估计误差会让补偿变差，前端必须如实呈现。正式验收需按最终 MSE 算法由独立 oracle 和另一组 seed 重跑并报告置信区间。12 dB 的零误码不等于真实 BER 为零。

## 4. 最小可交付功能

### MVP 必须项

1. 新增独立 Stage08 页与 challenge API；支持无偏移对照、正偏移、负偏移和随机隐藏 challenge。guided 实验可让用户设置偏移并用 seed 重放；challenge 的偏移、fault class 和内部 seed 在反馈前隐藏。
2. 展示 BPSK 训练序列/短 payload 的发送脉冲波形与接收过采样波形；图上明确样本编号、samples/symbol、当前采样时刻、单位和初始硬判决。全 payload bits 不放入 challenge 创建响应。
3. 让用户先观察，再请求 pilot 测量，显示 q̂、δ̂=q̂/16 Ts 和候选损失值；然后提交“定时正常/存在定时偏移”诊断。用户可以编辑补偿采样偏移，观察不同相位对应的判决。
4. 以同一缓存接收数组、同一 payload bit 索引对比补偿前/后误码数与 BER；不重抽比特、不重加噪声、不跳过判错项。即使补偿后 BER 变差也照实呈现。
5. 反馈页解释 RRC、匹配滤波和眼图/符号间串扰，披露真实偏移、估计误差、采样索引、有效 BER 计数及算法限制。

### 推迟项

- Gardner/PLL、连续采样时钟偏差和时钟漂移。
- 分数延迟滤波、可调采样率、自动捕获 ±0.5Ts 以外的大定时偏移。
- 多径/均衡、信道编码、QPSK/复数调制、联合载波与定时恢复。
- 自动判定“补偿成功”并隐藏退化案例；算法排名或全局最优保证。

这把 Stage08 限定为一个静态符号定时相位主题，不复制独立实验系统，也不扩写 Stage01–07 模型。

## 5. API 方案

延续 FastAPI/Pydantic 与现有 /api/stage0X/challenges 状态模式。以下是拟议契约，不是已创建的代码。

### 参数和接口

- POST /api/stage08/challenges
  - guided 请求：mode="guided"、timing_offset_samples∈[−7,7] 整数、eb_n0_db∈[0,12]、n_payload_symbols∈[512,4096]、可选 seed∈[0,2³²−1]。
  - challenge 请求：mode="challenge"、eb_n0_db、n_payload_symbols；禁止客户端传 timing_offset_samples 或 seed。服务器私有 RNG 生成 q 和内部 seed。
  - 固定算法参数 α=0.35、span=8 symbols、S=16、pilot length=64；不允许客户端覆盖，减少单位和滤波状态组合。
  - 初始响应：challenge_id、status、mode、采样参数/单位、公开 pilot、受限长度的 tx/rx 波形预览、初始名义相位 q_c=0 的判决/BER。不得返回隐藏 q、challenge seed、payload bits 或内部缓存对象。
- POST /api/stage08/challenges/measurement
  - 请求：challenge_id。
  - 响应：status、timing_offset_hat_samples、timing_offset_hat_symbols、候选 q 与目标函数、所用 pilot 区间、估计方法说明。估计值是测量结果，不是隐藏真值。
- POST /api/stage08/challenges/diagnosis
  - 请求：challenge_id、suspected_fault∈{"timing_offset","no_timing_offset"}。
  - 响应：correct、下一状态和提示；不正确时不返回真值。
- POST /api/stage08/challenges/compensate
  - 请求：challenge_id、compensation_samples∈[−7,7] 整数。
  - 响应：before、after、n_compared、sample_phase_samples、n_errors、BER、是否改善（只陈述实际结果）。before/after 均由同一 received array 和同一 payload 索引计算。
- GET /api/stage08/challenges/{challenge_id}/feedback
  - 仅在诊断正确且至少一次补偿后开放。返回 true offset、内部 seed、测量误差、补偿前后 BER、有效符号区间、教学说明和限制，支持 challenge 复现。

### 校验、状态与隐私

- 类型层拒绝 bool 冒充整数；偏移只能是整数 sample phase；拒绝 NaN/Infinity、超界参数和未知模式。非法请求沿用 Pydantic 422。
- 未知/过期 ID 返回 404；跳过估计、错误诊断后补偿、未补偿先请求反馈返回 409。服务错误延续现有清晰 detail 格式。
- challenge cache 参照 Stage06/07 限制最多 20 项；明确多进程部署下进程内 cache 的限制。若将来需要跨 worker/持久会话，再评估共享存储，不纳入 MVP。
- seed 仅 guided 模式由用户可选并立即回显；challenge 由服务端生成，反馈前不回显真值或 seed。测试直接调用确定性底层函数注入 seed。不要把 challenge 的内部缓存或完整 payload 发送到浏览器。

## 6. 前端页面与教学流

### 页面结构

- 路由：#/stage08，沿用 AppShell；在导航增 Stage08 条目，页面使用新 Stage08 组件和局部 CSS。
- 顶部：本阶段目标、物理参数卡（S=16、α=.35、span=8Ts、Fs/Rs=16）、guided/challenge 模式和创建操作。
- 中部：主 ChartFrame 内 SVG 多线图，横轴“时间（symbol period Ts）”或“过采样点 n”，纵轴“归一化幅度”；区分发射脉冲、接收波形和匹配滤波输出。初始采样刻度与补偿后采样刻度须用标记形状/线型和文字标签区分，不只靠颜色。
- 操作区：观察 → 测量 q̂ → 提交诊断 → 输入/应用采样相位 → BER 对比 → 复盘。一次只强调一个主按钮，按钮等待期间禁用并显示状态。
- 摘要区：真实/估计采样偏移（真值仅反馈后）、估计误差、BER 前后、错误数/有效 payload 数。配合文字或小表格作为 SVG 的可访问替代。

### 响应式与状态

- 375px：单列；控制项在图表前，图表可缩放到容器宽度；样本预览限制在短窗口，数值明细可换行/横向滚动自己的表格区域而不让整页横向溢出；触控目标至少 44px。
- 768px：参数/摘要采用双列，主波形图跨整行；操作顺序保持垂直编号。
- 1440px：主图与操作/指标双栏，反馈和 BER 对比保持同一视觉层级；长说明限制行宽。
- 空闲、创建中、可观察、已测量、诊断错误、诊断通过、补偿中、补偿成功/变差、服务错误、challenge 过期均有明确文本状态。请求失败保留当前 challenge，可重试失败操作；不要用“重建实验”掩盖网络错误。
- 复用 apiUrl/apiRequest、AppShell、ChartFrame、MetricGrid 和现有 CSS 变量；不加图表或状态管理依赖。

UI UX Pro Max 检索到的 React 指引强调异步错误反馈和可访问查询；图表检索强调图例、直接标记、无障碍文本替代。项目实际依赖无图表库，所以用现有 SVG/ChartFrame 落地。Impeccable 上下文检查发现当前仓库没有 PRODUCT.md/DESIGN.md；依其上下文要求继续 shape 会先触发产品背景文档流程。本方案不新增这些范围外文件，也不对 Stage01–07 发起额外 UI 整改，页面方向依照现存 AppShell 和图表组件规划。

## 7. 测试与验收矩阵

| 验收面 | 覆盖 | 通过依据 |
|---|---|---|
| 独立物理 oracle | 独立标量 RRC 公式、脉冲能量、直接卷积与 matched-filter 群延迟；不调用生产信号生成/估计函数构造期望值 | 对比滤波系数、噪声方差与符号索引；逐个候选相位手算/独立复算损失和 argmin |
| 正常/偏移 | q=0、q=±1、±4、±7 样本；无噪声和不同 SNR | 无噪声下估计命中网格相位，q=0 不发生一符号索引错位；q 正负的方向均与定义一致 |
| 噪声和估计误差 | 0、6、12 dB；独立 seed、多组 pilot/payload；记录 MAE、精确命中率、失败率和置信区间 | 以最终 MSE 算法和独立 oracle 重复校准后锁定门槛。当前不同目标函数的探索只支持暂定核验点：MAE 0 dB ≤1.25 sample、6 dB ≤0.5 sample、12 dB ≤0.25 sample；超出时先调整 SNR/pilot/算法并重测，不为通过验收改参考比特 |
| 补偿与公平比较 | 同一 challenge 的 q_c=0 与用户补偿 q_c，固定收到的数据、bits、噪声、payload 索引 | API 回传 n_compared 一致；独立计算错误数和 BER 与响应完全一致。总体趋势按 SNR/偏移分组比较，单次不得断言一定变好 |
| BER 对齐 | pilot、两端 4-symbol guard、滤波群延迟、payload 起止索引 | 每个 payload 符号恰好比较一次；pilot/guard 未计入 BER；明确任何丢弃窗口及原因 |
| 输入和状态 | 范围端点、越界 q、浮点/布尔 q、NaN/Infinity、非法 seed、错误 ID、过期 ID、乱序请求 | 422/404/409 符合契约；输入错误不改变已有 challenge |
| 答案隐藏 | challenge 创建、measurement、错误 diagnosis、compensation 响应 | feedback 前响应和前端状态不含真实 q、真 fault class、内部 seed、payload bits；正确流程 feedback 后才揭示 |
| Stage01–07 回归 | 完整 backend pytest；frontend lint/build；旧路由/API契约冒烟 | 旧测试无回归；stage01–07 请求/响应和导航保持原行为 |
| 浏览器与布局 | 创建、观察图表、诊断错误/正确、测量、修改补偿、查看复盘、错误重试；375/768/1440px | 操作链可完成，BER 数字对应 API，键盘/焦点和错误播报可用，无页面横向溢出、控制台错误或答案提前泄露 |

MAE 初始目标有小型数值探索作依据，但数值探索用的相关分数与推荐 MSE 并不相同；必须由最终 MSE 的独立 oracle 和另一组 seed 复核后才能锁定。BER 验收应限定在明显非零 q 组的配对总体比较并报告置信区间；无偏移组可能因估计噪声而变差，不承诺单个 challenge 必定下降。若数值试验达不到门槛，应修订 SNR 范围、pilot 长度或相位网格，而不是改参考比特或过滤坏样本。

## 8. 预计修改范围与实施次序

### 预计文件

- 新建 backend/timing_sync.py：RRC pulse、过采样波形、匹配滤波、pilot timing search、固定数据 BER 与输入校验。
- 修改 backend/main.py：新增 Stage08 Pydantic models、challenge cache、create/measurement/diagnosis/compensate/feedback endpoints。
- 新建 backend/test_timing_sync.py（必要时另有 API 专测）：独立 oracle 和状态/隐藏测试；不重写既有 Stage01–07 测试。
- 新建 frontend/src/TimingSyncApp.tsx 与 TimingSync.css。
- 修改 frontend/src/Router.tsx、frontend/src/AppShell.tsx 接入 #/stage08。
- 只有当既有 ChartFrame 无法表达必要图例/图层时，才考虑小幅扩展 frontend/src/DataViz.tsx；不得重做全局视觉系统。
- 不改 backend/bpsk_simulator.py、Stage01–07 专属算法文件及既有页面样式；不改 requirements/package dependencies。

### 顺序与估时

1. 建立独立数学 oracle 和数值基线，锁定索引/延迟/噪声定义：约 0.5–1 人日。
2. 实现隔离模型、估计器和直接函数测试，再实现 API 状态和数据隐藏测试：约 1–1.5 人日。
3. 接入路由与页面图表/教学操作，完成 API 异常与响应式交互：约 1–1.5 人日。
4. 跑全回归并实测 375/768/1440 三种宽度，修复本功能引入的问题：约 0.5–1 人日。

整体约 3–5 人日，前提是独立 oracle 证明有限网格估计可满足教学目标，且浏览器验收环境可用。估时不包含 Gardner/时钟漂移等推迟项目。

## 9. 主要风险与待验证假设

1. **索引/延迟错误**：Tx/Rx 两段 RRC、帧保护、过采样偏移叠加容易造成 ±1-symbol 错位。独立标量/直接卷积 oracle 是进入前端实现前的阻断项。
2. **估计可辨识度**：低 SNR 下有限 pilot 的目标函数可能平坦或多峰；challenge 初始 SNR 与 pilot 长度需结合多 seed 置信区间调整。
3. **采样离散化**：S=16 只有 Ts/16 分辨率。若用户期待更细连续时间补偿，需要插值器，不能把粗网格估计包装成精密定时恢复。
4. **噪声标定**：每样本 σ、单位能量离散脉冲和 matched-filter 输出方差必须一起验证；否则理论 BER 参考线无效。
5. **cache 部署边界**：既有内存 cache 只适合单进程/教学运行；多 worker 需要共享 challenge 存储，但本轮没有证据表明当前部署要求多 worker。
6. **挑战泄露与复现**：不能把 bits、真 q 或 server seed 放在创建/测量响应。只在完成反馈时揭示真值，再提供 seed 重现。
7. **频偏/相位混杂**：MVP 假设 carrier 已同步。真实载波频偏会在 pilot 中产生随时间旋转的相位，污染定时目标函数；不得把这种失败称作定时算法本身的定论。

未验证事项：尚未检查远端 GitHub 实时 main；未实现 Stage08 模型或 API；当前探索脚本没有保存为测试资产，需在获准实施后由独立测试代码重新实现并复现；没有生产浏览器页面可供 Stage08 视觉验收。

## 10. 方案结论

建议进入 Stage08 实施，但以“先锁定独立数值 oracle 和群延迟/BER 索引”为第一道门槛。采用固定参数的 RRC 过采样链路、已知 pilot 的有限网格 timing estimate，以及同一接收数据上的手动采样相位补偿。复用 challenge API 生命周期和现有页面壳层；保持 Stage01–07 及依赖不变。
