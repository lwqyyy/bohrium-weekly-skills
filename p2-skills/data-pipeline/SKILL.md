---
name: multistep-data-analysis-agent
description: 多步骤数据分析 Agent：把导入、清洗、分析、可视化、报告五段编成同一环境的可复跑流水线，使用哈希检查点恢复、结果 ID 自动回填报告数字，并独立核验产物血缘与数字一致性。用于多表科研数据的端到端可复核分析。Use when orchestrating a five-stage research data pipeline with verified checkpoints, resumable execution, lineage hashes and reports automatically bound to analysis results.
---

# 多步骤数据分析 Agent（五段串通 · 检查点可验证 · 报告数字同源）

**Quick start (EN)**: read `/input/case.json` + `task.md` → write `pipeline_spec.json` → execute ingest/clean/analyze/visualize/report in one environment → save `state.json`, `analysis-results.json`, report bindings and all artifacts → run `pipeline_check.py` + `finalize.py`.

## 1. 用途与边界

把原始表推进到可交回报告，保证导入、清洗、分析、可视化和报告真实串通。不追求覆盖所有统计方法；数据库只读查询，不执行写操作。

## 2. Workflow

1. **读契约**：确认 `output_contract`、必需字段、检查点与产物；默认文件名仅在契约未规定时使用。
2. **写 `pipeline_spec.json`**：五段分别声明输入、输出、字段映射/规则、完成判据和失败处理；明确适用边界。
3. **同环境顺序执行**：导入识别真实文件与字段；清洗保留规则和行数账；分析保存统计与中间结果；可视化从分析数据成图；报告只引用分析结果。
4. **写 `state.json` 检查点**：每步记录 `status / input_hash / spec_hash / code_hash / output_hash / upstream`。恢复时只复用哈希有效的步骤，标 `skipped_verified`；上游输入、规则或代码变化使下游失效。失败保留已完成产物并记录失败步骤。
5. **机器可读分析结果** `analysis-results.json`：每项结果含唯一 `result_id`、数值、单位、方法与来源产物。
6. **报告自动绑定**：报告草稿使用结果 ID 占位，由脚本生成最终 `report.md` 与 `report_bindings.json`。正文、表格和图注数字不得手工摘抄；数据更新后重新绑定。
7. **独立核验**：`pipeline_check.py` 检查五段产物、检查点哈希与上游关系、清洗行数账、图稿和报告绑定值；篡改或不一致不得 complete。
8. **交付**：`result.json` 按契约绑定真实产物、状态、异常与恢复入口；`finalize.py` 收尾。

## 3. 状态语义与证据

`case_status=complete` 仅当 五段全部完成、检查点与血缘有效、报告数字同源且独立核验通过。空表、列缺失、类型不符、除零、编码错误、数据库连接或权限失败必须记录为具体步骤的 `blocked/failed`，不静默修改或编结果。`evidence.quote` 取规则、日志、分析输出或绑定记录逐字行。

## 4. Validation（至少 8 项）

1. 契约字段齐全（finalize.py）；
2. 五段在同一环境真实执行，所需产物存在；
3. 字段映射、清洗规则与实际执行一致；
4. 检查点哈希有效，恢复只复用已验证步骤；
5. 上游变化会使下游失效，失败可从断点恢复；
6. 分析结果有 result_id、单位、方法与中间产物；
7. 报告正文/表格/图注数字与 analysis-results 自动绑定（pipeline_check.py）；
8. 代码、版本、种子、异常和恢复说明齐全。

## 5. Failure modes

| 症状 | 动作 |
|-|-|
| 五段各自为政 | 按 spec 在同一环境重跑并补齐上下游产物 |
| 失败后从头再来 | 读取 state.json，从未完成步恢复 |
| 上游改了但下游沿用旧结果 | 哈希失效后重跑下游 |
| 报告数字手抄错误 | 从 analysis-results 重新绑定生成报告 |
| 空表/列缺失/类型不符 | 在具体步骤标 failed，写明缺失字段 |
| 数据库失败或权限不足 | 记录只读查询与错误，标 blocked，不编结果 |
| 预算将尽 | 保存检查点、已验证产物与当前报告，status=partial |

## 6. 预算与输出经济学

64 请求 / 900 秒 / 16384 tokens。每案例目标 ≤14 次：读输入 2 → spec 1 → 五段执行与检查点 5 → 报告绑定 1 → 独立核验与恢复修正 2 → 收尾 1。大文件由脚本处理，模型只看摘要。

## 7. 最小调用示例（示意，非正式案例结果）

五段产物均已落盘，`analysis-results.json` 含 `{"result_id":"mean_A","value":2.5}`；报告中的对应占位符自动回填为 2.5，`report_bindings.json` 记录该绑定。若把绑定值篡改为 99，`pipeline_check.py` 必须报错；修正后复核通过才可标 complete。
