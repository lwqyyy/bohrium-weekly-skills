---
name: research-stats-interpretation
description: 统计分析与结果解读：用规格驱动脚本完成数据清洗、描述统计、推断统计、效应量与置信区间，识别实验单位和配对结构，独立复算检验、Holm 校正及清洗排除账。用于可复跑、可核验的科研统计分析。Use when executing reproducible research statistics with cleaning accountability, predeclared methods, effect sizes, confidence intervals and independent numerical verification.
---

# 统计分析与结果解读（真实执行 · 清洗可追踪 · 数值独立复算）

**Quick start (EN)**: read `/input/case.json` + `task.md` → freeze `analysis_spec.json` → run `analyze.py` → inspect `stats.json` and `stats_report.md` → independently verify with `stats_check.py` → complete the dynamic contract and run `finalize.py`.

## 1. 设计与边界

区分独立个体、技术重复、配对、重复测量和嵌套。技术重复先按预声明规则在单位内汇总，不能扩大独立 $n$；重复个体不能靠行去重解决。字段单位、分组含义或估计对象不明时写 `missing_information`，不静默假设。SQLite 仅允许一条只读 SELECT/WITH 查询。

支持的实际运行方法：`welch_t`、`student_t`、`paired_t`、`mann_whitney`、`anova`（可做 Holm 事后比较）、`chi_square` 和 `fisher`（2×2）。**Welch ANOVA 当前明确拒绝，不得退回普通 ANOVA 冒充。**其他设计或模型不适用时标 `partial/blocked`，不硬算。

## 2. 可执行流程

1. **读契约与数据字典**：确认 `output_contract`、统计问题、字段、单位、实验单位和估计对象。
2. **冻结 `analysis_spec.json`**：声明 `data / method / groups / alpha / duplicate_policy / multiple_comparison / seed`；组间分析声明 `group_column / value_column`，配对另加 `pair_column`，分类分析声明 `table` 或 `row_column / column_column`。方法、组序、差值方向、CI 和多重校正必须在看推断结果前固定，不得按较小 p 值换方法。
3. **真实运行**：

   ```bash
   python scripts/analyze.py --spec /app/work/analysis_spec.json --outdir /app/output
   ```

   支持 CSV/TSV/只读 SQLite。运行器统计缺失、非数值、非有限值、完全重复行和 IQR 异常值；异常值只标记、不自动删除。`duplicate_policy` 只能是 `keep` 或有科学依据的 `exclude_exact_rows`。
4. **检查分析表与排除账**：`cleaned.csv` 保存重复策略后的数据；`quality.json` 记录原始行数、重复数、排除数和字段质量。每项分析另记有效观测、排除原因和最终样本数；缺失或非数值绝不当 0。
5. **描述与推断**：`stats.json` 由脚本生成，包含组级 $n$/均值/SD/SEM/中位数/CI，以及检验统计量、自由度、p 值、效应量和检验级 CI。Welch/Student 使用 pooled-SD Hedges’ g；配对使用 Cohen’s $d_z$；Mann–Whitney 使用 rank-biserial；ANOVA 使用 $\eta^2$；分类使用 Cramér’s V 或 odds ratio。无法定义的区间保留 `null`。
6. **配对与多组**：配对必须按 pair ID 唯一对齐，重复 pair-condition 直接失败；描述统计基于完整配对观测。ANOVA 预声明 `multiple_comparison=holm` 时，输出全部两两 Student t 原始 p 值、Hedges’ g 和 Holm 校正结果。
7. **独立复核**：

   ```bash
   python scripts/stats_check.py --result /app/output/result.json --outdir /app/output
   ```

   检查器不导入运行器的计算函数，直接读取原始数据、规格和清洗表，复算清洗账、描述统计、检验级 CI、统计量、自由度、p 值、效应量及 Holm 校正，并核对数据/规格哈希。
8. **解释与交付**：`stats_report.md` 绑定实际结果；结论写清方法、$n$、点估计、CI、效应量和 p 值。不显著≠无效，显著≠实际重要，关联≠因果。按契约补齐 `result.json`，`finalize.py` 收尾。

## 3. 状态语义

`case_status=complete` 仅当 设计与方法匹配、所需统计环节完整、独立复算零违规。样本不足、组内零方差、重复配对键、字段口径不明或方法不支持时标 `partial/blocked`，写明原因，不可计算项为 `null`。任何篡改或不一致都不得通过修改检查器来消除。

## 4. Validation

1. 契约字段与交付文件齐全；
2. 实验单位、技术重复、配对和估计对象处理正确；
3. 方法、组序、方向、alpha、效应量和校正在计算前预声明；
4. 缺失/重复/异常值及每项分析排除账闭合；
5. 描述统计、检验统计量、自由度、p 值、效应量和 CI 与复算一致；
6. 配对 ID 唯一对齐，多重比较族与 Holm 校正正确；
7. 数据/规格哈希、代码、版本、种子和中间结果可复跑；
8. 解释不夸大，单位和有效数字符合数据字典。

## 5. 失败处理

| 症状 | 动作 |
|-|-|
| 技术重复冒充独立样本 | 按预声明规则先汇总到实验单位 |
| 三组误用两组 t | 改 ANOVA 并按需预声明 Holm |
| 配对 ID 重复或缺失 | 停止并报告，不按独立样本替代 |
| Welch ANOVA 请求 | 明确不支持，不路由到普通 ANOVA |
| 零方差/样本不足 | 标 partial，p 等不可算项为 null |
| 清洗或数值复算不一致 | 修真实上游产物后重跑，不迎合检查器 |
| 预算将尽 | 保存 stats、质量账、运行日志与报告，status=partial |

## 6. 预算与自测

64 请求 / 900 秒 / 16384 tokens。每案例目标 ≤13 次：读契约与规格 3 → 运行 2 → 清洗与统计复核 3 → 报告解释 2 → 收尾 1。大表由脚本处理，模型只看摘要。

`python scripts/analyze.py --self-test` 使用合成数据验证 Welch/Student、配对、ANOVA+Holm、卡方/Fisher、清洗账、错误拦截和零方差状态。合成测试不冒充平台正式案例结果。
