# CommDoctor Round15 前后端真实运行与浏览器动态验收

日期：2026-10-21（Asia/Shanghai）

## 1. 仓库与初始/最终状态

- 目标仓库：D:\CommDoctor\projects\CommDoctor-main
- 远程：https://github.com/DemaciaForge/CommDoctor.git
- 分支：main
- 预期、初始、最终 HEAD：7f33e3250257cace14bd87f84c2819bf3c742195
- 初始 git status --short：空，工作区干净。
- 最终 git status --short：`?? artifacts/`，仅包含本轮要求生成的报告；源码、测试和构建输入无 diff。
- 本轮没有修改源码、测试或 Git 历史；只新增本报告文件。前端依赖按已有 package-lock.json 执行 npm ci --ignore-scripts，生成物均被 .gitignore 忽略。

已核对入口和 API 定义：frontend/src/Router.tsx、frontend/src/App.tsx、frontend/src/FaultDiagnosisApp.tsx、backend/main.py。后端真实启动命令为 python -m uvicorn main:app --host 127.0.0.1 --port 8000；前端为 npm run dev -- --host 127.0.0.1 --port 5173（实际以同一 Vite 入口脚本启动）。

## 2. 后端真实启动与 API

后端真实监听 127.0.0.1:8000，Uvicorn 日志显示 application startup complete。

| 请求 | 参数 | HTTP | 关键响应 |
|---|---|---:|---|
| GET /health | 无 | 200 | {"status":"healthy"} |
| POST /api/simulate | eb_n0_db=10, n_bits=1000, seed=42, sample_size=1000 | 200 | n_errors=0，ber_theoretical=3.872108215522035e-06，ber_measured=0.0，rx_samples_len=1000，tx_symbols_samples_len=1000 |
| POST /api/fault-diagnosis | eb_n0_db=10, n_bits=1000, dc_offset=0.8, seed=42, sample_size=1000 | 200 | normal.n_errors=0，with_fault.n_errors=72，repaired.n_errors=0，has_dc_offset=true，rx_mean=0.8130239006540457，suggested_threshold=0.8130239006540457 |
| POST /api/apply-threshold | 上述 experiment_id，threshold=0.8130239006540457 | 200 | ber=0.0，n_errors=0，threshold=0.8130239006540457 |

浏览器对应网络日志确认三个 API 均实际经历 OPTIONS 200 + POST 200。

## 3. Stage01 浏览器动态验收

访问 http://localhost:5173/：

- 默认界面显示 Stage01 BPSK 仿真，PASS。
- 设置 n_bits=1,000、Eb/N0=10 dB、seed=42 后点击“开始仿真”，PASS。
- 页面显示“仿真结果”、理论 BER 3.8721e-6、实测 BER 0（无误码）、错误比特数 0、随机种子 42，并显示“接收信号可视化”图表，PASS。
- 后端日志确认实际请求 /api/simulate，PASS。
- 浏览器控制台本次通过场景无 error/warn，PASS。

## 4. Stage02 浏览器动态验收

从 Stage01 点击“Stage02 故障诊断”进入 #/stage02：

- Stage02 界面和故障开关显示，PASS。
- 设置 n_bits=1,000、Eb/N0=10 dB、DC offset=0.8、seed=42，启用故障并运行实验，PASS。
- 页面显示均值 0.8130、噪声标准差 0.2236、3σ 阈值 0.0972、置信度“高”，并显示“检测到DC偏移故障”，PASS。
- 页面显示正常错误数 0、故障错误数 72、自动修复错误数 0，PASS。
- 点击“应用自定义门限”，页面显示“自定义门限修复”、BER 0.000e+0、错误数 0、改善 100.0%，PASS。
- 后端日志确认实际请求 /api/fault-diagnosis 和 /api/apply-threshold，PASS。
- 浏览器控制台本次通过场景无 error/warn，PASS。

## 5. 路由、刷新与历史导航

| 场景 | 结果 |
|---|---|
| / 默认进入 Stage01 | PASS |
| /#/ 进入 Stage01 | PASS |
| /#/stage02 直接进入 Stage02 | PASS |
| Stage01 导航到 Stage02 | PASS |
| Stage02 返回 Stage01 | PASS |
| 在 /#/stage02 刷新仍停留 Stage02 | PASS |
| 浏览器后退：Stage02 -> Stage01 | PASS |
| 浏览器前进：Stage01 -> Stage02 | PASS |
| 空白页面、React 阻断异常、重复业务请求 | 未观察到；PASS |

首次误用 http://127.0.0.1:5173/ 时，浏览器发出的 OPTIONS /api/simulate 得到 400，页面显示 Failed to fetch。原因是该 origin 不在后端 CORS 白名单（白名单包含 http://localhost:5173），而用户指定的验收地址是 http://localhost:5173/。改用指定 localhost 地址后重跑，预检和 POST 均为 200；该现象记录为地址配置差异，未修改代码。

## 6. 回归检查

- 完整后端回归命令：python -m pytest -q
  - 411 passed, 0 failed, 0 skipped, 5 warnings。
  - 5 个警告均为既有数值溢出/HTTPX 弃用警告，未阻断功能。
- 直接执行 pytest -q 在当前 Windows 控制台入口下收集阶段出现 ModuleNotFoundError: main/bpsk_simulator；使用同一解释器的模块入口 python -m pytest -q 完整通过，属于命令入口路径差异，未改变代码。
- TypeScript：npx tsc -b，退出码 0，PASS。
- Lint：npm run lint（oxlint），退出码 0，PASS。
- 生产构建：npm run build，Vite 8.3.4 成功生成 dist，退出码 0，PASS。

## 7. 本轮修改、提交与推送

- 源码修改：无。
- 测试修改：无。
- 报告：artifacts/stage02-p2-round15-browser-acceptance.md。
- 未创建提交，未推送。
- 当前 HEAD 的作者和提交者均为 DemaciaForge <DemaciaForge@users.noreply.github.com>；本轮未产生新提交。
- 最终 Git 工作区仅有本轮报告目录 `artifacts/` 未跟踪；未发现其他未跟踪的非忽略文件，源码 diff 为空。

## 8. 尚未验证或环境限制

- 本轮验证的是本地开发服务器和真实浏览器页面；未执行 Explorer 双击 start.bat 启动流程。
- 前端第一次使用 127.0.0.1:5173 的 CORS 失败已通过按用户指定的 localhost:5173 重跑得到明确结果；没有把该次失败冒充通过。
- 除上述命令入口差异与地址差异外，没有关键动态场景被阻塞。

## 最终结论

PASS：后端真实启动、四个 API 业务请求、Stage01/Stage02 浏览器交互、路由刷新与前进后退、完整后端 pytest、TypeScript、lint 和生产构建均已完成并通过；本轮未发现需要修改的代码缺陷。

