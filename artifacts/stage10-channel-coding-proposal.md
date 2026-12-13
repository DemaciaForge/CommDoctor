# CommDoctor Stage10：信道编码与纠错译码实验室技术方案

日期：2026-10-25（Asia/Shanghai）  
仓库：`D:\CommDoctor\projects\CommDoctor-main`  
目标分支：`main`  
范围：只读项目调查、Stage10 技术规划与正式报告  
状态：本轮只新建本方案报告；未修改生产源码、测试、配置或依赖，未暂存、提交或推送。方案中的接口、算法参数及验收条件均为待实施设计，不能视为已验证实现。

## 1. 决策摘要

Stage10 推荐只交付一种固定参数的**约束长度 K=3、码率 R=1/2、生成多项式 (7,5) 八进制的卷积码**，配套终止式 Viterbi 最大似然译码。首版从硬判决输入开始；保留同一 Viterbi trellis 的软判决作为后续扩展。比较系统采用相同原始信息比特、相同信息位能量 Eb、独立且可复现的噪声流和完整固定统计区间。编码帧在末尾追加两个零尾比特；尾比特和对应编码输出不计入 BER。

实施顺序应是先冻结比特序、状态转移、终止、能量定义和 BER 分母，再写独立 oracle；oracle 通过后才实现生产编码器/译码器，最后接 API 与 UI。教学页面只报告当前固定实验的结果，不承诺编码在每组有限样本中都降低 BER。建议进入正式实施，但必须先解决第 12 节的数学契约阻断项并通过阶段 1 oracle。

## 2. 仓库核验与现状调查

### 2.1 Git 与文件状态

本轮执行开始时在 `D:\CommDoctor\projects\CommDoctor-main` 只读核验：

- 分支：`main`。
- `HEAD`：`6cd682d1ffc15128c75a282d3facbf711bc8714a`。
- 本地 `origin/main`：`6cd682d1ffc15128c75a282d3facbf711bc8714a`。
- `git ls-remote origin refs/heads/main`：远端 `main` 也为 `6cd682d1ffc15128c75a282d3facbf711bc8714a`。
- tracked 工作区 diff 为空，暂存区 diff 为空。
- 原有未跟踪项：`.agents/`、`.codex/`、`AGENTS.md`、`artifacts/stage01-07-uiux-audit-2026-10-23.md`、`artifacts/stage02-p2-round15-browser-acceptance.md`、`artifacts/stage08-timing-synchronization-proposal.md`、`artifacts/stage09-multipath-equalization-proposal.md`。全部保留。
- 报告写入前不存在 `artifacts/stage10-channel-coding-proposal*.md` 同名文件，本报告路径为 `artifacts/stage10-channel-coding-proposal.md`。

本轮开始与报告写入前检查均确认没有 tracked 或 staged 改动；唯一预期的新文件是本报告。Stage09 报告中的历史提交 `a3cbb797f88912828044423bb15f81cf3d07922b` 是功能提交，当前最终 HEAD 已是 `6cd682d…`，远端实时查询与本地一致。

### 2.2 项目约定及 Stage09 文档

已读取根目录 `AGENTS.md`。相关约定是：Stage 工作需明确范围；算法先定向验证再按风险回归；不要因非阻断 P2/P3 反复重构；未获授权不得删除用户文件或覆盖已有工作。本轮是规划，生产代码和测试一律保持只读。

已读取 `artifacts/stage09-multipath-equalization-proposal.md` 与 `artifacts/stage09-multipath-equalization-acceptance.md`。Stage09 报告称其功能提交为 `a3cbb797…`，最终交付为当前 `6cd682d…`。验收报告记录 Stage09 模块、API、`#/stage09` 页面和当时的自动化/浏览器结果；这些是文件中的历史记录，不是本轮重新运行的验证。报告标注键盘焦点自动化探针未验证。Stage09 的实验链仍是未编码过采样 BPSK/RRC、多径和 ZF/MMSE，与 Stage10 编码模块应保持隔离。

### 2.3 Stage01 BPSK/AWGN、BER、种子

已阅读 `backend/bpsk_simulator.py`、`backend/test_bpsk_simulator.py` 和 `frontend/src/App.tsx`：

