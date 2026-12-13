# 候选包版本说明

- 标识：CommDoctor Stage01–Stage13 internal candidate v6
- 锁定 Git 基线：`159ff7f58e171b15467c063c0b34c3e015f2e92a`
- 源码来源：`internal_candidate_v5_20261028/CommDoctor-Stage13-Source-v5-internal-candidate-20261028-final-v2.zip` 中的 `.gitignore`、`backend/`、`frontend/` 文件。
- 交付文档：README 为本候选版改写；作品介绍只保留 `submission_pack_v1/CommDoctor-技术文档-候选-v2.pdf`；另附精简历史验收摘要、Prompt 脱敏副本及许可状态说明。
- 五个额外 Oracle 文件：`backend/test_stage10_mathematical_oracle.py`、`backend/test_stage11_interleaving_oracle.py`、`backend/tests/oracles/__init__.py`、`backend/tests/oracles/stage10_convolutional_oracle.py`、`backend/tests/oracles/stage11_interleaving_oracle.py`。它们不在锁定 commit 的 Git tree 中。Stage10/11 阶段报告分别记载其新增文件名、用途与当时测试，但未找到可证明其作者身份或合入目标基线的 Git commit；因此标记为基线外测试补充，不作为正式源码基线内容。
- 其余源码对照：上一轮只读审计记录 100 个源文件经换行归一后与锁定基线相同；本轮沿用该证据，未重跑逐文件全树比对。
- 本轮未安装依赖、未运行测试、未启动服务。未修改生产源码、测试实现、配置或依赖文件；测试文件只从候选 ZIP 原样复制。
- 状态：仅供内部候选审查。未授权公开分发。
