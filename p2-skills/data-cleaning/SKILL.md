---
name: research-data-cleaning
description: 科研数据清洗与处理：按案例契约与数据字典完成原始格式体检、缺失值、异常值、重复记录、格式转换和数据质量报告，输出机器可读指标并自动复算，保留规则、日志、代码和下游统计口径。Use when cleaning research datasets with contract-first outputs, explicit field rules, reproducible logs and independently recomputed quality metrics.
---

# 科研数据清洗与处理（契约优先 · 规则可复跑 · 数字自动复算）

**Quick start (EN)**: read `/input/case.json` + `task.md` → profile raw files without modifying them → write case-specific rules → run one reproducible cleaning script → emit the contracted table, `quality_report.md`, `metrics.json` and `result.json` → run `data_check.py` + `finalize.py`.

## 1. 用途与边界

处理缺失值、异常值、重复记录、格式/单位转换与数据质量报告。不做统计建模、图表美化、数据库运维或实验设计。

## 2. Workflow

1. **读契约**：提取 `output_contract` 的全部字段、文件名和目录。案例规定一律优先；`cleaned.csv`、`quality_report.md` 等仅为未规定时的默认名。契约字段最终直接放在 `result.json` 根级。
2. **原始格式体检**：只读检查表头位置、合并单元格、千分位、编码、日期格式、数值与单位混写、真实缺失标记、原始行数和字段类型。异常数字先核查口径或解析错误，再判断是否为真实极端值。
3. **写字段映射与规则表**：记录每字段的缺失处理、异常判据、去重主键、单位与编码转换。**案例数据字典与规则优先**；未规定时才按字段语义选择，并标为假设。本说明中的示例策略不是默认规则。
4. **执行清洗**：单一可复跑脚本完成全部处理，输出契约要求的结果表；日志逐步记录规则、影响行数和输出路径。缺失不得当作 0，异常值默认只标记，只有明确规则才删除。
5. **机器可读指标** `metrics.json`：至少包含 `rows_before / rows_after / missing_after / duplicates_removed`，以及适用的 `duplicates_remaining / duplicates_key / other_rows_removed`；字段级指标按案例要求补充。
6. **质量报告**：字段级五类处理清单、处理前后对照、未解决异常，并写明最终样本量、单位、缺失口径、字段类型、清洗假设及其对后续统计与图表选择的影响。
7. **自动复算**：`data_check.py` 从清洗后表格重算行数、缺失数和重复数，与 `metrics.json` 比对；不一致不得标 complete。
8. **交付**：`result.json` 包含契约字段、规则/日志/代码/指标路径、复现环境、异常说明与 `case_status`；`evidence.quote` 取规则、日志或报告的逐字行。`finalize.py` 收尾。

## 3. 状态语义与证据

`case_status` 由校验决定：契约字段齐全、五类处理均有记录、指标复算一致、代码可复跑才为 `complete`。数据字典缺失导致规则无法确定时写 `missing_information` 并记 `blocked`，不得编造。所有删除、填补和转换必须能定位到规则、数量和日志。

## 4. Validation（至少 8 项）

1. 契约字段与文件名逐项一致（finalize.py）；
2. 原始格式体检已完成，解析前后行数可解释；
3. 五类处理均有记录，不适用类别显式标注；
4. 清洗规则来自案例或有明确假设，未把示例当默认；
5. 去重主键真实存在，剩余重复数与声明一致；
6. 单位转换可逆核对，缺失未当 0；
7. `metrics.json` 与结果表自动复算一致（data_check.py）；
8. 同代码、同种子、同版本可复跑得到同一结果。

## 5. Failure modes

| 症状 | 动作 |
|-|-|
| 无数据字典 | 按字段语义给假设并写 uncertainty，不冒充已知 |
| 表头/合并单元格/千分位导致错读 | 回原始格式体检修正解析，再重算指标 |
| 缺失表示未测量 | 保留缺失标记，不当 0 |
| 异常可能是真实极端值 | 只标记；无明确规则不删除 |
| 多表主键对不齐 | 输出未匹配清单，不强行丢弃 |
| 指标与结果表不符 | 修清洗或指标，复算通过前禁止 complete |
| 预算将尽 | 保存当前表、日志与指标，status=partial |

## 6. 预算与输出经济学

64 请求 / 900 秒 / 16384 tokens。每案例目标 ≤12 次：读契约 1 → 原始体检 2 → 规则 1 → 清洗与日志 3 → 指标与报告 2 → 自动复算与收尾 2。大表由脚本统计摘要，不整表读入上下文。

## 7. 最小调用示例（示意，非正式案例结果）

若案例规定输出 `cleaned_data.csv` 且要求缺失保留，则不用默认文件名，也不擅自填补。假设结果表实测 128 行、缺失 4 个，`metrics.json` 必须写相同数字；`data_check.py` 自动复算通过后才允许 `case_status=complete`。
