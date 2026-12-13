# CommDoctor 复现指南候选版

依据锁定基线 `159ff7f58e171b15467c063c0b34c3e015f2e92a` 的 README 和配置整理。README 未声明 Python/Node.js 最低版本，本指南不猜版本下限。

## 环境与启动

后端（PowerShell）：
```powershell
cd backend
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python main.py
```
前端另开终端：
```powershell
cd frontend
npm install
npm run dev
```
上述命令来自 README。本轮未安装依赖或在干净环境重跑。

## 地址与路由

前端 `http://localhost:5173`；后端 `http://127.0.0.1:8000`；API 文档 `http://127.0.0.1:8000/docs`。前端配置变量为 `VITE_API_BASE_URL`。Hash 导航覆盖 Stage01–Stage13（`#/stage01` 至 `#/stage13`）。

## 实验复现

Stage09：输入 Eb/N0、payload 长度和 seed，创建实验，运行 pilot 测量，分别运行 ZF/MMSE，比较 `errors/compared` 和 BER。Stage12 使用同一接收样本比较硬/软 Viterbi。Stage13 分别查看 pilot 训练 MSE 与独立 payload BER。固定 seed 用于复现同一随机条件，不保证跨条件性能。

## 测试与排错

```powershell
cd backend
pytest -v
```
前端 lint/build 名称以 `frontend/package.json` scripts 为准。API 请求失败时检查后端地址和 `VITE_API_BASE_URL`；依赖失败时检查 Python/Node 与平台兼容性；BER 不同先核对 seed、参数和分母。历史验收数字不是本轮运行结果。源码许可证待定，公开再分发前须完成授权审查。
