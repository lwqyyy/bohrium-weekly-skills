---
name: research-stats-interpretation
description: 统计分析与结果解读：把含缺失/异常/重复的数据处理到可统计状态，按分布与研究设计选择检验方法，报告统计量、自由度、p 值、效应量与置信区间，并给出不夸大的解释。用于可复跑的科研统计分析。Use when running reproducible statistical analysis with assumption checks, effect sizes, confidence intervals and calibrated interpretation.
---

# 统计分析与结果解读（先验假设 · 效应量优先 · 结论有边界）

**Quick start (EN)**: read `/input/case.json` + `task.md` → clean to an analysis-ready table → test assumptions before choosing a test → compute statistics with one reproducible script → write `stats_report.md` + `result.json` → run `data_check.py`, `evidence_check.py`, `finalize.py`.

## 1. 用途与边界

描述统计、推断统计、效应量、置信区间与结果解释。不做实验设计、样本量估算或论文写作。

## 2. Workflow

1. **读契约**：列出 `output_contract` 全部字段与要求的交付文件。
2. **可统计化**：先处理缺失、异常、重复，并在报告中写明每一步影响的样本量；缺失不当 0、不静默整行删除。
3. **结构与分布核查**：明确因变量/自变量、组数、配对或独立、样本量；用 Shapiro-Wilk 等检查正态性、Levene 检查方差齐性，记录统计量与 p 值。
4. **方法选择**：把"分布 + 组数 + 设计"映射到方法（两独立组且近似正态→独立 t；非正态→Mann-Whitney；三组以上→ANOVA/Kruskal 并做事后校正；配对→配对检验）。**在报告中写明选择依据**，禁止反复换方法凑显著。
5. **计算**：单一 `analysis.py` 输出 描述统计（n/均值/SD/中位数/IQR）+ 检验统计量 + 自由度 + p 值 + **效应量**（Cohen's d / η² / r）+ **95% 置信区间**；固定随机种子并记录包版本。
6. **解释**：区分统计显著与实际意义；p≈0.04 只能写"在本样本中观察到差异"，不得写"证明有效"；多重比较必须说明校正方法（Bonferroni/FDR）。
7. **核验与交付**：`stats_report.md` + `result.json`；关键数字的 `evidence.quote` 取分析输出的逐字行；跑 `data_check.py` 与 `finalize.py`。

## 3. 状态语义与证据

`case_status` 由校验决定：所有契约字段有值、统计假设已检验、报告数字与分析输出一致才为 `complete`。数据不满足任何参数/非参数方法前提时，写 `missing_information` 并记 `blocked`，不硬套检验。每条结论必须能回指 `analysis.py` 的输出行与输入表版本。

## 4. Validation（至少 7 项）

1. 契约字段齐全（finalize.py）；
2. 清洗前后样本量一致可解释；
3. 检验方法与分布/组数/设计匹配，依据已写明；
4. 统计量、自由度、p 值、效应量、置信区间四项齐全且与代码输出一致；
5. 多重比较已校正或显式说明未校正的理由；
6. 单位与有效数字符合数据字典；
7. 同种子同版本可复跑出同一组数字。

## 5. Failure modes

| 症状 | 动作 |
|-|-|
| 三组数据被当两样本 t | 改 ANOVA/Kruskal，并做事后校正 |
| 小样本非正态 | 换非参数方法并报告效应量 |
| 缺失被当 0 | 回到第 2 步修正口径并重算 |
| 重复记录致样本虚增 | 先去重再统计，报告去重数量 |
| 数据库字段单位不明 | 查字典/元数据；不明则写 missing_information |
| 结果不显著 | 如实报告，不通过换方法制造显著 |

## 6. 预算与输出经济学

64 请求 / 900 秒 / 16384 tokens。每案例 ≤12 次：读契约与数据 2 → 清洗 2 → 假设检验 1 → 主分析脚本 2 → 报告 2 → 校验收尾 2。大表用脚本汇总，不整表粘贴。

## 7. 最小调用示例（示意，非正式案例结果）

两组各 12 个样本，Shapiro p=0.21/0.18、Levene p=0.34 → 选独立 t 检验。`analysis.py` 输出 `t(22)=2.31, p=0.0306, d=0.94, 95% CI [0.07,1.81]`。报告写"观察到组间差异（d=0.94），效应量偏大但样本量小，需独立重复验证"，并把该行作为 `evidence.quote`。
