# CommDoctor Stage05-R2.1：两个 P1 修复与独立回归报告

- 日期：2026-11-21（Asia/Shanghai）
- 工作副本：`D:\CommDoctor\projects\CommDoctor-main-stage05-r2-1`
- 原仓库：`D:\CommDoctor\projects\CommDoctor-main`（本轮只读）
- 基线审查：`artifacts/stage05-r2-independent-audit-2026-11-21.md`
- 审查报告 SHA-256：`ECFD17807D4EA66506AD53E8D52341FCB63461326DB5A77B7891348DA1BCD2CF`（与指定值一致）
- 范围：只处理 R2-01 与 R2-02。未处理 P2 身份认证，不进入 Stage05-R3。

## 1. 执行边界与原始问题

在任何代码改动之前，完整读取了 216 行独立审查报告并核对其 SHA-256。原仓库开始状态：HEAD `159ff7f58e171b15467c063c0b34c3e015f2e92a`；分支 `main`；初始完整 porcelain v2 状态记录 1153 行，状态快照 SHA-256 `6899D0CA50813B1074BF5B54F53F4F83472C98FB5FA3C9CF8C1F2C4F658A6714`。隔离目标开始时不存在；完整工作树复制成功，原目录和未跟踪文件均保留。
## 2. 修改文件

| 文件 | 修改 |
|---|---|
| `backend/student_lab.py` | 学生 JSON 响应净化防线、assignment 明确投影、评分证据映射/真实指标与执行记录、教师复核状态、保留内部私有评分数据。 |
| `backend/test_student_lab.py` | 更新完整五阶段 fixture 以提交结构化证据、真实数值主张、残差和 EVM 判断。 |
| `backend/test_stage05_r2_1_security.py` | 新增 assignment 全阶段响应递归私有键审计、成绩/历史/登出重登与内部快照保留检查；练习模式回归。 |
| `backend/test_stage05_r2_1_scoring_scenarios.py` | 32 组固定种子评分对抗/公平场景。 |
| `frontend/src/StudentPortalApp.tsx` | 增加证据关系、预期改善、执行偏离说明、实测值录入、BER/EVM/残差解释与机器分/教师复核明示。 |
| `frontend/src/StudentPortal.css` | 为新增结构化论证、实测值与调整记录添加响应式样式。 |
| `frontend/tests/e2e/student-lab.spec.ts` | Edge 全 API Network JSON 递归私有字段断言，覆盖刷新、退出重登与成绩恢复。 |

`backend/multi_fault.py`、`backend/test_multi_fault.py`、`frontend/src/MultiFaultApp.tsx` 与评分五项权重值未改。

## 3. P1-01 修复与前后对比

### 技术处理

1. `_public_lab` 改为按明确字段逐项构造。assignment 不返回理论 BER、seed、干净基线；原始接收数据、实际观测、执行实测指标仍供学生实验。practice 仍保留既有 seed/theoretical BER/clean reference 练习复盘。
2. `_public_execution` 对预演、执行和恢复态统一采用字段白名单；`clean_reference`、`private_corrected` 等私有字段不进入学生对象。
3. FastAPI 路由层 `StudentResponseRoute` 对带 `mode=assignment` 的任意嵌套 JSON 递归剔除私有字段，作为遗漏路由的纵深防线。
4. assignment 成绩历史通过 `_assignment_snapshot_for_student` 白名单投影；仅保留允许展示的参数、实际初始指标、用户操作、执行、验证、分析与成绩。干净参考帧、配对净数据、seed、answer key 均仅在服务端快照保存。
5. `ber_recovery_fraction` 依赖内部 clean BER，故不再出现在 assignment 提交收据、成绩列表维度详情或历史快照里；服务端数据库内照常保留并用于计算结果质量分。
6. `backend/test_stage05_r2_1_security.py` 覆盖注册/会话、start/current/get、measure、observe、plan、preview、execute、validate、analysis、submit、grades list/detail。每个 JSON 用递归键检查；Edge 再审计浏览器 Network 收到的所有 `/api/` JSON 并检查渲染文本。测试还确认 DB 私有 JSON 与成绩 snapshot 中基线完整保留。

| 路径 | 修复前 | 修复后 |
|---|---|---|
| assignment start/current/get | 含 `clean_reference`、`seed` 键（seed 值为 null 仍暴露内部字段名） | 两者不出现；只有已授权当前帧数据 |
| preview/execute | 执行对象含 `clean_reference` 和内部 corrected 数据可被黑名单漏项 | 统一执行白名单；不含基线/私有数组 |
| submit/grades/detail | 返回评分细则及历史快照；可侧推基线 | 隐藏基线依赖的机器细则投影；历史快照显式白名单 |
| 后端评分/审计 | 内外共用、容易误删内部数据 | DB `private_json` 与内部 snapshot 保留原值，计分仍从服务端证据计算 |

