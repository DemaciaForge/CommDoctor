# CommDoctor

数字通信故障诊断教学平台

## 项目简介

CommDoctor 是一个用于数字通信系统故障诊断教学的Web平台。通过可视化和交互式实验，帮助学习者理解通信系统中的故障现象、诊断方法和修复策略。

## 项目进度

### 阶段01：BPSK Web交互原型 ✓

- 真实BPSK调制解调
- AWGN信道模拟
- 理论与实测误码率计算
- 接收信号可视化
- 参数交互界面

### 阶段02：DC偏移故障诊断与修复 ✓

- DC偏移故障注入与控制
- 配对实验机制（同一批数据对比）
- 主动测量功能
- 基于证据的故障诊断
- 真实接收机修复（可调节判决门限）
- 修复前后BER量化对比
- 完整诊断-修复工作流

### 阶段03：交互式诊断挑战 MVP

- 后端随机生成 DC 偏移仿真实验，创建响应隐藏注入参数和诊断答案
- 查看真实 BPSK/AWGN 波形、基准与故障 BER，并主动请求均值/3σ测量证据
- 提交故障判断；错误时允许继续分析，正确后开放门限修复实验
- 基于同一批实验样本计算修复 BER，并展示参数、证据、机理和针对性反馈
### 阶段05：复基带多故障学生实验工作台

- 保留原 Stage05 复基带 BPSK 模型，分析 I 路 DC 偏置、载波频偏与联合故障。
- 学生账户、练习/作业模式、五阶段信号诊断、决策、补偿、校验和报告均由后端持久化。
- 学生可分页查看并导出完整 I/Q 样本，运行测量工具、标记信号区段、选择估计器和补偿顺序。
- 预演和正式执行均使用同一实验帧；不同动作顺序与增益会改变真实 BER、残差和星座 EVM。
- 作业数据按学生身份和持久化服务器密钥确定性分配；作业提交两次封顶，最高分优先。
- 路由：`#/student` 实验大厅、`#/stage05` 实验台、`#/grades` 成绩、`#/account` 密码。
- 后端可通过 `COMMDOC_DATA_DIR` 指定 SQLite 持久化目录；通过 `COMMDOC_CORS_ORIGINS` 配置部署后的逗号分隔精确来源。

## 技术栈

- **前端**：React + TypeScript + Vite
- **后端**：Python + FastAPI
- **数值计算**：NumPy + SciPy
- **测试**：pytest

## 快速开始

### 后端启动

```bash
cd backend
python -m venv venv
venv\Scripts\activate  # Windows
# source venv/bin/activate  # Linux/Mac
pip install -r requirements.txt
python main.py
```

后端将运行在 http://127.0.0.1:8000

### 前端启动

```bash
cd frontend
npm install
npm run dev
```

前端将运行在 http://localhost:5173

## API文档

访问 http://127.0.0.1:8000/docs 查看交互式API文档（Swagger UI）

### 主要端点

- `GET /` - API根路径
- `GET /health` - 健康检查
- `POST /api/simulate` - 运行BPSK仿真（阶段01）
- `POST /api/fault-diagnosis` - 运行故障诊断实验（阶段02）
- `POST /api/apply-threshold` - 应用自定义判决门限（阶段02）
- `POST /api/challenges` - 创建 Stage03 DC 偏移挑战
- `GET /api/challenges/{challenge_id}/measurement` - 收集挑战测量证据
- `POST /api/challenges/diagnosis` - 提交挑战诊断
- `POST /api/challenges/repair` - 执行挑战门限修复
- `GET /api/challenges/{challenge_id}/feedback` - 查看完成后的教学复盘
- `POST /api/student/register`、`POST /api/student/login`、`POST /api/student/logout` - 学生档案与会话
- `POST /api/student/change-password`、`GET /api/student/grades` - 密码和成绩记录
- `POST /api/stage05/labs/start`、`GET /api/stage05/labs/current` - 建立/恢复练习或作业实验
- `POST /api/stage05/labs/{lab_id}/measure|observe|plan|preview|execute|validate|analysis|submit` - 实验各阶段服务端操作
- `GET /api/student/grades/{submission_id}` - 已提交实验的完整评分依据与时间序列操作日志

