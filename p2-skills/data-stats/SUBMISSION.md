# 统计分析与结果解读

## 好任务
科研统计常见错误包括技术重复冒充独立样本、配对结构错位、按 p 值大小选择方法、效应量与检验口径混用，以及报告数字无法独立复算。本 Skill 面向数据清洗、描述统计、推断统计和结果解释，强调真实执行、预声明和可复跑。

## 好作品
SKILL.md 以 analysis_spec.json 冻结数据、设计、组序、方法和校正。新增 scripts/analyze.py 实际读取 CSV/TSV/只读 SQLite，生成 cleaned.csv、quality.json、stats.json、stats_report.md、run.json 和基础 result.json；覆盖 Welch、Student、配对 t、Mann–Whitney、ANOVA+Holm、卡方及 2×2 Fisher。缺失、非数值、非有限值、完全重复和 IQR 异常均进入质量账，异常值只标记不自动删除。scripts/stats_check.py 不调用运行器计算函数，独立复算清洗账、描述统计、检验级 CI、统计量、自由度、p 值、效应量和 Holm 校正，并核对哈希。Welch ANOVA 明确拒绝而非误用普通 ANOVA，finalize.py 对照契约。

## 好效果
本地用合成数据完成十一项验收：含缺失/非数值/非有限值/重复行的 Welch 和 Student 分析通过；篡改检验级 CI 被拒绝；配对 Cohen dz 与 CI 通过，重复 pair-condition 被拒绝；三组 ANOVA 和 Holm 通过，篡改校正 p 值被拒绝；Welch ANOVA 不会被错误路由；零方差返回 partial；卡方和 Fisher 均通过。尚未在平台正式案例上验证 v5。自动复核依赖 numpy/scipy；复杂相关结构和未实现模型仍需明确限制，不能伪造完整分析。
