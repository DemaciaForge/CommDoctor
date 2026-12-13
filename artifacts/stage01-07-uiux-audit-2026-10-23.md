# CommDoctor Stage01–Stage07 UI/UX 专项审计

审计日期：2026-10-23（Asia/Shanghai）  
审计范围：`D:\CommDoctor\projects\CommDoctor-main`，只读审计、浏览器验证和规划；未实施 UI 改造。

## 1. 当前 Git 与工作区状态

- 分支：`main`
- HEAD：`c55e193026d399c61fad74408118be57cf8e5450`
- `origin/main`：同为 `c55e193026d399c61fad74408118be57cf8e5450`，领先/落后 `0/0`
- 审计开始与结束的 `git status --short` 均为：
  - `?? .agents/`
  - `?? .codex/`
  - `?? AGENTS.md`
  - `?? artifacts/stage02-p2-round15-browser-acceptance.md`
- 未修改、未删除、未暂存既有文件；未执行 `git add`、`commit`、`push`、`reset` 或历史改写。
- 本轮启动服务：后端 `python main.py`（`127.0.0.1:8000`，PID `15308`）；前端 `npm run dev -- --host localhost --port 5173`（`localhost:5173`，PID `34936`/子进程 `10832`）。健康检查 `GET /health` 返回 `{"status":"healthy"}`。审计结束已停止这三个本轮 PID；端口无 LISTENING 进程，TIME_WAIT 连接属于正常清理状态。
- 可用启动方式来自 `README.md`：`backend` 下 `python main.py`；`frontend` 下 `npm run dev`。实际审计使用上述隔离端口命令。

## 2. 使用的 Skills、命令和摘要

### i-have-adhd

按仓库规则先启用行动优先、范围清晰的工作方式：先记录 Git/服务状态，再执行只读检查，最后单独生成报告并停止服务。

### UI UX Pro Max

实际读取：`.agents/skills/ui-ux-pro-max/SKILL.md`。Python `3.12.10` 可用；搜索脚本为 `.agents/skills/ui-ux-pro-max/scripts/search.py`。

实际命令：

```text
python .agents/skills/ui-ux-pro-max/scripts/search.py "communications engineering teaching lab data visualization React web" --design-system -p "CommDoctor"
python .agents/skills/ui-ux-pro-max/scripts/search.py "scientific data chart direct labels units uncertainty" --domain chart -n 8
python .agents/skills/ui-ux-pro-max/scripts/search.py "keyboard focus error feedback responsive layout" --domain ux -n 8
python .agents/skills/ui-ux-pro-max/scripts/search.py "React data visualization accessible interaction" --stack react -n 5
```

结论：推荐采用技术型数据工具基线：Fira Sans/Fira Code 或同等清晰无衬线+等宽数字；深色低饱和实验台背景、青色主行动、橙色/紫色只表达不同信号或状态；图表必须有标题、单位、直接标签、线型/文字冗余和可读数据替代；优先键盘焦点、4.5:1 文本对比度、移动端无横向溢出。脚本给出的 wellness/Organic Biophilic、Neumorphism 结果与通信实验室定位不符，未采纳。

### Impeccable

实际读取 `.agents/skills/impeccable/SKILL.md`、`reference/audit.md`、`reference/critique.md`，并执行：

```text
.agents/skills/impeccable/scripts/impeccable.cmd context
.agents/skills/impeccable/scripts/impeccable.cmd detect --json frontend/src
.agents/skills/impeccable/scripts/impeccable.cmd audit frontend/src
.agents/skills/impeccable/scripts/impeccable.cmd critique frontend/src
```

`context` 成功，报告项目没有 `PRODUCT.md`/`DESIGN.md`，但允许对既有代码做 scoped review。当前安装的 launcher `0.1.16` 仅暴露 `detect` 等命令；`audit` 和 `critique` 返回 `Unknown command: "audit"`/`Unknown command: "critique"`，不是本轮漏做，而是 CLI 与 Skill reference 不一致。按 `critique.md` 的 Assessment A/B 结构完成了两个只读独立审查：Assessment A 设计审查（Nielsen 19/40，认知负荷 4/8 失败）；Assessment B detector/源码审查。

Detector：

