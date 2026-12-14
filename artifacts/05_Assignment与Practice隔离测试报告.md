# 05 · Assignment 与 Practice 隔离测试报告

## Assignment

- `_public_lab` 不把 `seed`、`ber_theoretical`、`clean_reference` 加入作业页面；执行 API 通过 `_public_execution` allow-list 不返回 `clean_reference`/`private_corrected`。
- `StudentResponseRoute` 在所有 JSON 响应中递归处理 `mode=assignment` 对象；隐藏字段集合覆盖 clean references、clean BER、theoretical BER、seed、answer/fault、私有 I/Q 与 corrected data。
- 成绩详情使用 `_assignment_snapshot_for_student` allow-list：排除 `initial_data`，参数仅保留公开帧长度和 Eb/N0，initial metrics 仅保留 faulted 指标；score 通过 Assignment projection。
- 回归覆盖第一次/第二次提交、成绩列表、成绩详情、刷新、退出与重新登录后的列表，并递归扫描返回 JSON 键。
- 4097 个合法 clean error count（0…4096）× `none`、`dc_offset`、`frequency_offset`、`both` 四种场景 = 16,388 个完整 score/feedback 比较；每个场景所有分数、criteria、rationale、review、student projection 完全一致。逐条 SHA-256 与参考分对象见 JSONL。

## Practice

- `calculate_scores` 默认 Practice 模式；生产提交根据数据库 mode 明确分派。
- Practice 仍读取 clean-reference 公式；不隐藏 `clean_reference`、`ber_theoretical`、`practice_review` 或 paired clean metrics。
- 回归检查 Practice 页面 clean_reference 与 clean BER、提交回执 actual fault/paired clean/coaching、成绩详情 practice_review、理论 BER 参数与历史 clean-reference 得分公式。

## 已知数据隔离边界

数据库中的 `private_json` 和已存教师复核快照仍保留服务端隐藏基线，供服务端评分/复核；本轮仅保护学生可见响应和分数。教师后台授权界面不在本次范围内。现有 2 次 Assignment 提交、成绩记录字段、复核状态与数据库 schema 未改。