- `BPSKSimulator.generate_bits(n)` 用实例 `numpy.random.default_rng(seed)` 生成 `int32` 0/1 比特。
- `modulate_bpsk` 映射 `0→−1, 1→+1`；`demodulate_bpsk` 以 0 为硬判决阈值（正值判 1）。
- `add_awgn` 的 dB 参数叫 `eb_n0_db`，但其噪声公式隐含每比特能量 `Eb=1`：线性 `γb=10^(Eb/N0_dB/10)`，实 AWGN `σ²=N0/2=1/(2γb)`，`σ=10^(−Eb/N0_dB/20)/√2`。Stage01 理论 BER 使用相干 BPSK/AWGN 基准 `Q(√(2γb))`，等价 `0.5·erfc(√γb)`。此约定适用于未编码单位幅度 BPSK，不能不加码率修正地套到编码波形。
- `calculate_ber_measured` 对匹配形状的原始发送/判决比特计算误码数和误码率；前端显示后端返回的仿真错误数与 BER。
- 给定 seed 可复现生成与噪声，但 RNG 序列受调用顺序和生成长度影响；新 Stage10 应使用有版本/域分离的独立 RNG 子流，不能让实现重排意外改变同一实验的噪声。
- 已读 Stage01 测试中的调制映射、无噪声还原、理论 BER、噪声方差和固定 seed 测试组织；本轮未执行测试。

### 2.4 API、Stage09 页面、路由和图表

已检查 `backend/main.py`、`backend/multipath_equalization.py`、`frontend/src/api.ts`、`AppShell.tsx`、`Router.tsx`、`DataViz.tsx`、Stage01 页面：

- FastAPI 路由与请求模型集中在 `backend/main.py`，Stage09 已采用 StrictInt、字段范围校验、`extra=forbid`、GUIDED/CHALLENGE 模式校验和有界进程内缓存。Stage10 可以增加独立 `stage10_coding.py` 算法模块，API 协调继续放 `main.py`，但不改 Stage01–09 算法行为。
- `frontend/src/api.ts` 提供统一 `apiUrl`、`apiRequest`、网络失败和 HTTP 错误解析；Stage 页面通过 hash 路由进入。
- `AppShell.tsx` 维护阶段导航；`Router.tsx` 对 `window.location.hash` 和 `hashchange` 作分发；`DataViz.tsx` 导出 `MetricGrid`、`ChartFrame` 与图例。新增 `/stage10` 导航并复用这些设施，不引入新路由、图表库或全局状态依赖。
- Stage09 页面已用 SVG、`ChartFrame` 和 `MetricGrid` 呈现波形、指标与复盘，可参考其视觉模式，不复制整页作为 Stage10 架构。

本节是源码静态调查；除 Git SHA/远端查询外，本轮未启动服务、执行测试或浏览器交互。测试与浏览器覆盖只能在实施验收时建立。

## 3. 纠错编码方案比较

| 方案 | 教学与实现 | 码率/开销 | 错误能力 | Stage10 适配性 |
|---|---|---|---|---|
| 三重复码 + 多数表决 | 非常直观：每位重复 3 次，多数恢复；编码器/译码器极易核对 | R=1/3；每个信息位发送 3 位，冗余 200% | 最小距离 3，可纠正每组三位中的 1 位错误，检测 2 位，但多数结果不提供一般检错保证 | 适合极短入门演示，但纠错过于局部，路径约束/译码过程不足以支撑独立完整阶段；也更浪费频谱 |
| 卷积码 + Viterbi | 有记忆的移位寄存器约束码字；动态规划在 trellis 上累积分支度量、保留 survivor 并回溯 | 固定 R=1/2；每个输入位产生 2 个编码位；尾终止每帧再增加 2 输入位 | 错误修正能力由路径距离、噪声和帧长度决定；不承诺固定每符号纠错数 | 推荐：可视化状态、路径度量与幸存路径，充分解释冗余跨时刻约束；参数仍可固定以便手算 |
| Hamming (7,4) | 块码、校验位与 syndrome 的教学很清晰；需固定生成矩阵、位序和综合征到错误位映射 | R=4/7；3 个校验位/4 个信息位，固定分块和尾块策略需要定义 | d_min=3，可纠正每块 1 位、检测 2 位；超出能力可能误纠正 | 是合理的第二教学码，但分块/填充与当前逐比特 AWGN 链路统计增加另一类边界，首版不如卷积码连贯 |

推荐一个实现闭环：卷积编码 + 硬判决 Viterbi。暂缓多算法下拉，避免多个算法都只得到浅层验证。重复码可作为页面中的概念对比文字或后续短演示，不作为并列生产路径。

## 4. 推荐算法及固定参数

### 4.1 卷积编码约定

所有多项式系数按“当前输入到较旧记忆位”的顺序明确规定。令输入为 `u[t]`，初态 `(m1,m2)=(0,0)`，状态含义为 `m1=u[t−1]`、`m2=u[t−2]`。每步先计算输出，再移位到 `(u[t],m1)`：

