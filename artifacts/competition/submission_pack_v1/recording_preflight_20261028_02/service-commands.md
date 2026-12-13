# 启动/关闭命令记录（本轮）

记录目录：`artifacts/competition/submission_pack_v1/preflight_20261028_01/`

启动前检查：
```powershell
Get-NetTCPConnection -State Listen -LocalPort 5173,8000
```

后端（PID 31468，2026-10-28 18:04:38）：
```powershell
Set-Location D:\CommDoctor\projects\CommDoctor-main\backend
C:\Users\j1379\AppData\Local\Programs\Python\Python312\python.exe main.py
```
监听：`http://127.0.0.1:8000`，`GET /health` 返回 `{"status":"healthy"}`。

前端（PID 31588，2026-10-28 18:04:38）：
```powershell
Set-Location D:\CommDoctor\projects\CommDoctor-main\frontend
D:\AI_Dev\nodejs\node.exe .\node_modules\vite\bin\vite.js --host localhost --port 5173 --strictPort
```
监听：`http://localhost:5173/`，首页 HTTP 200；Vite 日志确认 5173。

关闭步骤（完成录制前检查后执行）：仅停止 PID 31468 和 31588；不终止其他进程。关闭后再次执行端口检查和 PID 检查。

## 实际关闭结果

```powershell
Stop-Process -Id 31468,31588
Get-Process -Id 31468,31588 -ErrorAction SilentlyContinue
Get-NetTCPConnection -State Listen -LocalPort 5173,8000 -ErrorAction SilentlyContinue
```
执行时间：2026-10-28 18:30:48 +08:00。停止后 PID 不存在，5173 和 8000 无监听。完整命令行事前校验见任务记录；只停止以上两个本轮 PID。
