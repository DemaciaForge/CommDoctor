# CommDoctor

数字通信故障诊断教学平台

## 项目简介

CommDoctor 将数字通信实验中的信号建模、故障注入、观测测量、诊断、补偿和结果复盘组织为可交互的教学流程。项目覆盖 Stage01–Stage13，前端为 React、TypeScript、Vite，后端为 Python、FastAPI，数值算法使用 NumPy/SciPy。

## Stage01–Stage13 功能概览

| 阶段 | 功能范围 |
|---|---|
| 01 | BPSK/AWGN 基线实验、理论与实测 BER 可视化（首页入口 `#/`） |
| 02 | DC 偏移配对实验、测量、诊断与判决门限修复 |
| 03 | 隐藏参数的 DC 偏移诊断挑战及分步复盘 |
| 04 | 频率偏移测量、诊断与补偿 |
| 05 | 多故障注入和诊断实验 |
| 06 | 相位偏移测量与补偿 |
| 07 | DC、频偏和相偏联合故障诊断与补偿 |
| 08 | RRC 过采样信号上的整数采样相位定时同步 |
| 09 | 多径信道估计及 ZF/MMSE 均衡对照 |
| 10 | K=3、(7,5) 卷积编码和 Viterbi 纠错译码 |
| 11 | 块交织、突发错误注入、反交织和译码 |
| 12 | 硬判决与软判决 Viterbi 实验对照 |
| 13 | pilot 训练 LMS 均衡及独立 payload 评估 |

该表为候选源码功能导航，不代表本轮重新执行了各阶段验收。有限样本实验结果会随输入和 seed 改变；训练误差下降不保证 payload BER 下降。已记录的浏览器限制与历史验收结果见 `docs/ACCEPTANCE-SUMMARY.md`。

## 环境和运行

历史录制预检环境为 Python 3.12.10、Node.js 26.8.1、npm 11.19.0；这是曾使用的环境记录，不是经干净环境复验的最低版本声明。后端依赖精确版本列在 `backend/requirements.txt`；前端依赖和锁定版本列在 `frontend/package.json` 与 `frontend/package-lock.json`。安装依赖前请先自行确认本机环境。

Windows PowerShell，后端终端：

```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python main.py
```

后端默认监听 `http://127.0.0.1:8000`，API 文档为 `http://127.0.0.1:8000/docs`。

另开前端终端：

```powershell
cd frontend
npm ci
npm run dev
```

Vite 默认地址为 `http://localhost:5173`；前端默认 API 地址为 `http://127.0.0.1:8000`。若运行时配置不同，请以本机终端输出和 `frontend/.env.example`（若存在）为准。

## 测试

```powershell
cd backend
python -m pytest -q
```

打包阶段未安装依赖、未启动应用、未执行测试，因此这里仅提供项目测试入口，不声明本候选包的测试通过状态。

## 版本和授权边界

本候选包以锁定基线 `159ff7f58e171b15467c063c0b34c3e015f2e92a` 的项目源码为基础，另含 5 个 Stage10/11 Oracle 测试补充文件（不属于该基线提交），README 与交付文档为候选包说明。具体范围见 `CANDIDATE-VERSION.md`。

本 ZIP 仅供内部复核。项目源码再分发授权、第三方依赖许可义务及 SVG 素材来源尚未全部核实；本包不授予许可，也不得据此宣称已获公开再分发授权。