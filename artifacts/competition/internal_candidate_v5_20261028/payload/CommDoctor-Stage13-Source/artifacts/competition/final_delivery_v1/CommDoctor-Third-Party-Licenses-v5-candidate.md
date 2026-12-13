# CommDoctor 第三方依赖与素材许可状态（v5 候选）

| 类别 | 核实证据 | 状态 |
|---|---|---|
| npm 依赖 | `frontend/package-lock.json` 的 70 项 license 字段：MIT 54、Apache-2.0 2、MPL-2.0 12、ISC 1、BSD-3-Clause 1 | 元数据已盘点；准确包的许可文本、版权/NOTICE 义务尚未逐项复核 |
| Python 依赖 | `backend/requirements.txt` 精确版本；本机安装发行物 metadata/license 文件可见 FastAPI MIT、Uvicorn BSD、NumPy/SciPy BSD 系列及附带组件、pytest MIT、httpx BSD、Pydantic MIT | 当前安装元数据初核；未审实际分发 wheel、构建差异和所有传递组件，不是完整许可结论 |
| SVG 素材 | `frontend/public/favicon.svg`（被 index.html 引用）、`frontend/public/icons.svg`（未发现源码引用） | 仓库没有来源 URL、作者或授权记录，待核实 |
| CommDoctor 自有代码 | README 标明许可证待定；根树无 LICENSE、NOTICE、COPYING | 权利归属及提交/公开再分发授权未确认 |

随包保留 package manifest/lock 和 Python requirements；未新增许可证、未删除素材、未生成未经确认的 NOTICE。源码公开再分发前需要权利人确认及完整第三方声明审查。