- `v0[t] = u[t] XOR m1 XOR m2`，多项式 `111₂ = 7₈`；
- `v1[t] = u[t] XOR m2`，多项式 `101₂ = 5₈`；
- 输出顺序固定为 `(v0,v1)`，无 puncturing，码率 R=1/2。
- `K=3`（含当前位与两个记忆位），2 个记忆单元，共 4 个状态。
- 每帧从全零状态开始，payload 后追加 `[0,0]` 两个 termination 输入位，把编码器确定性归零。tail bits 会生成编码符号，真实占用信道时间和能量，但不属于原始信息位或 BER 分母。
- 不支持任意初态、任意多项式、穿孔、截断模式、填充或用户自选约束长度。

### 4.2 Viterbi 解码约定

以一个候选状态路径的累计 Hamming 距离为分支/路径度量。每时刻每个目标状态保留最小代价前驱（survivor）；同度量时按固定规则选较小前驱 state，再回溯。起始只允许 state 0，终止只允许 state 0。对收到的 `2(N+2)` 个硬判决编码位做 trellis 译码，回溯完整输入后剥离末尾 2 个已知 termination bits，只返回 N 个信息比特。

- 硬判决 Viterbi：输入为 0/1 编码位，每分支以与预期 `(v0,v1)` 不同的位数作为代价。状态数/输入数固定，复杂度 `O(T·4·2)`，每步至多保存 8 条入边候选，T=N+2。需保存 survivor predecessor/decision 以回溯，内存 `O(T·4)`。
- 软判决 Viterbi：输入每个编码位的有符号可靠度/LLR 或接收实数，使用负对数似然/欧氏分支度量，定义符号和噪声方差后可改善性能，但输入约定、LLR 符号、饱和和度量数值稳定性扩大验证面。首版不开放软信息；接口可内部预留 likelihood 类型，但 MVP API 不接收不必要参数。
- 译码延迟：本首版离线整帧、已知终止状态、全帧回溯；页面可显示“需要完整帧后回溯”的性质，不引入流式/有限 traceback 延迟配置。
- 硬判决译码不会知道自己恢复失败；“不能保证纠正”必须在复盘中说明，不能用输出合法或终态为零当作译码正确的证明。

### 4.3 手算编码例

输入信息 `[1,0,1]`，尾比特 `[0,0]`，初态 00：

| 时刻 | 输入 | 旧状态 `(m1,m2)` | `(v0,v1)` | 新状态 |
|---:|---:|---|---|---|
| 0 | 1 | 00 | 11 | 10 |
| 1 | 0 | 10 | 10 | 01 |
| 2 | 1 | 01 | 00 | 10 |
| 3（tail） | 0 | 10 | 10 | 01 |
| 4（tail） | 0 | 01 | 11 | 00 |

编码结果按时间交织串接为 `11 10 00 10 11`，即 `[1,1,1,0,0,0,1,0,1,1]`，长度 10，终态 00。该结果是本报告独立按上述方程手算的预期值，不是生产实现输出。

## 5. 编码契约、帧长度和 BER 统计

令原始信息序列为 `b[0:N]`，编码器输入 `u=b || [0,0]`，长度 `N+2`；输出每输入位两个编码位：

`n_encoded = 2(N+2) = 2N+4`，`R_payload=N/n_encoded`（小帧的实际有效信息/信道位比）；渐近母码率 `R=1/2`。若报告“编码率”使用标准母码率，返回 `1/2`；另返回 `effective_frame_rate=N/(2N+4)`，避免把尾开销隐藏。

| 项目 | 定义 |
|---|---|
| 原始信息位 | N 个 `[0,1]` bit；未编码与编码对照共享同一份序列 |
| 编码器状态 | 00 初态，2 个记忆单元；每帧独立复位 |
| 终止 | 追加 2 个全零输入，发完 `2N+4` 个码位后状态归 00 |
| Viterbi 输入 | 编码流每一位的接收实数值经 0 阈值硬判决后的 0/1 序列，长度 `2N+4` |
| Viterbi 输出 | N+2 输入位估计；去掉固定末 2 位后返回长度 N 的信息估计 |
| 有效区间 | 原始 `[0,N)`；编码硬判决映射到 trellis 输入位中的前 N 个双位输出，仅作诊断指标 |
| 未编码 BER | `e_uncoded/N`，对同一原始 bits 的独立未编码信号通道判决 |
| 编码后码位 BER | `e_coded_channel/[2(N+2)]` 可诊断发送的整个码流，包括 tail；单独展示分子/分母并标为码位 BER，不与信息 BER 比高低 |
| 可选 payload 码位 BER | `e_coded_payload/[2N]`，只比较前 N 对编码输出；用于隔离 tail，不替代译码后 BER |
| 译码后信息 BER | `e_decoded/N`；分母必须是原始信息比特数 N |
| 终止位检查 | tail 输入的解码结果单独报告 0/2 是否正确，不计入 `e_decoded` 或其分母 |

