# CommDoctor v6 候选包修正报告

审计/制作日期：2026-10-28（Asia/Shanghai）  
项目：`D:\CommDoctor\projects\CommDoctor-main`  
锁定基线：`159ff7f58e171b15467c063c0b34c3e015f2e92a`  
状态：**内部候选；授权未闭环，不得作为已获公开再分发授权的正式源码包。**

## 1. 范围与保护边界

本轮只处理交付材料。已复核分支 `main`、HEAD 与锁定基线一致；没有安装依赖、启动服务、运行测试、切换分支、stage、commit、push、删除或覆盖既有文件。v5 ZIP、`submission_pack_v1`、历史审计目录和仓库生产源码均保留原样。v6 的新文件全部写入本目录。

赛事当前明确的信息仍只有“完整作品文件的网盘链接”；本报告中的目录、文件清单和可选材料是交付建议，不是官方强制的压缩包内部格式。

## 2. 追溯核实结果

### 五个额外 Oracle 文件

五个文件均可在锁定工作树的未跟踪路径中找到，并在 v5 internal final-v2 ZIP 中逐字出现，路径和 SHA-256 已在 v6 manifest 中核对：

- `backend/test_stage10_mathematical_oracle.py`（10,824 bytes，`4002e6…cfc94`）
- `backend/test_stage11_interleaving_oracle.py`（5,976 bytes，`c5a638…18803`）
- `backend/tests/oracles/__init__.py`（76 bytes，`09f2b0…881b62`）
- `backend/tests/oracles/stage10_convolutional_oracle.py`（8,114 bytes，`473477…c44b5`）
- `backend/tests/oracles/stage11_interleaving_oracle.py`（5,083 bytes，`d3f75d…c07c4`）

`artifacts/stage10-phase1-mathematical-oracle.md` 明确列出 Stage10 的 3 个新增文件、独立标量卷积码 Oracle 和 16 passed 专项结果；`artifacts/stage11-phase1-interleaving-oracle.md` 明确列出 Stage11 测试用途、独立索引 Oracle 和 24 passed 专项结果。两份报告还说明 Oracle 不导入/复制生产交织器或编码器。由此可以核实“文件名、用途、对应阶段测试和历史结果”；不能核实它们已合入锁定 commit、作者身份或再分发许可。v6 将其保留为“基线外测试补充”，没有伪造 Git 历史，也没有把它们称为正式基线源码。

### README 与验收报告

v5 README 的主体仍只描述 Stage01–03，并写“411 项全部通过”；v5 包内 Stage13 验收记录则写 `729 passed, 5 warnings`，另有各阶段历史数字，口径不一致。本轮未运行测试，无法用新数字消解差异。v6 README 改为 Stage01–Stage13 功能导航，并明确测试命令是入口、打包阶段未运行测试，不再写 411/729 为当前通过数。历史数字单独放在 `docs/ACCEPTANCE-SUMMARY.md`，明确“非本轮重测”。

### 两版九页 PDF

`submission_pack_v1/CommDoctor-技术文档-候选-v2.pdf`：961,638 bytes，SHA-256 `8a91cdf34f1f74cb1789c00672413d2f97bd09787a295e0698bb15b459fc2ff9`，9 页。旧 `CommDoctor-技术文档-候选.pdf`：847,735 bytes，SHA-256 `3f12d001b1eba09d248b6d1438b5fd16d68eb6d5c8980ea25a377a69cc6965eb`，9 页（正文可抽取文本约 3716 字符）。两版第 1–8 页视觉/正文基本相同；第 9 页不同，v2 增加引用、证据边界、赛事边界和授权说明。v6 只复制 v2，并在 `CANDIDATE-VERSION.md` 记录来源；不复制旧 PDF、v3 DOCX 或同名 Markdown，避免多套“正式介绍”并存。

### ZIP 外侧清单和 SHA 配对

`internal_candidate_v5_20261028/CommDoctor-Source-Manifest-v5-candidate.csv` 的 139 行逐项匹配 `CommDoctor-Stage13-Source-v5-candidate.zip`；它不匹配目标 `...internal-candidate...final-v2.zip`，后者有 3 个差异（候选说明、审计说明、包内 manifest）。`CommDoctor-Source-SHA256-v5-candidate.txt` 同样写明 `CommDoctor-Stage13-Source-v5-candidate.zip`，哈希 `d8a59aa5…e5ea9`，不是目标 ZIP 的哈希 `3ccbe499…0ea2e`。v6 重新生成独立 manifest 和 sidecar，仅针对 v6 ZIP。另对历史 `final_delivery_v1` 三组文件做了实包核对：v2 的 SHA 文件是逐文件哈希清单（不是 ZIP 单文件 sidecar），其 133 行路径/大小匹配 v2 ZIP 的 133 项；v3 的 manifest 为 135 行、v4 为 139 行，分别逐项匹配对应 ZIP 的路径和大小。v3 sidecar 指向 `CommDoctor-Stage13-Source-v3.zip`，哈希 `f4097f424c2f2ad315fd9d4918d95806599efe4e9e5193561159c45963f32ec4`，文件大小 1,264,777 bytes；v4 sidecar 指向 `CommDoctor-Stage13-Source-v4.zip`，哈希 `9e0743344fc1ae9916a8aed30dcf57f81bd249ad7d52efa9815ba3bf3f206dd1`，文件大小 1,271,503 bytes。`CommDoctor-Delivery-Audit.md` 把 v3 哈希写在 v4 路径旁，并将 v3 的 1,264,777 bytes 标成 v4 大小，属于报告版本/数值错配；本 v6 报告以上述实包与 sidecar 校验结果为准。

