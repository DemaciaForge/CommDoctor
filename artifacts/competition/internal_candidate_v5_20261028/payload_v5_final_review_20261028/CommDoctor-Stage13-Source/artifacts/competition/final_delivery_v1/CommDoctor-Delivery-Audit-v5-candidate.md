# CommDoctor v5 内部候选包交付审计（最终审阅副本）

- 锁定基线：`159ff7f58e171b15467c063c0b34c3e015f2e92a`；当前分支 `main`，HEAD 与 `origin/main` 均为该 SHA。初始暂存区和 tracked 工作区修改为 0；既有未跟踪条目未改动。
- ZIP 载荷基线核验：120 个 tracked 文件全部存在；116 个文件仅有 LF/CRLF 换行差异，按换行规范化后内容一致；README 是候选副本附加交付说明，较锁定提交增加版本与授权边界文字。未发现生产源码/测试因内容被改写。
- 作品介绍材料：v3 DOCX（848605 字节，SHA-256 `672a4f3ae6a763e3c1cba4ade547e25339a1e202a0ce86bede120cf1c4379ac8`）及同名 Markdown；DOCX OOXML 含 5 张 PNG 截图。
- ZIP 外部清单、包大小和 SHA-256 在最终 ZIP 生成后复算；包内不记录自身 ZIP 哈希，避免循环。

## 独立目录验证

- ZIP CRC/解压：通过。
- 后端：`python -m pytest -q` → 729 passed，5 warnings；`/health` → 200；`/` → 200；Stage13 API 固定输入返回 200，`raw=60/512 (BER 0.1171875)`、`LMS=63/512 (BER 0.123046875)`。
- 前端：`npm run lint` 通过；`npm run build` 通过（48 modules transformed）；Vite 5176 的 `/`、`/#/stage13` URL、`/src/Router.tsx`、`/src/Stage13LmsApp.tsx` 返回 HTTP 200。浏览器 DOM 渲染与控件交互未验证。
- 候选副本 CORS 白名单仅含 5173/5174；因独立验收使用 5176、后端使用 8102，未将浏览器 API 联调记为通过。Stage13 API 另以直接 HTTP 请求成功验证。
- 文件：DOCX 含 5 张 PNG；Oracle、Stage13 测试、`requirements.txt`、`package-lock.json` 存在；常见密钥路径/格式扫描无命中。

## 授权结论

根目录没有 LICENSE/NOTICE/COPYING，README 许可证为“待定”。提交作者和 GitHub contributor 记录只提供版本控制线索，不能证明实际权利人、全部贡献者或 AI 辅助代码的可授权范围。依赖许可证仅完成元数据盘点，SVG 来源/许可未核实。以上缺口是源码公开再分发的阻断项；在权利人和赛事提交范围确认前，本包只能称为内部候选包。

**最终判断：A（一致性）通过，B（独立目录运行）通过但浏览器 DOM/API 联调未完成，C（授权）未通过，D（升级为最终参赛源码包）不通过。须先解决权利人/贡献者授权、赛事源码公开范围、依赖逐项声明和 SVG 来源许可。**
