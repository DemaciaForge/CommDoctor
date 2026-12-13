# 历史验收摘要（非本轮重测）

本摘要提炼自包内既有阶段验收记录与 `submission_pack_v1/recording_preflight_20261028_02/browser-acceptance.md`。数字为对应历史记录中的一次结果，不能相加为独立总量，也不是本轮打包验证结果。

## 自动化记录

Stage13 阶段验收报告记载完整后端套件 `729 passed, 5 warnings`，并记载 `npm run lint`、`npm run build` 通过。报告中的 warning 为 NumPy 边界测试 overflow 提示和 httpx deprecation 提示。该记录来自 v5 ZIP 内的 `artifacts/stage13-lms-adaptive-equalization-acceptance.md`；本次没有复跑这些命令。

## 2026-10-28 浏览器记录

- Stage09：Raw `53/512`，ZF 与 MMSE 各 `7/512`。
- Stage10：未编码 `4/256`，编码接收 `31/516`（含尾位），译码信息 `1/256`。
- Stage11：指定 64 位、4×4、burst 8 条件下，译码后信息错误 `2/64`。
- Stage12：一次 0–10 dB、步长 2、每点 512 位扫描；0/2/4 dB 的硬判决为 103/512、25/512、10/512，软判决为 33/512、5/512、0/512；6/8/10 dB 此次均为 0/512。
- Stage13：默认 seed/参数下 Raw `60/512`，LMS `63/512`，末段 MSE `0.3296`。本次结果显示训练误差下降但 payload BER 未改善。
- 直接访问 `/#/stage01` 只有导航和阶段标题；Stage01 的实测入口为首页 `/#/`。

这些数值是固定或记录条件下的历史样本，不构成一般性能保证。浏览器报告未覆盖干净环境安装；本打包阶段未启动服务或重测页面。
