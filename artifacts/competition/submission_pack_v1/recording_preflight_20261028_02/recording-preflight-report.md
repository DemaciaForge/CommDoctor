# CommDoctor 参赛视频录制前检查报告

日期：2026-10-28  
代码基线：`159ff7f58e171b15467c063c0b34c3e015f2e92a`  
项目：`D:\CommDoctor\projects\CommDoctor-main`  
检查材料目录：`artifacts/competition/submission_pack_v1/recording_preflight_20261028_02/`

## 结论

本轮在锁定基线、未修改 Stage01–Stage13 业务源码/测试/配置、未安装依赖的前提下，使用本轮启动的 FastAPI 和 Vite 进程完成真实浏览器验证。首页、Stage04、Stage07、Stage09、Stage10、Stage11、Stage12、Stage13 的页面和请求可用；首页上的 Stage01 实际可用。直接访问 `/#/stage01` 只显示导航和阶段标题，这是录制前必须规避的真实路由缺陷。

Stage13 默认参数请求成功，但本轮 LMS BER 为 63/512，高于 Raw 60/512；应展示训练 MSE 下降和 BER 未改善这两个同时成立的结果。

## 环境、启动与网络

Python 3.12.10、Node v26.8.1、npm 11.19.0。Vite 8.3.4 声明 Node `^20.19.0 || >=22.12.0`，当前 Node 满足。后端 requirements 和已安装版本逐项核对一致；前端 `npm ls --depth=0` 成功。后端命令为 `python main.py`（监听 127.0.0.1:8000），前端命令为 Vite `--host localhost --port 5173 --strictPort`。前端 API 默认值为 `http://127.0.0.1:8000`；后端 CORS 明确允许 localhost/127.0.0.1 的 5173/5174。GET `/health` 返回 healthy，首页 HTTP 200。启动记录、PID、日志和端口证据见 `service-commands.md` 及上一轮目录 `preflight_20261028_01`。

## 实际页面结果

详见 `browser-acceptance.md`。Stage04、07、09、10、11、12、13 均是实际触发按钮后的页面结果。Stage12 的 0–10 dB 扫描展示 6 个点、每点 512 位、同一 payload/点内同一样本；软判决在 0/2/4 dB 分别为 33/512、5/512、0/512，而硬判决为 103/512、25/512、10/512。

## 赛事规范

本轮只找到外部传智杯赛道候选页面和没有结果的学校域名定向搜索，未取得北华航天工业学院正式通知。因此截止时间、视频格式、文件/链接、Prompt 快照、仓库权限和源码 ZIP 等均待确认，不能把候选要求当成校规。详见 `competition-rules.md`。

## 阻断项与状态

阻断项是直接 `/#/stage01` 路由缺陷、校内规则缺失、完整 Prompt/许可材料缺口、未录制视频，以及本轮未执行的干净环境安装和完整 pytest。环境配置问题与产品问题已分开：服务运行/依赖/CORS 是可用的；stage01 路由是产品导航/路由问题；随机 BER 和 Stage13 未改善是有限样本真实结果，不是环境错误。

## 服务关闭与 Git

结束本轮检查后，只停止 PID 31468 和 31588，并再次确认 8000/5173 无本轮监听。对照 `preflight_20261028_01/git-status-before.txt`，本轮新增目录是 `recording_preflight_20261028_02`；既有未跟踪文件不应被改动、清理、暂存或提交。最终报告必须记录 HEAD 仍为锁定 SHA、分支仍为 main、Git 状态与任务前快照一致（新增本轮材料目录除外）。

## 收尾复核（2026-10-28 18:30 +08:00）

已按进程创建时间与完整命令行核对并停止 PID 31468（Python main.py）和 PID 31588（Vite --port 5173 --strictPort）。停止后两个 PID 均不存在，TCP 端口 5173 和 8000 均无监听。没有终止其他进程。

HEAD：$head；分支：$branch。git status --short --branch 与任务前快照 ../preflight_20261028_01/git-status-before.txt 逐项一致；由于 rtifacts/competition/ 在任务前已整体为未跟踪目录，新增检查材料仍合并显示在该既有 ?? artifacts/competition/ 行，不改变 Git porcelain 状态。任务前后没有 stage/commit/push/切换分支。任务后状态原文见 git-status-after.txt。
