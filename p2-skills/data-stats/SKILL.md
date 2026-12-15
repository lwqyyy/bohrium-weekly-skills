---
name: research-stats-interpretation
description: 统计分析与结果解读：先识别实验单位、技术重复、配对/重复测量和估计对象，再按变量类型、组数、分布与设计选择检验，报告效应量与置信区间，机器可读保存统计量并自动复算。用于可复跑、不过度解读的科研统计分析。Use when performing reproducible research statistics with experimental-unit routing, assumption-aware tests, effect sizes, confidence intervals and automatic numerical verification.
---

# 统计分析与结果解读（实验单位先行 · 方法有路由 · 数字可复算）

**Quick start (EN)**: read `/input/case.json` + `task.md` → clean to an analysis-ready table → identify experimental units, dependence and estimand → select the test from the routing rules → produce `stats.json`, `stats_report.md` and `result.json` → run `stats_check.py` + `finalize.py`.

## 1. 用途与边界

描述统计、推断统计、效应量、置信区间和结果解释。不做实验设计、样本量估算或论文写作。字段单位、分组含义、实验单位或估计对象不明时，列入 `missing_information`，**不为了产出数字而静默假设**。

## 2. Workflow

1. **读契约与数据字典**：契约字段、文件名和统计问题以案例为准；检查缺失、异常、重复并记录处理前后样本量。
2. **判定实验单位与估计对象**：区分独立个体、技术重复、配对、重复测量、嵌套/批次。技术重复先在单位内汇总，不能把读数当独立样本扩大 $n$；配对按单位 ID 对齐；明确估计对象是单位等权平均还是其他量。
3. **前提检查**：按分析单位检查分布、方差、样本量、零方差与缺失比例，保存统计量和中间结果。
4. **方法路由**：
   - 两组独立连续变量：Welch t 默认；明显非正态选 Mann–Whitney；
   - 两组配对：配对 t 或 Wilcoxon；
   - 多组独立：ANOVA/Welch ANOVA/Kruskal，并做事后比较和多重校正；
   - 分类变量：卡方或 Fisher；
   - 重复测量/嵌套：使用相关结构模型；无法正确建模时说明限制，不套独立样本检验。
5. **计算与机器可读输出**：单一分析脚本生成 `stats.json`，包含数据路径、值列/分组列、每组 $n$/均值/SD/SEM/95%CI，以及检验方法、统计量、自由度、p 值、效应量和检验级 CI；记录代码、版本、种子和中间结果。
6. **解释**：每条结论绑定方法、$n$、点估计、95%CI、效应量和 p 值。不显著不等于无效应，显著不等于实际意义大，观察性关联不写成因果。
7. **自动复核**：`stats_check.py` 从分析表重算组级统计和 CI，核对报告数字；不一致不得 complete。需要图表时记录图型选择及误差线含义。
8. **交付**：`stats_report.md` + 契约要求的 `result.json`，证据逐字引用分析输出；`finalize.py` 收尾。

## 3. 状态语义与证据

`case_status=complete` 仅当 契约齐全、实验单位和设计已判定、方法匹配、全部要求统计环节完成且自动复算一致。样本量不足、组内零方差或假设不成立且无合适方法时标 `blocked/partial`，说明原因，不硬算。所有数字必须能回指分析脚本与中间结果。

## 4. Validation（至少 8 项）

1. 契约字段齐全（finalize.py）；
2. 技术重复未冒充独立样本，配对/重复测量结构处理正确；
3. 检验方法与变量类型、组数、设计和分布匹配；
4. 描述统计、统计量、自由度、p 值、效应量和 CI 齐全；
5. 多重比较已校正或说明理由；
6. `stats_check.py` 重算 $n$/均值/SD/SEM/CI 一致，自由度与样本量自洽；
7. 单位、有效数字、代码、环境、种子和中间结果齐全；
8. 解释不夸大，不把不显著写成无效或相关写成因果。

## 5. Failure modes

| 症状 | 动作 |
|-|-|
| 技术重复被当独立样本 | 单位内汇总后以实验单位 $n$ 分析 |
| 三组被当两样本 t | 改多组方法并做事后校正 |
| 方差不齐 | Welch 或合适非参数方法 |
| 配对数据按独立分析 | 按单位 ID 配对后重算 |
| 组内零方差/样本不足 | 标 blocked/partial，说明限制 |
| 字段单位或估计对象不明 | 写 missing_information，不硬算 |
| 结果不显著 | 如实报告估计值与 CI，不换方法凑显著 |
| 预算将尽 | 保存 stats.json、中间结果与报告，status=partial |

## 6. 预算与输出经济学

64 请求 / 900 秒 / 16384 tokens。每案例目标 ≤13 次：读契约与数据 2 → 清洗 2 → 实验单位与路由 2 → 主分析 2 → 报告 2 → 自动复核与收尾 2。大表只让脚本读取，模型看摘要。

## 7. 最小调用示例（示意，非正式案例结果）

若每个实验单位有 3 次技术读数，先对单位内读数求均值，再以单位均值做两组 Welch 检验；独立样本量是单位数而非读数总数。`stats.json` 记录两组单位级 $n$/均值/SD/SEM/CI 和 Welch 统计量，`stats_check.py` 从单位级分析表重算一致后，报告才写结论。
