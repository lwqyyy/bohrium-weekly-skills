---
name: research-stats-interpretation
description: 统计分析与结果解读：识别实验单位与依赖结构，预声明检验、方向、效应量、CI 和多重校正，输出机器可读统计结果，并从分析表独立重算检验统计量、自由度、p 值与效应量。用于可复跑、口径一致的科研统计分析。Use when performing reproducible research statistics with experimental-unit routing, predeclared methods, effect sizes, confidence intervals and independent test-level numerical verification.
---

# 统计分析与结果解读（设计先行 · 方法预声明 · 检验级复算）

**Quick start (EN)**: read `/input/case.json` + `task.md` → clean with an explicit sample-accounting trail → identify experimental units and estimand → predeclare the method and reporting conventions → generate `stats.json`, `stats_report.md` and `result.json` → independently recompute with `stats_check.py` → `finalize.py`.

## 1. 设计、口径与边界

区分独立个体、技术重复、配对、重复测量和嵌套。技术重复先单位内汇总，不能扩大独立 $n$；配对按单位 ID 对齐；重复个体不能靠行去重解决。字段单位、分组含义或估计对象不明时写 `missing_information`，不静默假设。SQLite 仅做只读 schema 检查与 SELECT。

## 2. Workflow

1. **读契约与清洗**：确认输出字段、统计问题、单位和数据字典；记录缺失、异常、重复及每项分析实际排除的观测数，缺失/非数值绝不当 0。
2. **判定设计与前提**：明确实验单位、估计对象、组数、配对/独立、变量类型、样本量、零方差、分布和方差诊断。Levene/Shapiro 是诊断证据，不是机械切换开关。
3. **预声明分析**：在运行推断前固定方法、组序与差值方向、双侧/单侧、alpha、多重校正、效应量、CI 类型与实际意义阈值。**不得因某方法给出更小 p 值而换方法。**
4. **方法路由**：两组独立连续变量默认 Welch；配对用配对 t/Wilcoxon；多组用 ANOVA/Welch ANOVA/Kruskal 并做预声明的事后校正；分类变量用卡方/Fisher；重复测量/嵌套需相关结构模型，无法正确建模时说明限制。
5. **效应量与 CI 口径**：Welch/独立两组用均值差 CI + pooled-SD Hedges’ g；配对用配对差值 CI 与配对效应量；Mann–Whitney 用 rank-biserial；ANOVA 用 $\eta^2$，Kruskal 用 $\epsilon^2$，分类用 Cramér’s V。区间不能计算时保留 null 并说明，不编造。
6. **机器可读输出** `stats.json`：声明数据路径、分组/值列、每组 $n$/均值/SD/SEM/CI，检验方法、统计量、自由度、p 值、效应量类型与值、检验级 CI；保存代码、版本、种子与中间结果。
7. **检验级独立复算**：`stats_check.py` 从分析表重算描述统计及声明的检验，比较统计量、自由度、p 值和适用效应量；不一致不得 complete。
8. **覆盖矩阵与解释**：报告逐项覆盖缺失/异常/重复、统计假设、图表选择、代码运行、数据库字段与单位；每项有产物或标不适用。结论绑定方法、$n$、点估计、CI、效应量和 p 值；不显著≠无效，显著≠实际重要，关联≠因果。
9. **交付**：按契约写 `result.json`，证据逐字引用分析输出，`finalize.py` 收尾。

## 3. 状态语义

`complete` 要求契约齐全、设计与方法匹配、所需统计环节完整、检验级复算一致。样本不足、组内零方差、字段口径不明或方法不适用时标 `blocked/partial`，说明限制，不硬算。所有数字必须能回指分析脚本和中间结果。

## 4. Validation（至少 8 项）

1. 契约字段与交付文件齐全；
2. 实验单位、技术重复、配对和估计对象处理正确；
3. 方法、方向、alpha、效应量与校正在计算前已预声明；
4. 方法与变量类型、组数、设计和分布匹配；
5. 描述统计、统计量、自由度、p 值、效应量和 CI 齐全且口径一致；
6. `stats_check.py` 独立重算检验通过，多重比较校正正确；
7. 官方关键字段覆盖矩阵完整，代码、版本、种子和中间结果可复跑；
8. 解释不夸大，单位和有效数字符合数据字典。

## 5. Failure modes

| 症状 | 动作 |
|-|-|
| 技术重复冒充独立样本 | 单位内汇总后按实验单位分析 |
| 三组误用两样本 t | 改多组方法并做预声明校正 |
| 根据 p 值大小换方法 | 回预声明方法，保留原分析记录 |
| 配对数据按独立分析 | 按单位 ID 配对后重算 |
| 零方差/样本不足 | 标 partial/blocked，p 等不可算项为 null |
| 字段单位/估计对象不明 | 写 missing_information，不硬算 |
| 复算不一致 | 修真实分析或报告，不修改检查器迎合结果 |
| 预算将尽 | 保存 stats.json、中间结果与报告，status=partial |

## 6. 预算

64 请求 / 900 秒 / 16384 tokens。每案例目标 ≤13 次：读契约与清洗 3 → 设计与预声明 2 → 主分析 2 → 报告与覆盖矩阵 2 → 检验级复算 2 → 收尾 1。大表由脚本读取，模型只看摘要。

## 7. 最小调用示例（示意，非正式案例结果）

两组单位级观测预声明 Welch、第一组减第二组、双侧 alpha=0.05、Hedges’ g。`stats.json` 保存统计量和效应量类型；`stats_check.py` 从分析表重算 Welch 统计量、自由度、p 值和 g。若篡改 p 值，检查器必须报错，修正后才允许 complete。