统计必须对每次创建的固定帧一次性计算全部合法样本。禁止删除整帧、跳过失败 seed、仅统计译码成功的符号、依结果改变 N，或重抽噪声后保留更好的结果。零误码时 BER 为 0，但不能解释成真实 BER 等于零；可附带样本不确定性说明（例如“本次 N 位中观察到 0 个错误”），避免将有限实验当作总体保证。

## 6. Eb/N0、信号能量与 AWGN 契约

### 6.1 固定公平比较口径：每个原始信息位能量 Eb=1

Stage01 单位幅度 BPSK 的信息位能量为 1，实基带 AWGN 方差 `σ²=N0/2=1/(2γb)`。若 Stage10 编码 BPSK 仍用单位幅度 `±1`，每个编码位能量为 1、每个原始信息位近似发送 2 个码位，信息位总发射能量约翻倍；在相同“信息位 Eb/N0”标签下噪声不变，比较会给编码器额外能量，结论不公平。

因此 MVP 固定 `Eb_info=1`，并将每个编码符号振幅缩放为 `sqrt(R)=1/sqrt(2)`（母码率 R；不 puncture），使两个码位总能量每信息位为 1：`E_coded_bit=R·Eb_info=1/2`。tail 也按相同符号能量发送，所以终止开销的额外帧能量会如实列出。未编码对照振幅为 `sqrt(Eb_info)=1`。两路 AWGN 同一 `N0=Eb_info/γb`，方差 `σ²=N0/2`。信号模型分别为：

- 未编码：`x_i = (2b_i−1)·sqrt(Eb_info)`，`y_i=x_i+n_i`。
- 编码：`c_j∈{0,1}`，`x_c,j=(2c_j−1)·sqrt(R·Eb_info)`，`y_c,j=x_c,j+n_c,j`，其中 `j=0…2(N+2)−1`。
- `γb=10^(Eb/N0_dB/10)`，噪声每实采样方差 `σ²=Eb_info/(2γb)`，标准差 `σ=√(Eb_info/2)·10^(−Eb/N0_dB/20)`。

编码率影响的是编码位能量：固定信息位 Eb/N0 时 `Ec/N0=R·Eb/N0`。报告/API 同时返回 `eb_info=1`、`code_rate=0.5`、`coded_bit_energy=0.5`、`noise_variance`、`noise_std` 和每帧 `N`、`n_encoded_bits`、`total_encoded_energy`。不得让 UI 将“单位编码位能量时的 Ec/N0”标签为信息位 Eb/N0。

### 6.2 公平随机实验与可复现性

同一 seed 下先生成唯一信息位数组，再分别产生未编码和编码波形。未编码比特数 N 与编码码位数 `2N+4` 不同，因此不可能把同一条长度噪声数组逐样本用于两种不同发送序列并宣称为相同物理噪声。正确契约：对同一 `Eb/N0`、同一 `Eb_info` 生成各自长度匹配的 AWGN；由 seed 的域分离子流（例如 bitstream/noise-uncoded/noise-coded 三个固定命名子流）重放，噪声序列相互独立但整个实验配对可重现。保证独立地重新调用未编码或译码 API 不会重新生成不同噪声：一次创建就缓存 bits、码字、两接收数组和所有判决。

若以后做多 seed 曲线/总体 BER 比较，应预注册 seed 列表、每个点 N、置信区间和计算方法，保留所有样本；MVP 单实验只给观察 BER，不以单点声称算法统计上必然改善。可以使用相同信息位序列形成配对差值，但两路噪声仍须各自按物理系统独立生成。误码事件的有限样本波动可能让编码方案在某一次、某个 SNR 下表现更差。

## 7. 页面实验流程和教学呈现

入口新增 `#/stage10`：