### 许可证、SVG 和代码授权

`backend/requirements.txt` 固定 fastapi 0.115.5、uvicorn 0.32.1、numpy 2.1.3、scipy 1.14.1、pytest 8.3.3、httpx 0.27.2、pydantic 2.9.2；`frontend/package-lock.json` 有 70 个 package 条目，license 字段统计为 MIT 54、MPL-2.0 12、Apache-2.0 2、ISC 1、BSD-3-Clause 1。该统计只是 metadata 盘点，不等于逐项许可文本/NOTICE 审核；Python 发行物还带传递组件。`frontend/public/favicon.svg`（页面引用）和 `icons.svg`（未发现源码引用）的来源、作者和许可均未确认。仓库根没有 `LICENSE`、`NOTICE`、`COPYING`；项目代码公开再分发权仍未核实。v6 记录缺口但未添加许可证或删除素材。

## 3. v6 内容和验证

v6 ZIP：`CommDoctor-Stage13-Source-v6-internal-candidate-20261028.zip`。内容构成为：

- `backend/` 59 个文件：生产后端、必要测试、Stage10/11 Oracle 补充、requirements；
- `frontend/` 46 个文件：React/Vite 源码、public SVG、package manifest/lock；
- 根 `.gitignore`、改写后的 `README.md`、`CANDIDATE-VERSION.md`；
- `docs/` 8 个文件：选定 v2 PDF、非本轮重测验收摘要、四份脱敏 Prompt 快照及索引、许可状态说明。

验证结果：

- ZIP 116 个文件，未压缩 1,878,178 bytes，ZIP 大小 1,062,182 bytes；`ZipFile.testzip()` 返回 `null`；独立解压得到 116 个文件。
- ZIP SHA-256：`f937e01900f53874aa43c12027ec64fe83b943318e4b31608fba60e3e23788c6`，与 `CommDoctor-Stage13-Source-v6-SHA256.txt` 一致。
- v6 manifest 116 行逐项核对：路径存在、字节数和 SHA-256 全部一致；未发现绝对路径、归档穿越路径、`.env`、私钥/常见密钥模式、`node_modules`、`__pycache__`、`.pytest_cache`、`dist` 或 `.vite`。
- PDF 在解压后可读，9 页；README、版本说明、验收摘要均明确锁定基线、候选状态和“本轮未运行测试”的边界。
- 最大单文件为 PDF 961,638 bytes；没有发现不必要的大型构建产物。

## 4. 交付判断和材料边界

评委拿到链接后可以从 PDF 识别项目、从 `README.md` 找到源码/依赖/启动命令、从 `backend/` 和 `frontend/` 找到测试与运行入口、从验收摘要了解历史条件结果及 Stage01 路由限制。v6 没有重复旧 PDF、DOCX、历史审计报告、录制日志或旧清单；这些材料仍留在原目录供内部追溯。

建议保持在完整作品包中的内容：源码、必要测试、Python requirements、npm package manifest 与 lock、更新 README、单一 v2 PDF、精简验收摘要和准确的 v6 manifest/SHA。v6 当前 ZIP 已包含四份脱敏 Prompt 快照及索引（`docs/ai-prompt-snapshots/`）；该纳入是交付建议，不代表赛事官方要求，也不替代负责人对外发快照的最终审阅。可选增强内容是精选截图或演示视频，均非已知官方必交项。Git 历史摘要、完整历史报告、录制脚本和内部风险报告继续单独提交或内部留存，不应为重复而塞入 ZIP。

## 5. 未解决事项和最终结论

仍需人工确认：项目代码及 SVG 的权利人/公开再分发授权；Python/npm 依赖完整版权与 NOTICE 义务；学校正式报名细则、链接权限和是否要求 Prompt/视频/截图；Stage01 直接 hash 路由缺陷是否在正式演示前处理；干净环境安装、当前 pytest/lint/build 和浏览器行为。本轮没有声称这些已通过。

**最终结论：v6 可继续交付核验，但因授权和来源问题仍须保留为内部候选包；仍需修正/确认后，才可能进入正式重打包或网盘交付。**

