---
name: multistep-data-analysis-agent
description: 多步骤数据分析 Agent：用同一规格真实执行导入、清洗、分析、可视化、报告五段，支持内置统计与绘图、步骤验收、超时控制、哈希断点恢复和结果 ID 报告绑定，并独立复算关键数字。Use when orchestrating an executable end-to-end research pipeline with built-in operations, validated checkpoints, resumable failures and independently verified report numbers.
---

# 多步骤数据分析 Agent（内置五阶段 · 步骤验收 · 可恢复 · 数字同源）

**Quick start (EN)**: read `/input/case.json` + `task.md` → write `pipeline_spec.json` with five built-in or custom stages → run `run_pipeline.py` → inspect state/quality/analysis/figure/report → verify with `pipeline_check.py` → complete the dynamic contract and `finalize.py`.

## 1. 用途与边界

把原始表推进到可交回报告，保证导入、清洗、分析、可视化和报告在同一环境真实串通。不追求覆盖所有统计方法；数据库只读查询，不执行写操作。字段语义、实验单位或估计对象不明时写 `missing_information`，不按数据集名称猜列。

## 2. 五阶段规格

`pipeline_spec.json` 的 `steps` 依次为：

1. **ingest**：`builtin=true`，声明 `source` 和可选 `query/fields`；支持 CSV/TSV 与 SQLite 单条 SELECT/WITH，只读 URI 和 authorizer 双重限制。生成 `raw.csv`、`field-mapping.json` 和原始行号。
2. **clean**：声明 `numeric_columns/required/missing/duplicates/filters/conversions`；按顺序执行类型转换、单位换算、精确去重、缺失和筛选。生成 `cleaned.csv` 与 `quality.json`，缺失不补零，异常默认只标记。
3. **analyze**：预声明 `method/groups/alpha` 和字段。支持 descriptive、Welch/Student、paired t、ANOVA、Kruskal、Pearson/Spearman；配对要求 pair-condition 唯一。生成带 `result_id/value/unit/method/source` 的 `analysis-results.json`。
4. **visualize**：支持 scatter、histogram、box、grouped_bar；真实生成 `figure.svg`、300 dpi 默认 `figure.png` 和 `figure-data.json`。分组柱状图直接绑定分析结果 ID，不另抄均值或 CI。
5. **report**：模板使用 `{{result_id}}`，从分析结果自动回填，生成 `report.md` 和 `report_bindings.json`；未知或未解析占位符失败。

每步必须声明 `inputs/outputs`。特殊方法仍可用自定义 `command`（argv 或 shell-free 字符串）；`code` 指向实际脚本。

## 3. 执行、验收与恢复

```bash
python scripts/run_pipeline.py --spec /app/work/pipeline_spec.json --outdir /app/output
python scripts/run_pipeline.py --spec /app/work/pipeline_spec.json --outdir /app/output --resume
```

运行器逐步执行并保存 `state.json`、`run.json`、`lineage.json` 和 `reproduce.py`。步骤完成需要：退出码为 0、声明产物齐全、内置或自定义 `accept` 验收通过。`accept` 可声明 `data/min_rows/required_fields` 和 `json_keys`；退出码为 0 不能绕过数据验收。

每步记录输入、规格、代码、上游执行 ID 和产物哈希。`--resume` 仅复用全部一致的步骤并标 `skipped_verified`；上游变化使下游失效。失败保留已完成步骤和 early artifacts，下游标 `stale`。`timeout` 限制单步时长；超时、缺列、空表、重复配对键或权限失败均记录到具体步骤，修复后用 `--resume` 继续。

## 4. 独立核验与交付

```bash
python scripts/pipeline_check.py --result /app/output/result.json --outdir /app/output
```

检查器核对五段产物、检查点、实际运行记录和报告占位符；对内置流程进一步复算重复记录、描述统计、Welch/Student、配对、ANOVA/Kruskal、相关结果，并核对图数据与分析结果、报告值与结果 ID。篡改后不得 complete。

`case_status=complete` 仅当 五段完成、步骤验收通过、血缘有效、数值与图/报告一致。失败或材料不足标 `partial/failed`。按动态契约补齐 `result.json`，`finalize.py` 收尾。

## 5. Validation

1. 契约字段、五段和所需产物齐全；
2. 字段映射、清洗规则、排除原因与行数账闭合；
3. 实验单位、配对键、统计方法与组序正确；
4. 步骤验收、退出码、超时和失败状态一致；
5. 检查点哈希有效，恢复只复用已验证步骤；
6. 分析结果从 cleaned.csv 独立复算一致；
7. 图数据和报告数字与分析结果同源；
8. 代码、版本、种子、血缘、异常和恢复说明齐全。

## 6. 预算与自测

64 请求 / 900 秒 / 16384 tokens。每案例目标 ≤14 次：读输入 2 → spec 1 → 五段执行与检查点 5 → 独立核验与恢复修正 3 → 视觉检查和收尾 2。大文件由脚本处理，模型只看摘要。

`python scripts/run_pipeline.py --self-test` 使用合成数据验证内置五段、合法配对、SQLite 只读、清洗账、报告绑定、篡改拦截、恢复、失效、超时、缺列和步骤验收。合成测试不冒充平台正式案例结果。
