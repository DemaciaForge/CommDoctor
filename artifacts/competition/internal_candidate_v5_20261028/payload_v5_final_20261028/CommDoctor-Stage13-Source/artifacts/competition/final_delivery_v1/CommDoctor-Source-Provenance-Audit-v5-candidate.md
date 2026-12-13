# CommDoctor 来源与权利归属核查（v5 候选）

## 可核实事实

- 候选源码锁定 Git 提交 `159ff7f58e171b15467c063c0b34c3e015f2e92a`。提交历史的 author 字段只显示 `DemaciaForge <DemaciaForge@users.noreply.github.com>`；GitHub contributor API 也只返回 `DemaciaForge`（49 次贡献）。这只能确认版本控制记录，不能证明账号实际权利人、团队成员授权、AI 辅助代码的法律权属或素材权利。
- 已配置的 Git remote 为项目自身 GitHub 仓库；没有发现标示为上游的额外 remote。历史和来源标记搜索没有发现明确引入某个完整第三方通信教学项目的证据；这不是完全自主原创的证明。
- 仓库 README 明确将许可证写为“待定”，并称未授予明确的开源使用、修改或再分发许可。Git 根树和 GitHub License API 均未发现有效根许可证文件/登记。
- `frontend/public/favicon.svg` 被 `frontend/index.html` 引用；`frontend/public/icons.svg` 未发现源码引用。两者来源、作者及使用许可在仓库记录中均未能核实。
- npm 锁文件的 70 个包条目均含 license 字段：MIT 54、Apache-2.0 2、MPL-2.0 12、ISC 1、BSD-3-Clause 1。这是锁文件元数据，不等同于逐包审阅许可证文本、版权声明和传递依赖义务。
- `backend/requirements.txt` 锁定 FastAPI 0.115.5、Uvicorn 0.32.1、NumPy 2.1.3、SciPy 1.14.1、pytest 8.3.3、httpx 0.27.2、Pydantic 2.9.2。当前机器上已安装发行包的 metadata/license 文件显示 FastAPI MIT、Uvicorn BSD-3-Clause、NumPy BSD 系列并含额外组件声明、SciPy BSD 系列且打包二进制含额外组件、pytest MIT、httpx BSD-3-Clause、Pydantic MIT。机器安装元数据不能替代对准确 wheel、构建选项、传递组件和随包 NOTICE 的完整核查。

## 未确认事项与交付影响

1. 项目权利人/所有贡献者是否授权赛事平台接收、公开展示或再分发源代码；缺少签署的团队成员与贡献者确认。
2. AI 辅助开发产物、第三方直接引入代码是否有来源清单或逐文件作者记录。
3. 依赖及其打包的传递/二进制组件是否需要随包附带许可证文本或 NOTICE；需要按实际交付环境复核。
4. `favicon.svg`、`icons.svg` 的作者、来源 URL 和许可证明。
5. 若赛事只要求评审私下查阅源码，适用授权与公开下载是否不同，需赛事组织方确认；不得由本审计代替法律判断。

**结论：根许可证缺失本身不自动证明作品不能参赛，但 README 明确未授予再分发许可；在权利人及赛事提交范围未确认前，这构成提交源码副本（尤其公开源码包）的阻断项。不得补造 LICENSE/NOTICE 或推断为完全自主原创。**