前端可通过导航进入 `#/stage03`。Stage03 首版只生成 DC 偏移故障。

## 测试

```bash
cd backend
pytest -v
```

**本次全量验收**（2026-11-21）：后端 **740 项通过，5 项既有数值/HTTPX 警告**；Stage05 学生工作台集成覆盖注册、数据稳定与跨学生隔离、阶段门控、操作顺序效应、部分评分、密码轮换、诊断回退、完整快照与两次作业提交上限。前端 `npm run lint` 与 `npm run build` 均通过。

仓库测试总数随后续开发变化；请以当前 `cd backend && python -m pytest -q` 实际输出为准。
## 核心功能

### DC偏移故障模型

```
r = s + n + d
```

其中:
- `s`: 发送BPSK符号 (-1 或 +1)
- `n`: AWGN噪声
- `d`: DC偏移
- `r`: 接收信号

### 接收机修复

通过调整判决门限`T`进行修复:
- 判决规则: `r > T → 1, r ≤ T → 0`
- 理想情况: `T = d` 时恢复最优判决

### 配对实验保证

所有对比（正常、故障、修复）使用:
- 同一批发送比特
- 同一批发送符号
- 同一批噪声样本
- 仅改变DC偏移或门限

## 数值精度

### Round13 修复：标准误差正确舍入

CommDoctor 在故障诊断流程中需要计算标准误差（SE），其数学表达式为：

```
SE = sqrt((1 + σ²) / N)
```

其中 `σ` 为噪声标准差（binary64 浮点数），`N` 为样本数（精确整数）。

为确保数值正确性，实现采用以下算法：

- **精确有理数计算**：将 `σ²` 表示为精确有理数 `p²/q²`，使 SE² = `(p² + q²) / (q² * N)`
- **Binary64 正确舍入**：通过二分搜索 binary64 位编码，结合精确整数比较（避免浮点舍入误差），实现 IEEE 754 ties-to-even 舍入
- **独立 oracle 验证**：使用完全不同的算法结构（整数位长度 + `math.isqrt`）作为独立 oracle，交叉验证生产函数的正确性
- **数学证书**：对于 `noise_std=0, N=5` 的特殊情况，SE = `sqrt(1/5)` 的正确舍入结果通过精确整数不等式证明

验证覆盖：
- 41 项 Round8-13 边界测试（非正规数、正规数边界、负指数、中点舍入）
- 独立 oracle 与生产函数的完全一致性检查
- 参考实验脚本的数值保护测试

**注意**：理论 BER 计算（`0.5 * erfc(...)`）使用 SciPy 库函数，不在此精确舍入范围内。

### 历史缺陷修复保留

- **AUD4**: 非有限值输入验证
- **P2-F01~F04**: 空数组、溢出、复数、整数回绕修复
- **P2-B01~B09**: 空数组、类型检查、参数边界修复
- **Round6-8**: 类型系统、数值边界、API参数验证

## 开发说明

本项目由AI辅助开发（Claude Code）（codex）。

## 许可证

**待定** - 当前仓库未授予明确的开源使用、修改或再分发许可。

本仓库内容仅供参考，任何使用、修改或再分发请先咨询项目维护者。
### 浏览器端到端测试

首次运行安装 Playwright Chromium：

```powershell
cd frontend
npx playwright install chromium
npm run test:e2e
```

若 Windows 已安装 Microsoft Edge，可直接使用该浏览器通道运行：

```powershell
cd frontend
$env:PLAYWRIGHT_CHANNEL = 'msedge'
npm run test:e2e
```

端到端配置会启动隔离的 FastAPI/SQLite 测试后端和 Vite 页面，并从注册一路走到作业提交和成绩报告。