1. 固定方案说明“卷积码 K=3、(7,5)、R=1/2、终止式 Viterbi 硬判决”；用户只选 Eb/N0（MVP 范围建议与后端核定为 0–12 dB）与固定/有限的 N 选项，不开放生成多项式、码率、约束长度等配置。
2. 创建可复现信息位和两个独立接收链路；引导模式可设 seed，挑战模式如保留则在反馈前不返回 payload、真实比特或可直接揭示答案的完整码字。
3. 观察原信息位与编码位；建议显示短窗口并提供省略总长度，不把任意长数组一次渲染成 SVG；清楚标注 2 个尾输入与最后 4 个 tail 编码位。
4. 展示两条接收端噪声样本和零阈值硬判决；将“码位判决”与“译码的信息位”分开命名。
5. 执行 Viterbi 回溯，展示一段可读 trellis 路径和少量状态/路径度量/幸存路径变化，避免每个 symbol 绘出不可读的全量树。
6. 在相同原始 bits 上对照未编码 BER、编码通道码位 BER、译码后信息 BER，显示误码数/分母、R 和 tail 开销。
7. 基于本轮证据复盘：冗余位跨时间约束信息序列；AWGN 翻转/扰动接收码位；Viterbi 比较整个合法路径代价而不是逐位独立判决；有限噪声可能让错误路径成为最优；R=1/2 的吞吐/时长开销，tail 再带来短帧效率损失；编码可能改善但并不保证本次 BER 下降。

统一使用 `ChartFrame`/`MetricGrid` 或小型 SVG/表格。图表提供数值摘要和非颜色唯一提示。首版不需要挑战式答案门控，优先 guided 可复现实验；如果做 challenge，创建响应只可泄露展示所需的接收证据，秘密 payload/内部 seed 不得直接返回。前端不要自行重算 BER 或猜 tail 索引，全部由后端返回明确区间。

## 8. API 和数据结构草案（未实现）

建议使用独立 REST 资源，Stage10 API 仅负责新算法，不改 `/api/simulate`：

### 8.1 创建实验

`POST /api/stage10/experiments`

请求（建议）：

```json
{
  "mode": "guided",
  "eb_n0_db": 4.0,
  "n_information_bits": 256,
  "seed": 2026
}
```

参数固定在服务端版本化常量：`code_id="conv_k3_7_5_r12_terminated_v1"`、`K=3`、`memory=2`、`generators_octal=[7,5]`、输出顺序 `[g0,g1]`、母码率 `1/2`、零态初始、尾部 `[0,0]`、硬判决 Viterbi、振幅缩放 `sqrt(R)`。请求严格校验 mode、有限 SNR、位数范围、非负 seed；challenge 模式不接受 seed。`extra=forbid` 拒绝未知字段。

响应只返回展示所需内容：

```json
{
  "experiment_id": "…",
  "status": "created",
  "code": {"code_id": "…", "constraint_length": 3,
    "generators_octal": [7, 5], "output_order": ["g0", "g1"],
    "mother_rate": 0.5, "termination": "two_zero_tail_bits"},
  "energy": {"eb_n0_db": 4.0, "eb_info": 1.0,
    "coded_bit_energy": 0.5, "noise_variance": 0.19905,
    "rate_definition": "information_bits_per_two_mother_code_bits"},
  "lengths": {"n_information_bits": 256, "n_tail_bits": 2,
    "n_encoder_input_bits": 258, "n_encoded_bits": 516,
    "effective_frame_rate": 0.4961},
  "layout": {"information_start": 0, "information_end_exclusive": 256,
    "tail_input_start": 256, "tail_input_end_exclusive": 258,
    "encoded_payload_bits": 512, "encoded_tail_bits": 4},
  "preview": {"information_bits": [0,1], "encoded_bits": [0,1],
    "uncoded_received": [0.1,-0.3], "coded_received": [0.1,-0.3]},
  "uncoded": {"n_errors": 12, "n_compared": 256, "ber": 0.046875}
}
```

以上数值仅示意响应形状，不是实测结果。引导模式可以响应完整比特用于教学；若完整码字足以揭露 challenge 答案，则 challenge 隐藏它直到 feedback。

### 8.2 译码

`POST /api/stage10/experiments/{id}/decode` 请求体可为空或 `{}`；重复请求必须消费缓存的同一 coded received array，不可重新抽噪声。响应：

- `status`、`decoded_information_bits`（若不是 challenge）、可视化片段 `trellis_trace`（步索引、候选状态/分支度量/survivor/选中路径，限制长度）；
- `coded_hard_decisions`（引导或非挑战模式，完整长度或短预览 + 总长度）；
- `coded_channel_ber`：`n_errors`、`n_compared`、`ber`、明示包括 tail；可另给 `coded_payload_ber`（前 `2N`）；
- `decoded_information_ber`：`n_errors`、`n_compared=N`、`ber`、有效区间 `[0,N)`；
- `termination`：tail 输入估计与 `tail_bits_compared=2`，不得混入信息 BER。

### 8.3 复盘和错误

