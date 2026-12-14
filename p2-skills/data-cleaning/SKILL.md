---
name: research-data-cleaning
description: 科研数据清洗与处理：按数据字典完成缺失值、异常值、重复记录、格式转换与数据质量报告，保留规则表、日志与可复跑代码，使清洗结果可被独立复核。用于把原始科研数据整理成可统计、可复用的干净表。Use when cleaning research datasets with explicit rules, reproducible logs and a field-level quality report.
---

# 科研数据清洗与处理（规则先行 · 数字可复算 · 异常不静默）

**Quick start (EN)**: read `/input/case.json` + `task.md` → inspect the raw files and data dictionary → write rules before editing data → produce `cleaned.csv` + `quality_report.md` + `result.json` under `/app/output/` → run `python3 scripts/data_check.py` and `python3 scripts/finalize.py`.

## 1. 用途与边界

处理五类问题：缺失值、异常值、重复记录、格式/单位转换、数据质量报告。不做统计建模、图表美化、数据库运维或实验设计。

## 2. Workflow

1. **读契约**：从 `case.json`/`task.md` 抠出 `output_contract` 的字段名与交付文件名，列成清单，最终逐项核对。
2. **只读勘察**：列出全部输入文件，读数据字典；用脚本输出每个字段的类型、缺失数、唯一值数、量纲与示例值。**先不修改任何数据。**
3. **写字段映射与规则表** `rules.md`：每个字段给出 缺失处理（删除/填补/标记）、异常判据（如 IQR 1.5 倍、物理量程）、去重主键、单位与编码转换；规则必须引用字段语义，不允许"看着像异常就删"。
4. **执行清洗**：用一段可复跑脚本 `clean.py` 完成全部处理，输出 `cleaned.csv`；每一步打印影响行数到 `clean.log`。
5. **质量报告** `quality_report.md`：字段级问题清单 + 处理前后行数/缺失数/异常数/重复数对照 + 仍存疑的字段。
6. **核验**：`data_check.py` 检查结构与复现证据；若报告给出 `rows`/`missing`，用 `--cleaned cleaned.csv --reported '{"rows":N,"missing":M}'` 复核与实际表一致。
7. **写 result.json**：包含契约字段、规则表与日志路径、`evidence`（每条关键结论给 `{field, quote}`，quote 取日志或规则表中的逐字行）、`case_status` 与异常说明。

## 3. 状态语义与证据

- `case_status`：`complete / incomplete / blocked / failed`，由校验决定，不由乐观程度决定；骨架一律 `incomplete`，五类处理全部完成且报告数字复算通过才允许 `complete`。
- 数据本身无法支撑的处理（如字典未定义某字段单位）写入 `missing_information`，状态记 `blocked`，**不得编造规则**。
- 任何被删除/填补的行都必须能在日志中定位到规则与数量；异常若被保留，写明保留理由。

## 4. Validation（至少 6 项）

1. 契约字段齐全且根级可直取（finalize.py）；
2. 五类处理均有记录，无处理的类别显式标注"不适用"；
3. 清洗前后行数、缺失数、重复数与报告一致；
4. 去重主键真实存在且组合唯一；
5. 单位转换给出换算式且可逆核对（如 μg→mg 除以 1000）；
6. `clean.py` 可重跑得到同一 `cleaned.csv`（同种子、同版本）。

## 5. Failure modes

| 症状 | 动作 |
|-|-|
| 无数据字典 | 依据字段名与值域推断，推断处写入 uncertainty，不冒充已知 |
| 缺失值其实是"未测量" | 保留缺失标记，不当 0 参与后续计算 |
| 异常值可能是真实极端值 | 只标记不删除，除非规则明确且写明理由 |
| 多表主键对不齐 | 输出未匹配行清单，不强行 inner join 丢弃 |
| 编码混乱/日期格式混杂 | 记录原始字符串与解析规则，失败行进 anomalies |
| 预算将尽 | 保存当前 cleaned.csv 与日志，status=partial 并说明未完成项 |

## 6. 预算与输出经济学

64 次模型请求 / 900 秒 / 单次 16384 tokens。每案例目标 ≤12 次：读输入 2 → 勘察 1 → 规则 1 → 清洗脚本与执行 3 → 报告 1 → 校验与收尾 2。数据文件不要整表读入上下文，用脚本统计摘要。

## 7. 最小调用示例（示意，非正式案例结果）

输入 `raw.csv` 含列 `concentration_ug`，规则表写明"转 mg：数值 ÷1000；缺失不填补，标记 NA"。执行后 `clean.log` 出现 `convert concentration_ug: 128 rows, unit ug->mg`，质量报告写"缺失 4 行（字段 concentration）"，`data_check.py --reported '{"rows":128,"missing":4}'` 复核通过。
