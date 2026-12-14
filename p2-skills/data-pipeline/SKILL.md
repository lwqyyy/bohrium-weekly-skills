---
name: multistep-data-analysis-agent
description: 多步骤数据分析 Agent：把数据导入、字段对齐、清洗、统计、可视化与报告串成可复跑流水线，每步有明确输入输出、日志与完成判据，失败可定位并从中断点恢复。用于多表多来源科研数据的可复核分析。Use when orchestrating reproducible multi-step research data analysis with field alignment, checkpointing and auditable logs.
---

# 多步骤数据分析 Agent（步骤可复跑 · 边界写清楚 · 中断能恢复）

**Quick start (EN)**: read `/input/case.json` + `task.md` → write a pipeline plan with per-step inputs/outputs → execute step by step saving artifacts → log every decision → assemble `result.json` → run `data_check.py` + `finalize.py`.

## 1. 用途与边界

把数据导入、清洗、分析、可视化、报告生成编成可复跑流水线。不追求覆盖整个领域，只保证本题场景形成独立、可核验的新增价值。

## 2. Workflow

1. **读契约**：确定 `output_contract` 字段与最终交付物。
2. **写流水线计划** `pipeline.md`：步骤表（步骤名 / 输入文件 / 输出文件 / 完成判据 / 失败处理），并写明适用边界与不适用情况。
3. **字段对齐**：多表多来源先输出字段映射表（原名→标准名→类型→单位），主键对不齐时列出未匹配行，不强行丢弃。
4. **逐步执行**：每步一个可独立运行的函数/脚本，产物落盘 `/app/output/`；日志记录读入行数、过滤规则、影响行数、输出路径。每步结束立即更新 `result.json` 骨架。
5. **断点恢复**：计划中标明每步幂等性；失败时记录失败步骤、错误摘要与已保存产物，重跑只从未完成步继续。
6. **汇总**：主结果 + 质量与复现证据（原始快照、规则表、日志、代码、版本、种子）+ 异常说明。
7. **核验**：`data_check.py` 检查步骤与复现证据；关键结论用 `evidence` 绑定日志逐字行；`finalize.py` 收尾。

## 3. 状态语义与证据

`case_status` 由校验决定：计划内步骤全部完成、产物存在、日志与报告数字一致才为 `complete`。任一步失败时 `case_status=blocked`，写明失败步骤与恢复方式，不得只给最终结论。每条主结果须可追溯到具体步骤产物与日志行。

## 4. Validation（至少 7 项）

1. 契约字段齐全（finalize.py）；
2. 每步都有输入/输出/完成判据，且产物真实存在；
3. 字段映射表覆盖全部输入表；
4. 日志中的行数变化与报告一致；
5. 代码、版本、种子齐备，可复跑；
6. 异常与失败步骤单独列出，不静默；
7. 从中断点重跑能得到相同最终产物。

## 5. Failure modes

| 症状 | 动作 |
|-|-|
| 换一份同结构数据就跑不动 | 回到第 3 步参数化字段映射，禁止硬编码列名 |
| 多版本输入混淆 | 在计划中锁定输入文件哈希/版本 |
| 失败后只能从头再来 | 利用已落盘产物从未完成步恢复 |
| 只有结论和截图 | 补齐步骤产物、日志与代码 |
| 数据库查询失败 | 记录查询语句与错误，标记 blocked，不编结果 |
| 预算将尽 | 保存当前步骤产物与断点，status=partial |

## 6. 预算与输出经济学

64 请求 / 900 秒 / 16384 tokens。每案例 ≤14 次：读输入 2 → 计划 1 → 字段映射 1 → 步骤执行与日志 5 → 汇总 1 → 校验收尾 2。大文件只让脚本接触，模型只看摘要。

## 7. 最小调用示例（示意，非正式案例结果）

`pipeline.md` 定义 `ingest → align → clean → analyze → report` 五步。执行到 clean 时日志写 `drop_duplicates key=[sample_id,time]: 7 rows`；若 analyze 因缺列失败，`result.json` 记 `case_status=blocked`、`missing_information=[{"step":"analyze","reason":"缺少列 replicate"}]`，并保留前三步产物供恢复。
