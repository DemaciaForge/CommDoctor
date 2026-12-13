# CommDoctor Stage11 Phase 1：突发错误与交织数学 Oracle 和契约锁定

## 1. 基线与范围

本轮只建立 Stage11「突发错误与交织抗干扰实验」的数学方案、独立索引 Oracle 和契约测试，没有实现生产交织器、突发信道、API、前端或持久化，也没有修改 Stage01–Stage10 生产模块及既有测试。

本次复核基线为：仓库 `https://github.com/DemaciaForge/CommDoctor.git`，工作树 `D:\CommDoctor\projects\CommDoctor-main`，分支 `main`，HEAD `378e065e6a2b20499ae700b07bb336418f71cf71`；`origin/main` 实测同为该 SHA。初始工作树已有多个未跟踪报告、`.agents/`、`.codex/`、`AGENTS.md`、Stage10 Oracle 与测试等，均保留。暂存区为空；本轮未执行 `git add`、commit、push、reset、checkout、restore、clean 或删除。

Stage10 的冻结接口作为后续适配边界：K=3、(7,5)、R=1/2、输出 `(g0,g1)`、初态/终态 0、两个零尾位；编码长度 `2(N+2)`；Viterbi 输出只含 N 个信息位。Stage11 Oracle 不复制编码器或 Viterbi。

## 2. 选定的交织算法与数学定义

Phase 1 固定单一矩形块交织器，参数为正整数 `rows`、`columns`，块容量 `B=rows*columns`。输入序列按行优先写入 `rows × columns` 矩阵；输出按列优先读取：对列 `c=0..columns-1`，再对行 `r=0..rows-1`，输出块内输入索引 `r*columns+c`。多块按输入顺序串接。

若输入长度 `L` 不是 B 的倍数，末块补 `P=ceil(L/B)*B-L` 个零。填充位参与交织后的物理传输长度，但不属于有效编码位；反交织接收完整填充块后只返回前 L 个有效位。空输入定义为零长度输出、零填充；`valid_length=0` 反交织返回空序列。所有维度、长度和位值错误均显式拒绝。

输出位置 `j` 保存一个独立来源表 `output_sources[j]`：有效位记录其交织前索引，填充位记录 `None`。来源表是数学映射证据，不调用生产实现。反交织按同一矩阵定义的逆排列恢复有效序列，因此 `deinterleave(interleave(x), len(x)) == x`。

## 3. 突发错误模型

MVP 定义为单帧、单次、连续整数区间。给定传输序列长度 `T`、起点 `s`、长度 `q`，合法条件为 `0 ≤ s ≤ T`、`0 ≤ q` 且 `s+q ≤ T`；错误位置精确为集合 `{s, s+1, ..., s+q-1}`。零长度突发合法且翻转数为零；跨帧、越界、负值和超过序列长度的输入拒绝，不静默截断。需要随机起点时，Oracle 的 `seeded_burst_start` 使用显式非负 seed 和局部 RNG，结果可重放，不依赖全局状态。

`flip_at` 只翻转指定传输坐标，每个位置只能出现一次，实际翻转数量严格等于位置集合大小。报告和未来 API 必须分别记录：信道翻转数 `q`、硬判决相对发送码字的错误数、Viterbi 信息错误数；三者不能混为一个 BER。

## 4. 交织前后索引示例与公平对照

手工输入 `[0,1,0,1,1,0]` 使用 2×3 块，矩阵为两行 `[0,1,0]`、`[1,1,0]`。列读输出为 `[0,1,1,1,0,0]`，来源索引为 `[0,3,1,4,2,5]`，逆排列逐位恢复原序列。

对 Stage10 payload `(1,0,1,1,0)`，编码长度为 `2*(5+2)=14`。2×3 交织后物理长度为 18，4 个位置为填充。无交织链路在编码坐标上定义突发；有交织链路在 18 个传输坐标上定义同样的起点和长度，再用反交织恢复给 Viterbi 的 14 位序列。两条链路共享 payload、编码契约、突发长度/传输坐标约定和信息 BER 分母 N；编码通道统计分母是有效编码位数 14（实现阶段需明确填充位不计入该统计），译码信息统计分母是 N。交织可能把连续传输错误映射成分散的编码坐标，也可能落在相近位置或填充位置；它不保证每个随机样本的 BER 都降低。

## 5. 独立 Oracle 与适配说明

`backend/tests/oracles/stage11_interleaving_oracle.py` 只使用显式行列索引、来源表和集合运算，不导入生产交织器，也没有复制生产代码。它提供 `interleave`、`deinterleave`、`burst_positions`、`seeded_burst_start`、`flip_at` 和 `mapped_burst`。Stage10 编码与 Viterbi 仅在契约测试中通过现有生产入口做适配检查；期望的交织排列、填充边界和突发坐标由独立 Oracle 生成。

## 6. 契约测试与实际结果

新增 `backend/test_stage11_interleaving_oracle.py`，覆盖 1×1、单行、单列、常规矩形、非整块、空输入、最小长度、4097 位大尺寸夹具、穷举小尺寸双射、零/单/末端突发、越界和跨帧拒绝、seed 重放、精确翻转计数、联合映射、填充位隔离、尾位剔除和 N 分母。测试还在临时夹具中验证错误读取顺序、错误逆排列、遗漏块和错误 BER 分母会被检测；没有修改生产源码做变异。

本轮实测命令与结果：

- `python -m pytest -q test_stage11_interleaving_oracle.py`：**24 passed**。
- `python -m pytest -q test_stage10_mathematical_oracle.py test_stage10_convolutional_coding.py`：**34 passed**。
- `python -m pytest -q`（backend）：**620 passed, 5 warnings**，退出码 0。5 条 warning 来自既有 NumPy 溢出边界和 HTTPX 内容参数弃用提示。
- `git diff --check`：退出码 0；新增文件未发现尾随空白或空白错误。

## 7. Git 完整性与限制

HEAD、分支和 `origin/main` 未变化，暂存区保持为空；tracked 生产源码未被本轮修改，原有未跟踪文件均保留。本轮没有声称 Stage11 已实现、API 已可用或可发布。

尚未验证或尚未实现的内容包括：真实生产交织器与突发信道、填充位在生产编码 BER 统计中的最终字段契约、FastAPI/前端、跨帧协议、多帧同步、软判决、随机突发统计、多径/频偏/相位联合故障，以及真实浏览器和远端部署证据。

## 8. Phase 2 生产实施建议

先在生产模块中实现与本 Oracle 相同的 `rows/columns`、填充和来源坐标契约，并以固定小例子和属性测试锁定双射；然后实现显式单帧突发信道，返回翻转坐标和实际错误数。链路集成应按“编码 → 交织 → 传输坐标突发 → 反交织 → Viterbi → 信息 BER”执行，分别输出信道错误和译码信息错误。API 再增加有界参数校验、确定性 seed 和两条公平对照链路；最后才加入前端展示和实验历史。每一步都应保留 Stage10 的尾位及 BER 分母契约，并用本 Oracle 的变异负对照证明测试有效。

**结论：Phase 1 通过。** 数学模型、独立 Oracle、关键契约和变异检测已通过本轮实测；Stage11 生产功能仍需按 Phase 2 计划实现和重新验收。
