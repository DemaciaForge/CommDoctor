# CommDoctor v5 内部候选包说明（最终审阅副本）

- 锁定基线：`159ff7f58e171b15467c063c0b34c3e015f2e92a`（Stage01–Stage13）。
- 作品介绍材料：`CommDoctor作品介绍文档_v3.docx` 与同名 Markdown；DOCX 的 OOXML 检查确认包含 5 张 PNG 截图。
- 本包是基于锁定提交和已核实交付附件生成的**内部候选包**。候选包外部清单和 SHA-256 记录以包外文件为准。
- README 的候选包说明是交付副本附加说明，不改变锁定提交中的生产源码、测试、配置或 Git 历史。

## 授权边界

仓库未提供根 LICENSE、NOTICE 或 COPYING；README 将许可证标为“待定”。项目权利人、所有贡献者及参赛平台所需的源代码提供/公开再分发授权尚未取得书面核实。npm/Python 依赖的许可证元数据已盘点，但逐项许可证文本、版权声明和 NumPy/SciPy 等传递组件义务仍需按实际分发环境复核；`frontend/public/favicon.svg` 与 `icons.svg` 的来源和许可也未能从仓库证据确认。

因此本包只用于内部审阅和一致性/运行验证，不能标记为已获公开再分发授权的最终参赛源码包。不得将本说明解释为许可证或权利声明。

## 本轮独立验证

- ZIP 解压和 CRC：通过。
- 解压副本后端：`python -m pytest -q` → 729 passed，5 warnings；`/health`、`/` 和 Stage13 API 均可访问。
- 固定输入 `seed=2026, eb_n0_db=8.0, n_training_symbols=60, n_payload_symbols=512, mu=0.01, path_delays_samples=[0,16], path_gains=[1.0,0.7]` 返回 `raw=60/512 (BER 0.1171875)`、`LMS=63/512 (BER 0.123046875)`；本次结果未优于 raw 基线，符合 Stage13 对学习率/信道的实验性限制。
- 前端 `npm run lint` 与 `npm run build`：通过（48 modules transformed）；Vite 5176 的首页和 `/#/stage13` URL 均返回 HTTP 200，Router 与 Stage13 模块也能由开发服务器提供。未完成浏览器 DOM 渲染和控件交互核验。
- 候选源码 CORS 白名单仅含 5173/5174，5176 页面到 8102 API 的浏览器端联调未作为通过证据；Stage13 API 通过独立 HTTP 请求成功运行。
- 文件：DOCX 内嵌 5 张 PNG；Oracle、Stage13 测试、`requirements.txt`、`package-lock.json` 存在；未发现疑似密钥路径或常见密钥格式命中。

上述运行数字仅描述本轮实际执行，不替代历史验收报告，也不将单次 BER 结果外推为普遍性能保证。