`GET /api/stage10/experiments/{id}/feedback` 要求已完成 decode，否则 409。返回教学解释、当前结果和限制；challenge 只能此时揭示需要公开的真实信息。未知/过期 ID 返回 404，模式不允许的字段或数值范围不合法返回 422。错误消息由统一 handler 转为可读 detail，前端通过 `apiRequest` 显示；网络失败提供显式重试按钮。实现前需查看 `main.py` 当前 Stage09 的错误格式并按项目统一处理。

缓存一次性保存 `seed/substream version`、信息位、码字、收发数组、判决和结果；大小限制及淘汰策略需设上限。进程内 cache 多 worker 不共享，若部署方式要求跨 worker 状态连续，必须确认当前运行拓扑并决定 session 路由/持久化，不能默认单进程。不可把 full 波形或隐藏答案意外塞进创建响应。

## 9. 最小架构与修改文件清单

实施时预计最小文件变更：

- 新建 `backend/stage10_coding.py`：常量、严格输入检查、卷积编码、AWGN、硬判决、Viterbi 和统计；不修改 `bpsk_simulator.py`。
- 修改 `backend/main.py`：Stage10 Strict request models、实验 cache、create/decode/feedback endpoints；复用 FastAPI 和统一错误处理。
- 新建 `backend/test_stage10_coding_oracle.py`：不调用生产 encoder/decoder 的独立手工 oracle。
- 新建 `backend/test_stage10_coding.py`：生产模块的性质、边界、数值、API/状态/隐私测试。
- 修改 `frontend/src/AppShell.tsx`：新增阶段导航项。
- 修改 `frontend/src/Router.tsx`：添加 `#/stage10` 页面分发。
- 新建 `frontend/src/ChannelCodingApp.tsx`、`frontend/src/ChannelCoding.css`：页面状态、请求、trellis 片段和复盘；复用 `api.ts`、`DataViz.tsx` 与现有设计 token。
- 只在实际需要时修改现有共享 CSS；不得为 Stage10 顺手重构 AppShell/DataViz 或 Stage01–09 页面。

不增第三方依赖；不更改 README/全局架构除非实施和发布流程明确要求。上述文件列表是方案，不代表已创建。

## 10. 独立数学 oracle 与验收设计

oracle 必须用测试内独立标量方程/手写有限状态枚举建立预期，不能调用生产编码器或译码器产生 expected。

1. **手工编码向量**：按第 4.3 节输入 `[1,0,1]`，手算每拍状态、双输出和尾终态；期望码字固定为 `1110001001`。改变生成多项式、位序、先移位/先输出或 tail 顺序的 mutant 均应失败。
2. **转移表**：独立穷举 4 个状态 × 2 个输入，列出 next state 与输出；验证所有 8 个转移和输出双位顺序。
3. **长度/终止**：N 个信息位必须产生 `N+2` encoder inputs、`2N+4` encoded bits；译码原始长度必须为 `2N+4`，信息输出 N、tail 输出 2、终态 00。覆盖 N 最小值、普通值和边界。
4. **无噪声 oracle**：独立编码合法帧并手工/独立状态搜索验证恢复；生产 decoder 输入独立已知码字后应精确还原原 bits 与 tail。再以穷举所有长度很短的信息序列覆盖全体。
5. **小型可纠正模式**：`[1,0,1]` 例的码字对 `[0,0]` 到 `[9,9]` 中任一**单个编码位**翻转，独立枚举所有以零态开始/结束的合法终止路径，验证该帧唯一最小距离路径仍对应信息 `[1,0,1]`。本测试的枚举逻辑必须独立于生产 survivor/traceback。
6. **不可保证案例**：构造合法但接收距离明显更接近另一条终止路径的硬判决序列（可用独立 trellis 枚举确定最小竞争路径并翻转其判决），验证 decoder 按 ML 选择该路径即可，不要求其总恢复真值；再覆盖高噪声/真实随机有限样本，断言只要求完整返回合法统计、不承诺 BER 改善。
7. **Viterbi 手算路径**：使用 2–3 步、至多 4 个 trellis 状态的小序列，对每条分支手算 Hamming 度量；检查同一目标状态两候选路径、survivor 选择、并列 tie-break、最终 state=00 限制、逆序回溯和去 tail。用独立 oracle 比较全路径枚举最优码字距离与 Viterbi 路径度量相等。
8. **硬判决输入**：明确实数 `y>0→1`、`y<=0→0`（含精确零 tie），先按振幅缩放和噪声生成接收样本，再比较阈值硬判决位；译码器本身只接收形状正确的二进制码位，不静默接收 NaN/复数/2D 浮点。
9. **能量和 BER oracle**：独立核算随机源长度、N、tail 2、码位数 `2N+4`、母码率、有效帧率、两个码位总能量、tail 能量、N0、实噪声方差和各 BER 的分子/分母。用人工 bits/decisions 各自造已知 0、1、多误码案例，并确认尾位误码只出现在 tail/coded 位指标。
10. **重放/噪声**：同 seed 和相同版本返回完全一致的信息 bits、码字、两路噪声、判决与 BER；改变 seed 至少能改变信息或噪声；创建后重复 decode 不得改变 arrays/结果。检查 RNG 子流分隔，防止在增加预览生成时更改噪声流。
11. **输入验证**：非 0/1、bool policy（按合同统一接受/拒绝）、空/多维数组、长度不符、非有限接收值、复数、字符串/object dtype、非有限或超范围 SNR、bool 冒充整数、负/过大 seed、非法 N、额外 API 字段、越界实验 ID；断言具体 ValueError/422 行为，不让 numpy 广播/整型回绕掩盖非法输入。
12. **回归**：定向 Stage10 oracle + API 测试；全量现有 backend pytest、前端 lint 与 production build；对 Stage01–09 API/旧路由做稳定性回归。保留原 Stage01 AWGN/理论 BER 行为，不把新码率修正改回公共函数造成兼容风险。
13. **变异强度**：至少验证交换 g0/g1、错一条 taps、多追加/少追加 tail、错误 sigma 缺失 R、BER 分母误用码位数、状态更新顺序颠倒、回溯反向错一位等 mutation 会被 oracle/专项测试捕捉。