- `detect --json frontend/src`：唯一 warning 为 `frontend/src/FaultDiagnosis.css:437` 的 `border-left: 4px solid #38bdf8`（side-tab accent border，category `slop`）。按影响归为 P2 视觉一致性。
- 入口定向扫描 `main.tsx`/`Router.tsx`/`App.tsx`：`[]`。
- Detector 为空不代表运行时或语义可访问性已通过，以下清单区分源码证据与浏览器证据。

其他实际命令：`frontend` 下 `npm run lint` 通过；`npm run build` 通过（Vite 30 modules，产物 JS 288.87 kB gzip 82.37 kB）；`git diff --check` 通过。

## 3. 浏览器验证矩阵

浏览器：Codex In-app Browser，桌面视口约 `1280×720`，运行地址 `http://localhost:5173`。所有路由均实际导航、等待渲染、读取 DOM/AX 状态，并检查控制台 warning/error；本轮没有可用 viewport override，因此未完成真实窄视口尺寸比较。

| 路由 | 加载 | 首屏/核心操作 | 实际结果 | 控制台 |
|---|---|---|---|---|
| `#/` Stage01 | 通过 | 参数表单、`开始仿真` | POST 后显示理论/实测 BER、误码数和接收信号 SVG；1 个 BER 误码结果实际渲染 | 无 error/warn |
| `#/stage02` Stage02 | 通过 | 参数与故障注入表单、`运行诊断实验` 可见 | 本轮只完成路由加载与控件可见性检查，未提交完整诊断流程 | 无 error/warn |
| `#/stage03` Stage03 | 通过 | `开始挑战`→`测量接收均值`→选择“存在 DC 偏移”→`提交判断` | 正常路径完成；显示均值、标准误差、3σ界限；正确后开放门限修复 | 无 error/warn |
| `#/stage04` Stage04 | 通过 | `创建实验挑战` | 创建后显示 I/Q、星座、相位轨迹、BER；`计算频偏估计` 可用 | 无 error/warn |
| `#/stage05` Stage05 | 通过 | `创建实验挑战` | 创建后显示 I/Q、星座、相位轨迹、I/Q 均值、BER；估计按钮可用 | 无 error/warn |
| `#/stage06` Stage06 | 通过 | `正相位挑战` | 创建后显示 I/Q、星座、未补偿误码/BER、`估计相位` | 无 error/warn |
| `#/stage07` Stage07 | 通过 | `创建随机挑战（八种组合）` | 创建后显示模型、I/Q、星座、相位轨迹和 `估计 DC、频偏和相位` | 无 error/warn |

补充：Stage07 桌面截图显示实验模型、核心 CTA 和接收证据在首屏层级清楚；页面滚动后刷新保留了滚动位置约 92 px，这是浏览器的滚动恢复行为，未作为确定性缺陷计入。

## 4. 已确认问题与证据

### P1 高优先级

1. **跨阶段导航和身份不一致**（真实可用性问题）  
   页面：所有 Stage；证据：`frontend/src/Router.tsx:29-100` 以 7 个 inline-style 链接组成单一横排导航，active 只改变颜色/背景，没有 `aria-current`；Stage01/02 是旧式表单卡片，Stage03–07 使用不同的实验室壳层、颜色和英文 kicker。浏览器 AX 证实七个链接都存在，但没有当前阶段语义；窄视口溢出风险来自源码 `display:flex` 且无 wrap/折叠策略。影响：用户无法快速建立 Stage01→07 的学习地图，页面像多个产品拼接。建议统一 `AppShell`、导航 token、当前阶段/下一阶段 CTA，并在窄屏采用可折叠或可滚动策略。算法/业务风险：低，主要是共享 UI 组件。

2. **API 基址不统一，部署身份易落入失败状态**（真实运行风险）  
   页面：Stage01/02/03/04/05 与 Stage06/07。证据：`App.tsx:52`、`DiagnosticChallengeApp.tsx`、`FrequencyOffsetApp.tsx`、`MultiFaultApp.tsx` 等仍写死 `http://127.0.0.1:8000`；Stage06/07 才使用 `VITE_API_BASE_URL` 兜底。浏览器本轮通过本机 `127.0.0.1:8000` 服务完成请求，但前端展示地址为 `localhost:5173`，换端口或部署 origin 会让部分页面直接失败。影响：核心实验 CTA 点击后可能只得到请求失败，且错误信息缺少连接恢复路径。建议统一 API 配置/相对路径，并在入口显示可行动连接状态。算法/业务风险：低到中，需保持现有端点契约。

