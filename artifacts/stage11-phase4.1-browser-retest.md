# CommDoctor Stage11 Phase 4.1 浏览器补测报告

日期：2026-10-27（Asia/Shanghai）
项目：`D:\CommDoctor\projects\CommDoctor-main`

## 验收范围与结论

本轮只补测浏览器运行时，没有修改生产代码、测试、配置、依赖或既有报告。结论：**部分通过，仍有未验证项**。Stage11 默认/改参主流程、实际 API 调用、非法参数提示和后端 422 拒绝均有本轮证据；没有足够证据判定导航历史、键盘焦点、三种独立视口及后端断开恢复。当前证据未发现 P0/P1 缺陷。

## Git 与保护状态

- 初始分支：`main`
- 初始 HEAD：`db3da5f69b99d8368aa89f17936962b309c963ca`
- 初始 `origin/main` 与 GitHub 实时 `main`：均为 `db3da5f69b99d8368aa89f17936962b309c963ca`（上一轮已采集）
- 初始 `git status --short` 中的既有未跟踪项：`.agents/`、`.codex/`、`AGENTS.md`、`artifacts/stage01-07-uiux-audit-2026-10-23.md`、`artifacts/stage02-p2-round15-browser-acceptance.md`、`artifacts/stage08-timing-synchronization-proposal.md`、`artifacts/stage09-multipath-equalization-proposal.md`、`artifacts/stage10-channel-coding-proposal.md`、`artifacts/stage10-phase1-mathematical-oracle.md`、`artifacts/stage10-phase4-end-to-end-acceptance.md`、`artifacts/stage11-phase1-interleaving-oracle.md`、`backend/test_stage10_mathematical_oracle.py`、`backend/test_stage11_interleaving_oracle.py`、`backend/tests/oracles/`、`design-system/`
- Phase 4 草稿未发现已保存文件；目标报告写入前确认不存在。
- 最终分支/HEAD 保持不变。最终 `git status --short` 仅上述既有项及本报告 `?? artifacts/stage11-phase4.1-browser-retest.md`；没有暂存或提交。

## 服务与浏览器

- 按项目既有方式前台启动：后端 `python main.py`（`127.0.0.1:8000`）；前端 `npm run dev -- --host 127.0.0.1 --port 5173`。
- 后端 `/health` 返回 `200` / `{"status":"healthy"}`；前端首页返回 HTTP 200。浏览器 DOM 包含 Vite dev client 和本项目 Stage11 页面；`frontend/src/api.ts` 配置的 API base 为 `http://127.0.0.1:8000`。
- 实际浏览器：REA Playwright scenario，Chromium 156.0.4314.42，Edge 可执行文件 `C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe`；工具启动并在场景结束时清理其自有浏览器进程。浏览器场景默认视口 1280×720。
- 两个本轮服务已通过各自前台会话 Ctrl+C 停止。最终检查端口 8000、5173 不再监听；没有停止其他进程。

## 浏览器实验及数据对照

### 默认合法参数

真实浏览器打开 `http://127.0.0.1:5173/#/stage11` 并点击“运行实验”。网络捕获看到对 `http://127.0.0.1:8000/api/stage11/experiments` 的 POST，HTTP 200；请求体为 `n_information_bits=64, rows=4, columns=4, burst_start=0, burst_length=8, seed=2026`。响应体中核对到：

- 原始信息位：64；编码位：132；有效交织位：132；传输位：144；填充：12。
- 突发翻转位置/传输错误索引：0–7，共 8 个。
- 反交织后的编码错误索引：`[0,1,4,5,8,9,12,13]`，计 8 个。
- Viterbi 信息错误索引：`[0,4]`，错误数 2。
- BER 分母 64，BER `0.03125`（2/64）。

实际页面的复盘文本显示“注入 8 个传输错误”“反交织后 8 个有效编码位错误”“Viterbi 后 2/64”，与响应关键结果一致。DOM 也呈现编码后、交织后、突发信道输出、反交织和译码信息位序列及映射表；突发传输索引 1 映射到编码索引 4，可定位核对。页面显示逐位映射及错误高亮。本轮没有另外逐项抄录所有位序列。

### 修改合法参数

独立场景将信息位数改为 32 后点击运行。捕获到 POST 到同一 API，HTTP 200；页面更新为 32 个译码信息位，复盘明确显示 2/32 的信息错误，说明旧的 64 位结果未保留为当前展示。修改场景未成功解码其捕获的响应体字段，因此不能将每个 32 位响应数值声称为逐字段核对；页面中交织映射、传输序列和译码结果均有更新。此项 API/UI 完整字段对照部分验证。

## 错误与恢复

- 前端输入突发起点 `9999` 后提交：页面显示可访问性树中的 `alert`：“突发区间必须完整位于传输帧内（长度 144，索引从 0 开始）。”没有对 experiments API 发请求。
- 直接对后端提交 `burst_start=9999` 的非法 JSON：HTTP 422 Unprocessable Entity；本轮 PowerShell 无法读取该异常响应体（客户端异常对象 API 不匹配），故错误体内容未核验。
- 合法改参重跑成功（HTTP 200），证明前端参数错误后的正常运行可恢复。
- 未执行重复点击、加载中按钮禁用状态检查。
- 未模拟后端中断/恢复。虽然确认了本轮后端 PID 33484，但未进行停服故障注入及重启后的浏览器恢复验证。

## 导航、键盘和响应式

| 检查 | 结果 |
|---|---|
| Stage10 进入 Stage11、Stage11 返回 Stage10 | 未验证；本轮未完成真实点击路线 |
| 浏览器后退/前进、刷新及地址栏/路由一致性 | 未验证；未操纵浏览器历史控件 |
| 仅键盘 Tab / Shift+Tab 顺序、焦点可见性、错误播报 | 未验证；本轮未观察实际焦点轮廓及完整焦点序列。错误提示通过 accessibility snapshot 的 `alert` 语义已观察 |
| 375px | 未验证；未设置独立视口 |
| 768px | 未验证；未设置独立视口 |
| 1440px | 未验证；未设置独立视口 |

上述限制均属于验收证据缺口，不据此判定产品缺陷或通过。默认浏览器场景中虽捕获到 DOM，但没有截图和各视口横向溢出测量。

## 缺陷级别与收尾建议

- **P0/P1：**本轮未发现；核心默认运行及页面结果渲染成功，HTTP 请求指向本地后端。
- **P2：**未确认可复现缺陷；键盘/视口未验证不能直接归类为产品问题。
- **P3：**未发现需记录的独立增强项。

建议 Stage11 可以继续按“核心运行链路已通过、浏览器覆盖仍有局限”的状态收尾候选，但不要把本轮标记为全项浏览器验收通过。若收尾标准要求上述覆盖完整，应补跑导航历史、焦点可见性、375/768/1440 独立视口、后端断开恢复及 32 位响应体逐字段核对。不要自行进入 Stage12。

## 历史证据（非本轮重测）

上一轮报告记载 Stage11 数学 Oracle 24 passed、Stage11/Stage10 定向 97 passed、完整后端 676 passed，以及前端 lint、TypeScript、生产构建通过。本轮未重跑这些测试，不将其描述为本轮实测。既有 Phase 3 报告：`artifacts/stage11-phase3-api-frontend-acceptance.md`。