## 11. 测试矩阵与浏览器验收

| 层级 | 覆盖 | 通过条件 |
|---|---|---|
| 数学 oracle | 手工向量、转移表、码长、终止、穷举短 trellis、单码位错误、竞争路径、Viterbi 回溯/度量 | 预期由独立手算/路径枚举产生；所有定义与实现一致 |
| 后端模块 | strict bits/array、噪声方差、energy scaling、seed 重放、N/tail 索引和统计 | 实测数组长度和分母严格符合契约，无困难样本筛除 |
| API | create → decode → feedback；409/404/422；重复请求、cache eviction、challenge 隐私 | 合法步骤可用，乱序与错误稳定可读；创建响应不泄露挑战答案 |
| 前端静态 | 类型检查/lint/build、导航/路由、请求/错误/加载/重试状态 | 不增依赖；单页组件复用既有工具 |
| 浏览器 E2E | 创建实验、展示比特/编码、通道判决、译码、BER 对比、复盘 | 所有关键界面数值与同次 API payload/response 对应 |
| 导航/可访问性 | 刷新、hash 前进/后退、键盘焦点/顺序、按钮状态、SVG 替代文本、错误公告 | 刷新后空态或有明示重建路径；Tab 焦点可见且顺序合理；错误有语义 |
| 响应式 | 375px、768px、1440px | 控件/指标可读，页面无不必要横向溢出，trellis/长位串可滚动且不撑破布局 |
| 回归/发布 | Stage01–09 全量回归、git diff 核对、最终验收报告 | 旧路由/API 行为无回归；所有通过数字来自本轮实际执行 |

浏览器需用真实本地前后端端到端操作，记录请求、响应、浏览器 console、刷新和 viewport；若当前浏览器自动化不能稳定检查键盘焦点，应标记未验证，不以原生 HTML 语义推断通过。挑战模式不可由浏览器网络响应泄露隐藏 bits/seed。发布阶段只有在用户授权实施/发布范围后才能执行对应 GitHub 写操作；本轮没有此授权，也不做发布。

## 12. 实施分阶段计划及退出条件

1. **独立数学 oracle 与手工案例**：冻结生成器方向、state 编码、输出位序、tie-break、零态终止和能量/统计契约；完成独立手算、短帧路径枚举和 mutation。退出：报告测试与手工表格一致，无依赖生产算法生成 expected。
2. **编码器、信道和译码器实现**：新建隔离模块，先编码/长度/终态，再按样本 Eb 口径生成 BPSK/AWGN 和硬判决，最后 Viterbi 与 tail 剥离。退出：阶段 1 oracle 全过，固定 seed 完全重放，无 Stage01 算法修改。
3. **后端 API 与正式测试**：实现 create/decode/feedback、响应区间与 cache 状态、异常语义和模式隐私。退出：API 输出由直接模块结果核对；N、tail、码位/info BER 的计数一一对账；重复请求不重抽噪声。
4. **`#/stage10` 前端**：复用 API helper/AppShell/DataViz，加入固定编码说明、实验、通道判决、trellis 片段、BER 与解释。退出：不复制 Stage09 状态/版式架构，不新增依赖；加载、错误、空态、重试均可操作。
5. **浏览器端到端验收**：完整操作实际 HTTP 流程；375/768/1440，导航、刷新、键盘、响应字段/图表一致性。退出：留下逐项真实证据；自动化不支持项目明确记录未验证。
6. **完整回归、验收报告与 GitHub 发布**：全量后端、前端 lint/build、git diff 检查、Stage01–09 回归，撰写报告并根据明确授权提交/推送。退出：不混入无关改动，远端发布后核对确切 SHA、作者、PR/分支状态；本轮停止在规划文档，不进入此阶段。

