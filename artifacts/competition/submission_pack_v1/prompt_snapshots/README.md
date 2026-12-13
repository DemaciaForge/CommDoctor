# AI Prompt 快照索引

本目录收录的是本机 Codex 会话日志中可恢复的真实用户消息。记录时间采用 JSONL 原始 UTC 时间戳。快照不代表完整的 Claude Code 对话历史，也不能证明某个代码块由某个模型生成。开发记录、验收证据与提交对应关系还需依仓库资料交叉核验。

- [overall_and_stage01](prompt_snapshots/overall_and_stage01.md)：会话 `01a13a43-e520-7d02-a0c2-f7ba40c1a5e9`，消息 `msg_01a14010-d36f-7af1-b1f0-3bdcb4d27067`，记录时间 `2026-10-15T14:56:46.959Z`；用于 overall_and_stage01。
- [stage03_diagnosis](prompt_snapshots/stage03_diagnosis.md)：会话 `01a15c49-66e4-7763-b80e-6641bd0301b5`，消息 `msg_01a15ca5-d03e-7fc3-a294-fe69804bc42d`，记录时间 `2026-10-21T04:08:53.054Z`；用于 stage03_diagnosis。
- [stage07_joint_fault](prompt_snapshots/stage07_joint_fault.md)：会话 `01a15cb4-6ee0-7b50-8756-10a634f507fb`，消息 `msg_01a15cd6-80ca-7b22-8214-73e9dc2da280`，记录时间 `2026-10-21T05:02:03.978Z`；用于 stage07_joint_fault。
- [ui_ux](prompt_snapshots/ui_ux.md)：会话 `01a168bd-3e68-7542-98b2-415684222f68`，消息 `msg_01a16c34-bc2d-71e3-88a9-ff33af65ad0c`，记录时间 `2026-10-24T04:39:17.805Z`；用于 ui_ux。
- [stage08_sync](prompt_snapshots/stage08_sync.md)：会话 `01a16c60-b935-7c40-8605-6e154b79fbfd`，消息 `msg_01a16da2-1016-7ec1-ba73-d72f768cb9c6`，记录时间 `2026-10-24T11:18:19.926Z`；用于 stage08_sync。
- [stage10_oracle](prompt_snapshots/stage10_oracle.md)：会话 `01a171ea-870d-7b43-b0c6-1c331b6fab3f`，消息 `msg_01a171ea-8d1a-76a3-8f97-18263dddf609`，记录时间 `2026-10-25T07:15:59.386Z`；用于 stage10_oracle。
- [stage11_api](prompt_snapshots/stage11_api.md)：会话 `01a17c66-65f1-7c31-a2c7-bbf7cf6964a2`，消息 `msg_01a17c66-6dc5-7c82-93de-1ca44ef04ddd`，记录时间 `2026-10-27T08:07:29.989Z`；用于 stage11_api。
- [stage12_oracle](prompt_snapshots/stage12_oracle.md)：会话 `01a17cdb-a30c-7353-8a12-501f91354a3d`，消息 `msg_01a17ce7-9fb4-7ea0-9a18-2752862e414d`，记录时间 `2026-10-27T10:28:36.916Z`；用于 stage12_oracle。
- [stage13_lms](prompt_snapshots/stage13_lms.md)：会话 `01a17d36-c23b-74a0-a8fd-891fea1b01d3`，消息 `msg_01a17d36-c961-7fa2-8364-4d945088152c`，记录时间 `2026-10-27T11:55:04.930Z`；用于 stage13_lms。
- [competition_materials](prompt_snapshots/competition_materials.md)：会话 `01a17dc5-3755-79b2-8d11-96ffeb5dbab5`，消息 `msg_01a17dc5-452e-7ad2-b97b-7a837e2ff0e9`，记录时间 `2026-10-27T14:31:24.881Z`；用于 competition_materials。

## 覆盖范围与缺口

本次抽取能追溯到阶段规划、部分阶段实施、数学 Oracle、UI/UX、Stage13 验收与参赛材料整理的 Codex 用户提示词。早期 Stage01–Stage02 有会话记录；Stage04–Stage06 的原始提示词不保证完整；Stage09、Stage10实施、Stage11/12完整分阶段往返以及 Claude Code 原始会话记录未在本目录穷尽。未恢复的对话需要从原始工具/账号导出后补充。当前快照属于历史记录的可追溯摘录，不是完整聊天档案。
