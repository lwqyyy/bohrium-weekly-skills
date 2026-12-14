# 文献知识图谱构建 Skill（阅读15）

证据驱动抽取 + 受控类型词表 + 可解释别名归一 + 节点/边全证据绑定 + 机器校验，把一批论文转成可回溯、可查询的知识图谱。

## 要解决的失败

凭常识补全论文中不存在的实体；共现当关系；同一对象多个节点；节点和边无法回指论文位置。

## 方法

1. **证据驱动**：实体必须带论文表述原文与位置，常识概念禁止入图；
2. **别名归一**：三条可解释判据（规范化名称相同/同篇缩写—全称说明/大小写连字符变体），防误并规则保护同名不同对象；
3. **关系有证**：只建有直接证据的边，类型/方向/适用条件与原文一致，转述标 indirect、推测不建边；
4. **可查询**：≥3 个真实查询带结果子图与证据，无结果如实输出；
5. **机器校验**：`scripts/kg_check.py` 检查引用完整性、节点/边证据率、别名冲突、词表合规、查询有效性。

## 使用

```bash
python3 scripts/kg_check.py --result /app/output/result.json
```

## 最小示例（示意）

论文 p1：“CPE outperforms PEO at 25 °C [Fig. 2]。” → E1（CPE）—outperforms→E2（PEO），证据 p1/P9。凭常识加论文未出现的 “LLZO” 节点 → 脚本报节点无证据违规。（此为示意，非正式案例结果。）

## 增益对照（示意数据上的真实运行）

对照协议：同一论文集，将「基础 Agent 输出」（模拟悬空边、常识节点、别名冲突、词表外类型/谓词、查询无效）与「Skill 输出」分别用 `kg_check.py` 核验，再用 `scripts/compare_reports.py` 取指标差值。

| 指标 | 基础 Agent | Skill Agent | Δ |
|-|-|-|-|
| `referential_integrity_rate` | 0.0 | 1.0 | +1 |
| `node_evidence_rate` | 0.5 | 1.0 | +0.5 |
| `edge_evidence_rate` | 0.0 | 1.0 | +1 |
| `vocab_compliance_rate` | 0.3333 | 1.0 | +0.6667 |
| `violation_count` | 8 | 0 | -8 |

改善 7 项 · 退步 0 项。

## 版本

- **v3**：执行要点 + compare_reports.py 增益对照。
- **v4**：`kg_check.py` 新增 `strength_compliance_rate`（evidence_strength 必须 direct|indirect，非法值判违规并定位到边）与 `isolated_nodes`（孤立节点提示关系抽取遗漏，进 suspects 并要求在 uncertainty 说明）；SKILL.md 同步 §4.5 连通性与证据强度自检。

<!-- 打包版本 2026-12-02 第 1 次重复抽样：Skill 内容与脚本同最佳包 -->

<!-- 打包版本 2026-12-02 第 2 次重复抽样：Skill 内容与脚本同最佳包 -->

<!-- 打包版本 2026-12-02 第 3 次重复抽样：Skill 内容与脚本同最佳包 -->
