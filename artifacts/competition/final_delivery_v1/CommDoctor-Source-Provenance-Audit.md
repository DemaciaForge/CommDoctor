# CommDoctor 来源与 Git 审计

审计时间：2026-10-28（Asia/Shanghai）

## 可核实事实

- 本地工作树：`D:/CommDoctor/projects/CommDoctor-main`；分支 `main`；HEAD 为 `159ff7f58e171b15467c063c0b34c3e015f2e92a`。
- 本地 `origin/main` 指向同一基线；通过 GitHub `refs/heads/main` 实时查询到 `bbd2f18fbb2e9a331609025f01dda4c1662570ac`，因此远端在本次审计时已有领先提交。本轮没有拉取、合并、提交或推送。
- `git remote -v` 只发现 `https://github.com/DemaciaForge/CommDoctor.git`，未发现上游 remote。没有证据证明该仓库基于某个完整既有作品改造；这也不等于已经证明全部代码原创。
- README 将许可证写为“待定”，仓库根目录未发现 LICENSE、NOTICE 或 COPYING。Git 作者和仓库归属只能说明版本控制信息，不能单独证明全部版权归属。
- 代码使用公开通信模型和算法（BPSK、AWGN、RRC、Viterbi、LMS 等）；审计未发现明确复制第三方完整源码的记录。`favicon.svg`、`icons.svg` 等资源的来源/许可没有足够证据，列为待核实。
- README 明确记录由 Claude Code 辅助开发；仓库没有证据表明接入了 AI 测试平台。pytest、数学 Oracle、lint/build 和浏览器流程属于自动化或独立验证，应与 AI 驱动测试区分。

## 结论、风险与建议

| 项目 | 证据 | 结论 | 风险 | 建议 |
|---|---|---|---|---|
| 项目来源 | Git remote、提交历史、README | 未发现完整上游作品声明 | 中 | 参赛表按“CommDoctor 自有仓库，使用公开算法”表述，并补充作者/贡献者确认 |
| 根许可证 | README；根目录未见 LICENSE/NOTICE/COPYING | 许可证待定 | 高 | 提交前由项目负责人确认再分发授权及必要 NOTICE |
| 图标/素材 | `frontend/public` 资源检查 | 资源来源不完整 | 中 | 补充来源和许可证记录，或替换为已授权资源 |
| Git 版本 | HEAD 与 GitHub refs 查询 | 本地基线与实时远端不同 | 中 | 提交前决定锁定基线或同步后重新审计；不要混淆两者 |
| AI 使用 | README 与测试工作流记录 | 有 AI 辅助开发证据，无 AI 测试平台证据 | 低 | 文档继续采用“AI 辅助开发 + 自动化/独立验证”准确表述 |

## 发表、获奖和专利

截至本文编写时，尚无已核实的相关论文发表、竞赛获奖或专利申请记录。
