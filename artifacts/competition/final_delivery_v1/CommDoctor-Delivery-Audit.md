# CommDoctor 参赛交付审计报告

审计时间：2026-10-28（Asia/Shanghai）
项目基线：Stage01–Stage13；本地 HEAD `159ff7f58e171b15467c063c0b34c3e015f2e92a`。

## 交付物

- 作品介绍文档：`artifacts/competition/final_delivery_v1/CommDoctor作品介绍文档_v3.docx` 与同名 `.md`。v3 DOCX 内嵌 5 张真实运行截图；v2 保留不覆盖。
- 候选源码包：`artifacts/competition/release/CommDoctor-Stage13-Source-v4.zip`，大小 1,264,777 字节，SHA-256 `f4097f424c2f2ad315fd9d4918d95806599efe4e9e5193561159c45963f32ec4`。v2 ZIP 保留。
- 清单：`CommDoctor-Source-Manifest-v4.csv`、`CommDoctor-Source-SHA256-v4.txt`。

## 截图证据

截图来自实际页面，保存于 `artifacts/competition/screenshots_v2/`：Stage09、Stage10、Stage11 run2、Stage12、Stage13，各一张；Stage11 旧空态图保留但未写入文档。采集日期为 2026-10-28。截图可见真实参数和页面输出，没有使用生成式示意图。

## 独立解压与运行验收

在 `D:/CommDoctor/tmp/CommDoctor-Source-v2-validation/CommDoctor-Stage13-Source` 独立目录解压验证。前端 Vite 在 127.0.0.1:5175 启动，后端 Uvicorn 在 127.0.0.1:8001 启动；8000/5174 上既有服务未终止。

- `/health`：HTTP 200，`{status: healthy}`。
- 前端首页与 `#/stage13` 资源：HTTP 200；前端页面源码可加载。桌面 CUA 浏览器调用本轮超时，因此未将其记为完整浏览器 E2E 通过。
- Stage13 API：HTTP 200；seed 2026、8 dB、训练 60、payload 512、μ=.01 时 Raw 60/512、LMS 63/512、末段 MSE 0.3296，同一信道和噪声为 true。
- Stage09 创建与 ZF/MMSE equalize：HTTP 200。Stage12 compare：HTTP 200。
- 后端定向/全量测试：729 passed、5 warnings，运行约 5.22 秒。
- 前端 `npm run lint`：通过；`npm run build`：通过，Vite 48 modules transformed。

## 包完整性与安全检查

- v3 ZIP 可完整解压，139 个文件（含 v3 文档和审计材料）；压缩完整性测试通过。
- 候选包包含 README、requirements.txt、package.json、package-lock.json、Stage01–Stage13 验收材料、Stage10/11 数学 Oracle 和测试。
- 未发现 `.env`、`node_modules`、`venv`、`__pycache__`、`.pytest_cache` 等可疑路径；未输出或打包密钥。
- v3 DOCX OOXML 检查通过：5 个 `word/media/image*.png`、5 个 drawing、3 个表格；ZIP 内部完整性通过。
- DOCX 视觉渲染未验证：工作区渲染脚本因缺少 `pdf2image` 停止，且没有发现可用 `soffice`。不能据此声称页面级排版完全通过。

## 测试数字口径

历史测试数是各验收时点快照，不能相加：518、537、549、590/596、676、716、729 passed 等数字分别对应不同版本或阶段。本轮独立解压复跑的当前结果是 729 passed、5 warnings。BER 分母按实验实现记录：Stage09/13 payload symbols，Stage10/12 信息位或编码位按对应实现。Stage13 的 LMS 单次结果不构成普遍改善保证。

## 风险等级与提交建议

- P0：未发现本轮运行阻断或敏感信息泄露。
- P1：根许可证/再分发授权尚未确认；候选源码包应视为内部候选包，不宜在授权明确前公开分发。
- P2：DOCX 页面级视觉渲染未完成；GitHub 实时 main SHA 与本地基线不同；SVG 来源和 Python 依赖逐项许可证待核实。
- P3：视频脚本、演示视频、公开下载链接和报名表字段尚未在本轮生成或核验。

本轮没有修改生产源码、测试或配置，没有提交、推送、暂存、重置或清理既有文件。