## 4. P1-02 评分计算与语义边界

### 权重

| 维度 | 上限 |
|---|---:|
| 问题诊断 | 30 |
| 方案决策 | 25 |
| 操作顺序 | 10 |
| 结果质量 | 25 |
| 分析与统计结论 | 10 |
| 总计 | 100 |

代码以 `SCORE_WEIGHTS` 命名常量固定以上五个上限。维度内部子权重调整；既定维度权重不变。

### 可复核计算

- **诊断 30**：8 个信号区段的 fault-mark 集合 F1（诊断维度 65%）与故障组合 F1（35%）；评分不读取 BER 结果来推断诊断正确，避免“碰巧 BER 好”洗掉错误诊断。
- **方案决策 25**：按真实故障对应补偿动作 F1 与执行一致性、诊断—动作一致性、估计值相对服务器存储真实 DC/epsilon 的误差、测量证据论证 F1、适用风险 F1、预期改善指标与实测改善集合 F1 计分。估计器不再凭名称固定排序；不同估计路径按实际估计误差比较。
- **操作顺序 10**：实际动作覆盖 5 分；真实频偏估计相对内部真实 epsilon 的精度与动作覆盖 5 分。BER 质量属于结果维度，不可替代顺序/决策错误。
- **结果质量 25**：同帧 BER 恢复率 12、残余 DC 4、残余频偏 4、星座 EVM 3、已运行检查的数量与通过率 2。clean baseline 仅参与服务器计算，相关派生 recovery fraction 不回传 assignment 学生。
- **分析 10**：当前实验所报至少 3 项数值与服务端 execution 字段逐值 `isclose` 验证（3）；BER 趋势（2）；DC/频偏残差与阈值分类（2）；EVM 趋势（1）；局限项集合 F1（1）；BER 结论与准确数值引用一致性（1）。错误数值、错误 BER/EVM 趋势或错误残差分类均扣分。

前端要求将选中的实测 BER/DC/频偏/EVM 数字输入提交；后端只信任当前 execution 并做精度比较，不接受学生提供分数。机器对自由文本没有语义理解能力，所以成绩显式标成“机器可验证分”，并标记 `teacher_review_required=true`，待复核项包含决策理由和分析文本。系统不将关键词、长度或段落数量冒充语义判分，也未接入外部模型/网络依赖。

### 计划与实际执行

初次方案写入 `initial_plan`，后续方案以 `plan_revisions` 追加，当前工作方案为 `plan`。执行记录包括初始和实际动作、顺序、DC/FREQ 增益、估计器、每一步测得参数与指标。无偏离为 `exact`；偏离需提供已采集证据引用及理由，否则记 `unsupported_deviation`；满足证据存在和理由最低长度后标记 `supported_deviation`。有据调整仍由实际结果计分并进入教师复核，不自动判错；无依据偏离一致性得分为 0。注意该支持标记只能验证证据引用真实存在、理由非空到阈值，**不能自动确认自由文本因果语义**，所以会触发教师复核。

## 5. 评分公平性 32 组场景

`backend/test_stage05_r2_1_scoring_scenarios.py` 固定 seed=913、`both` 样本，调用真实 `_run_execution` 和 `calculate_scores`。这是函数级受控场景矩阵，不伪称 32 次浏览器流程。32 项全部通过（32 passed）：

1. 完全正确诊断决策；2. 不同估计器误差比较；3. 错诊断但结果偶然好；4. 无意义理由；5. 有证据正确论证；6. trimmed-mean/phase-slope 替代路径；7. 计划正确却少做动作；8. 未计划动作；9. 有证据动态调整；10. 无依据动态调整；11. 好 BER 不抹除坏诊断；12. 复制错误指标；13. 正确指标但 BER 结论错误；14. 残差解释错误；15. 仅部分验证；16. 坏诊断+坏估计器；17. 缺论证；18. 证据与故障无关；19. 错误预期指标；20. 实测改善指标匹配；21. 反向操作顺序；22. 无执行记录；23. 故障帧空操作；24. 欠补偿；25. 过补偿；26. 不适用风险标签；27. 适用风险集合；28. BER 与诊断分独立；29. 有据调整优于无据调整；30. 文本长度不增加机器分；31. EVM 解释错误；32. 估计器计划更改需标记并复核。

不同估计器通过真实参数误差评分；操作路径分由其当前 frame 实测估计质量决定，而非要求名称与一个预设答案相同。跨多种噪声/SNR/随机帧统计校准不在本轮测试覆盖，仍是残余风险。

