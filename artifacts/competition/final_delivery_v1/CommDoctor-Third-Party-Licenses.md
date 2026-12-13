# CommDoctor 第三方组件与许可证核查

核查范围：仓库清单、`frontend/package.json`、`frontend/package-lock.json`、README 和源码资源。以下是依赖元数据核查，不构成完整法律意见。

## 依赖统计

锁文件记录的许可元数据共 70 条：MIT 54、Apache-2.0 2、MPL-2.0 12、ISC 1、BSD-3-Clause 1。统计依赖树中的许可证字段，未逐包复核所有版权文本、传递依赖边界和再分发义务。

| 组件类别 | 实际位置 | 核查结果 | 随包建议 |
|---|---|---|---|
| React / React DOM、Vite、TypeScript、oxlint 及类型包 | `frontend/package.json`、`package-lock.json` | 锁文件有版本和许可元数据 | 保留清单与锁文件；提交前生成完整 NOTICE |
| Python 运行库 | `backend/requirements.txt` | 已列出运行依赖；本轮未做全量 SPDX 法律复核 | 保留 requirements.txt，补充许可核对表 |
| 通信算法与数学模型 | `backend/*.py` | 属于公开标准/教学模型的实现，未发现明确第三方源码导入记录 | 在作品说明中注明公开模型和自有实验编排 |
| SVG/图标资源 | `frontend/public` | `favicon.svg`、`icons.svg` 来源与许可证据不足 | 标记待核实，不能声称已全部合规 |

## 状态

已确认：依赖清单和锁文件随候选包保留；未发现本轮打包进 `.env`、`node_modules`、虚拟环境或缓存目录。

待核实：根许可证/再分发授权、Python 依赖逐项许可证、SVG 资源来源、完整 NOTICE。未在本轮擅自新增许可证文件。
