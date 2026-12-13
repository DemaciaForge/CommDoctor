# 第三方依赖与素材许可状态（候选包内部记录）

- Python 依赖精确版本见 `backend/requirements.txt`。现有 v5 许可盘点依据本机安装元数据，列出 FastAPI、Uvicorn、NumPy/SciPy、pytest、httpx、Pydantic 等常见许可类别；没有逐一核实本候选 ZIP 对应 wheel、所有传递组件和 NOTICE/版权文本。
- npm 依赖及锁定版本见 `frontend/package.json` 与 `frontend/package-lock.json`。既有盘点统计 70 个 lock 条目 license 字段，但未逐项核验实际许可文本、版权和 NOTICE 义务。
- `frontend/public/favicon.svg` 被页面引用，`frontend/public/icons.svg` 未见源码引用；两者的来源 URL、作者和许可仍未确认。此包保留素材，没有删除或重写。
- 锁定基线没有根 `LICENSE`、`NOTICE` 或 `COPYING`；README 原许可状态为待定。项目代码权利人及公开再分发授权未核实。

本文件仅记录核验缺口，不是法律意见、许可证或授权声明。候选 ZIP 仅供内部审阅。