## 6. 回归与验收结果

| 检查 | 实测结果 |
|---|---|
| 后端完整 pytest（独立副本） | `774 passed, 5 warnings`；5 项为既有 NumPy overflow 与 HTTPX raw-content 弃用警告，未更改断言规避 |
| Stage05 定向（student_lab + multi_fault + 新安全 + 场景） | `58 passed` |
| 评分场景 | `32 passed` |
| assignment API 递归安全测试 | 完整路径通过；practice reference review 保留 |
| 前端 TypeScript + Vite production build | 通过；Vite 8.3.x，bundle 输出正常 |
| 前端 oxlint | 通过，无诊断 |
| Playwright + Microsoft Edge 五阶段 E2E | `1 passed`；走注册、assignment、测量、诊断、结构化论证、预演/执行、验证、分析、提交、成绩详情、刷新、退出重登恢复；逐个检查所收 assignment API JSON 私有字段 |
| Impeccable 页面检测（浏览器实际页面） | 扫描报告 6 项既有/总体 UI 反模式，其中含低对比度及默认 eyebrow 视觉模式；本轮未扩展成无关界面改造 |
| 补丁可用性 | 针对原仓库初始工作树 `git apply --check` 通过；未实际应用补丁到原仓库 |

**实验算法未变证据：**`backend/multi_fault.py` SHA-256 与原仓库基线、审查报告一致：`FF7D95090E4780D2F57D5888167D2F42CC46D47F29420008A5061F25048FCADB`；`backend/test_multi_fault.py` 与 `frontend/src/MultiFaultApp.tsx` 也未变。评分上限另有自动断言。

## 7. 文件 SHA-256

SHA-256 均为隔离副本交付时文件字节。

| 文件 | SHA-256 |
|---|---|
| `backend/student_lab.py` | E982EDCCD23CB0103CB3953E5AF6A445CC849A9CF584B4655DCA55D1072A74B8 |
| `backend/test_student_lab.py` | `93F19679DC01F5A88910BAD6F562BCDCB184F5650FCD2EB1398054BAD24E6911` |
| `backend/test_stage05_r2_1_security.py` | 7E7EEE8C1547D47FDBFBBAC15D7FFB4BFB2CA73F9887321BF81DA1FF07444ED1 |
| `backend/test_stage05_r2_1_scoring_scenarios.py` | 82285065E4DA4C1FF571B71378007A147D983956C7B0E33CA64FA63D5E76C926 |
| `frontend/src/StudentPortalApp.tsx` | B2626FBF70DF6DE1A87FB24D67AEF001DF5E85923F476F27D5EC404B5DC831D9 |
| `frontend/src/StudentPortal.css` | `02507DD5D6B3444449C793340655AB8F46D75BB7FE239C35DA2E69E1C7648DC7` |
| `frontend/tests/e2e/student-lab.spec.ts` | `8935A03A260E86B259C3EF344C0C2DD651A5ABECF67185CDBBBEBE8A7C21723E` |
| `stage05-r2-1-p1-remediation.patch` | `E47F5D7398AC9FD16676CBF80FCA02ECD26D8CDA2294C6EC6886FB26268D1E03` |

补丁共 7 个文件、187486 字节；相对原仓库初始工作树执行 `git apply --check` 通过，未对原仓库应用。

## 8. 原仓库保护与剩余风险

本轮结束再次记录原仓库 HEAD `159ff7f58e171b15467c063c0b34c3e015f2e92a`、分支 `main`，Porcelain v2 状态 1153 行；与改动前完整状态快照 SHA-256 完全相同：`6899D0CA50813B1074BF5B54F53F4F83472C98FB5FA3C9CF8C1F2C4F658A6714`。原仓库未改；未执行 commit/push/reset/clean/checkout/restore/stash；没有访问真实学生账号/数据库。隔离测试均以 pytest `tmp_path` 或 Playwright 临时 SQLite 目录执行。

剩余风险：

1. 方案理由与自由文本综合分析仍需教师人工复核；自动系统只评分服务器可核验数值/结构化映射，不声称理解文本。
2. 动态调整的证据引用/理由只能机器检查其引用和存在性；合理性由教师定夺。
3. 估计器公平性本轮是有限固定场景覆盖，未做多 SNR、多随机种子统计校准。
4. 原审查指出的 P2 自助学生身份绑定问题未处理。
5. E2E 是单主流程，不等同于所有设备、异常网络、生产 Uvicorn 长期负载测试。
6. Impeccable 扫描揭示若干既有全局对比度问题，保持本轮范围未改。

本轮到此停止，不进入 Stage05-R3，等待下一步。