## 13. 风险、阻断项、暂缓范围

### 必须先解决的阻断问题

1. **状态/多项式定义**：生成器位序、state 含义、先计算输出还是先移位以及 tie-break 必须唯一、可手算；否则编码码字和 oracle 不具可比性。
2. **Eb/N0 统一**：API 明确 `Eb` 指原始信息位能量；编码调制振幅按 `sqrt(R)` 缩放，未编码振幅按 `sqrt(Eb_info)`；尾部能量和码率定义一并返回。该能量契约须由独立计算和未编码 Stage01 理论关系核验。
3. **长度/终止/统计**：tail 恰为两个输入零，生成 4 个 tail 码位；译码强制终态 0；全部指标的有效区间与分母固定，尾位不进入信息 BER。
4. **独立 Viterbi oracle**：短路径穷举独立计算所有合法终止路径度量，验证 survivor 和 traceback；只有“无噪声能译回”不足以验证 Viterbi。
5. **确定性和状态持有**：一次创建缓存唯一双通道随机实现；不能在 decode/retry 时更换噪声，也不能依赖浏览器随机种子冒充后端证据。

阻断项属于设计冻结/实施前验证工作，不是本轮需要停下报告的外部审批问题。无法解决某一项时应先修订数学契约再开始生产实现。

### 数学/数值风险

- 将编码位当成信息位计算 `Eb/N0` 会给码率 1/2 系统错误增加约 3 dB 的能量；量纲正确但口径错，结果可能看似合理。
- 用编码硬判决 BER 代替译码信息 BER，或把译码 bits 数当分母，会造成指标语义错误。
- traceback 次序、tail state、tie-break 和位对顺序错误可让常规随机测试偶然通过，必须由短帧精确 oracle 覆盖。
- 极长 N 的 survivor 内存与 API JSON 响应可能偏大；需有限输入范围、有限预览，不返回所有接收数据供 SVG 绘制。
- 有限 seed 下 BER 非单调；单次结果不能视为理论曲线或总体性能保证。
- Python `bool` 是 `int` 子类、浮点 NaN/Infinity、2D 数组和 NumPy 广播可能绕过表面校验；模块层/API 层都应建立严格合同。
- 多进程部署可能让进程内实验 cache 的创建与译码请求落到不同 worker。实施时应核实真实启动方式，超出 MVP 条件则先解 session 路由/存储阻断。

### 可延后 P2/P3 与明确暂不做

- 软判决 Viterbi、LLR 量化/裁剪、连续流和有限 traceback。
- puncturing、多码率/用户可配生成多项式、不同约束长度、多算法选择。
- Hamming/重复码生产实现，LDPC、Turbo、Polar 等高级编码，编码调制自适应。
- 瀑布图、多 seed 大规模 BER 曲线、置信区间批处理、性能基准和 GPU。
- FEC 与 Stage08 定时同步、Stage09 多径均衡、频偏、相位、MIMO/OFDM 的联合链路。
- 为加入 Stage10 而重构 Stage01–09、替换既有 RNG、改共享 BER 公共语义或增加第三方依赖。
- 与功能正确性无关的视觉微调；普通 P2/P3 不阻断主要闭环，登记后延后。

## 14. 是否建议进入正式实施

**建议进入正式实施，条件是阶段 1 oracle 成为明确闸门。** Stage10 核心价值是信息位能量口径和终止式卷积码下的 Viterbi 全路径约束；实施优先级为数学契约、独立路径 oracle、编码/译码正确性、能量与 BER 一致性，之后才是 API/UI 和教学体验。首版只实现一个固定参数编码/译码器，工作范围可控且适合系统教学。

本轮报告推荐使用固定 K=3、(7,5)、R=1/2、两尾位、硬判决、强制零态终止；这是待实现的方案决定，不代表源码中已有此能力。当前源码实际确认的部分只有 Stage01–09 的通信链路、API/路由/图表结构和 Git 基线；Stage10 的编码结果、译码性能、噪声/BER API、测试和浏览器行为都必须在正式实施中实际验证。