3. **新手术语门槛与 Stage07 选择负荷过高**（教学可用性问题）  
   页面：Stage03–07，尤其 Stage07。证据：页面同时展示 Eb/N0、BER、DC、ε、φ、cycles/symbol、3σ、复基带公式；`TripleFaultApp.tsx` 一次暴露八种故障组合，后续还有多种补偿模式和 3 个输入。Assessment A 认知负荷 4/8 失败，Nielsen Recognition/Help 低分；浏览器可见 Stage07 首屏同时有公式、8 组合 CTA 文案和三类图表。影响：初学者需要记忆多个单位和故障组合，误诊与放弃概率上升。建议首次出现提供中文全称/一句解释，把公式与误差细节放入“为什么”折叠；Stage07 改成“故障数量→故障类型”两层筛选。算法/业务风险：中，必须保持隐藏答案与诊断契约不变。

4. **失败反馈与恢复没有形成教学闭环**（流程问题）  
   页面：Stage03–07。证据：错误状态多为“操作失败/请求失败”或单一 status；正确诊断后才开放补偿/复盘，重启会清空当前挑战且无确认；Stage01 错误容器 `App.tsx:133-137` 没有 `role=alert`。影响：学生答错时无法知道下一条证据或如何恢复，服务短暂不可用时也没有重试指导。建议保留已收集证据和输入，错误旁提供“重新测量/重试/检查连接”，重启前确认；诊断错误可先给一条受限证据再重试。算法/业务风险：中，不能泄露隐藏答案。

5. **关键可访问性与图表替代不足**（源码已确认，浏览器部分待扩展）  
   证据：`frontend/index.html:2` 为 `lang="en"`，`title` 为 `frontend`；Router 没有 `aria-current`；`App.css:104,146` 使用 `outline:none` 且没有全局 `:focus-visible`；Stage01 `App.tsx:219` SVG 无 `role/aria-label`，Stage02 也有无标签 SVG；Stage02 自定义 switch 的 checkbox 没有关联可见 label；`--text-dim:#6B7280` 在暗色 surface 上约 3.84:1，低于普通文本 4.5:1。影响：读屏/键盘用户难以确认当前位置、图表含义和状态；低对比度数值标签难读。建议补齐语言/title、焦点环、当前导航语义、控件 label、图表摘要/数据表替代，并校验文本对比度。算法/业务风险：低。

### P2 中优先级

1. `FaultDiagnosis.css:437` 的 4px 左侧色条触发 Impeccable side-tab warning；与其余卡片系统不一致，建议用状态 token/边框层级替代。
2. Stage02–07 CSS 大量硬编码颜色，`index.css` token 没有覆盖全站；没有统一主题 token，也没有 `prefers-reduced-motion` 分支。影响跨页维护与状态一致性，暂不阻断功能。
3. SVG 按样本逐点绘制，Stage01 限制 200 点而 Stage04–07 依 API 数组绘制；中等数据可用，但大样本会增加 DOM/paint。建议统一抽样、Canvas/SVG 阈值与数据表 fallback。
4. 图表坐标轴、单位、缩放/抽样说明不完全统一；现有 Stage04–07 标题和图例较清楚，Stage01 最弱。

### P3 低优先级

- Stage01 页脚保留“AI辅助开发 (Claude Code)”内部元信息，削弱面向学习者的产品身份。
- Stage02 的“1. 通信参数设置”式章节与 Stage03–07 的英语 kicker/实验室语言混排，属于一致性打磨，不是功能缺陷。

没有发现 P0：七个路由都能加载，核心实验请求在本轮本机服务上完成；没有发现诊断答案在创建挑战响应或浏览器首屏中泄露的证据。

## 5. 统一设计基线

