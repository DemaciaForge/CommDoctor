# CommDoctor v5 内部候选包交付审计

- 锁定基线：`159ff7f58e171b15467c063c0b34c3e015f2e92a`（Stage01–Stage13）。
- 当前作品介绍文档：v3 DOCX 与同名 Markdown。DOCX 以 OOXML 检查确认含 5 张内嵌真实运行截图。
- 候选包记录：本包目录相邻的 `CommDoctor-Source-Manifest-v5-candidate.csv` 与 `CommDoctor-Source-SHA256-v5-candidate.txt`。SHA-256、压缩包字节数和 ZIP 条目数必须以外部记录为准，避免在压缩包内记录自身哈希导致循环。
- 此候选包在锁定的 Git 提交上组装。README 保留基线内容，并补充本候选包和授权状态说明；未合入 GitHub 实时 main 的后续 README 署名变更。
- 阶段验收、Oracle、测试、截图以及交付材料清单见随包清单。历史测试结果属于各自验收时点，不应相加或视作本轮重跑。

## 授权状态

**内部审阅候选，未获公开源码再分发授权确认。** README 将项目许可证标为待定，仓库无根 LICENSE/NOTICE/COPYING；项目代码权利人/贡献者授权、Python 依赖的逐项再分发义务和 SVG 素材来源均待确认。不得将此候选包作为已获授权的最终公开源码交付。

## 本轮包内容验证计划

本候选包将在本轮独立目录解压，核对 ZIP CRC、v3 DOCX 的 5 张图片、基线源码内容、Oracle/测试/锁文件，扫描敏感文件路径，并尝试使用本机既有依赖启动前后端、访问首页与 Stage13，再运行至少一个 API 实验。报告中的执行结果以实际运行记录为准。