- **产品模式**：Operate + Read；优先实验任务完成、证据理解和复盘，不使用通用 SaaS 装饰。
- **壳层**：一个共享 `AppShell`：产品身份、当前 Stage、阶段进度、单一主 CTA、状态区、下一阶段入口；导航最多显示当前阶段与相邻阶段，完整列表收进可访问菜单。
- **视觉**：深蓝黑实验台背景；青色表示主操作/正常测量，橙色表示信号系列，紫色仅表示复合实验；颜色必须配合文字、线型或形状。卡片、边框、阴影和间距使用统一 token。
- **排版**：正文至少 16px、1.5 行高；标题分级固定；BER、误码、样本数和参数使用 tabular/等宽数字；术语首次出现带中文解释和单位。
- **图表**：每个图表有标题、横纵轴单位、图例、数据范围/抽样说明、关键值摘要；颜色不是唯一编码；提供可折叠数据表或文本摘要。
- **交互**：每页一个主 CTA；按钮有 busy/disabled/成功/错误状态；错误靠近来源并给下一步；重启有确认；全局 `:focus-visible`、`aria-current`、`role=status/alert` 和 reduced-motion。
- **响应式**：以 375/768/1024/1440 为验收档位；无页面级横向滚动；图表在窄屏降采样或纵向堆叠，主操作保持可见。

## 6. 三阶段最小改进计划

### 阶段 A：核心体验

1. 涉及 Stage01–07：抽取 `AppShell`、导航、阶段进度、状态/错误组件；统一 API base 配置。受益：用户知道在哪一步、请求失败时能恢复。验收：七路由桌面/375px 无横向溢出，active route 有 `aria-current`，请求均从同一配置发出。风险：低到中，保持端点与算法不变。
2. 涉及 Stage03–07：统一“观察→测量→诊断→补偿→复盘”步骤，保留错误证据和重试路径，重启确认。受益：答错仍能学习。验收：错误诊断不泄露答案，能重新测量/提交，刷新或重启行为有明确提示。风险：中，需保护隐藏答案。
3. 涉及 Stage03–07：术语提示与 Stage07 两层选择。受益：降低首次实验认知负荷。验收：首次出现的 Eb/N0、BER、DC、ε、φ、3σ、cycles/symbol 均有解释；八种组合不再同屏暴露。风险：中，需保持场景枚举。
4. 涉及所有 Stage：无障碍基线（lang/title、焦点、控件 label、图表 role/摘要、对比度）。受益：键盘/读屏和低视力用户可完成主流程。验收：键盘完成主路径；错误/成功被 status/alert 宣布；图表有文本替代。风险：低。

### 阶段 B：一致性优化

- 涉及 Stage01–07：统一色彩/间距/按钮/卡片/状态 token，迁移 Stage01/02 旧壳层；统一中文标题与英文 kicker 规则。
- 涉及 Stage01–07：统一 BER、I/Q、星座、相位轨迹组件，加入单位、抽样说明、可访问数据摘要和大数据量降采样策略。
- 涉及 Stage03–07：统一复盘模板，明确“本轮证据→判断→补偿→同一批样本对比→下一阶段”。
- 验收：视觉回归矩阵覆盖七路由、正常/错误/成功/空状态，业务接口和隐藏答案测试保持原有契约；风险主要是 UI 组件迁移风险。

### 阶段 C：精细打磨

- 在 A/B 验收后再处理 side-tab 色条、内部页脚、微动画、阴影/圆角细节、图表 hover/缩放和 P3 文案。
- 所有动画遵守 `prefers-reduced-motion`，不以动画阻断实验操作。
- 验收：对比度、焦点、375/768/1024/1440 截图和性能抽样均通过；不改变算法或实验数据。

## 7. 本轮未验证事项

- 未完成真实 375/768 窄视口截图/触控手势：当前浏览器没有 viewport capability；窄屏问题来自源码和桌面导航结构证据，必须在下一轮用真实窄视口复核。
- 未对 Stage02 完整提交诊断/修复路径做 POST；本轮仅验证页面加载和控件可见性。
- Stage03–07 各执行一条创建/测量或估计路径，没有穷举所有随机故障组合、错误答案和补偿模式。
- 未运行 NVDA/VoiceOver、200% 缩放、物理触控设备测试；无障碍结论以 DOM/源码和 AX 状态为主。
- Impeccable 官方 `audit`/`critique` 命令在当前 launcher 中不可用；已记录精确错误并完成可用的 `context`、`detect` 与独立 Assessment A/B。

## 8. 最终工作区状态

服务已停止；工作区只保留审计前已有的未跟踪项，未生成或覆盖旧报告。本文档为本次新建报告。
