# 输出契约（阅读15｜文献知识图谱构建）

环境 `output_contract` 优先，以下字段须补齐。

## entities / relations / queries

- `entities[]`：`{id, name, type, aliases[], merge_basis, evidence[]}`；
- `relations[]`：`{subject, predicate, object, qualifiers, evidence[], evidence_strength: direct|indirect}`；
- `queries[]`：`{question, answer_entity_ids[], answer_relation_ids[], evidence[]}`，≥3 个真实查询。
- 证据条目：`{paper_id, location:{page,para,figure?}, snippet}`。

## 受控词表

- 实体类型：`material / method / task / metric / researcher / conclusion`；
- 谓词：`uses / improves / outperforms / supports / contradicts / comparesWith / measuredBy / causes`。

## 别名归一判据（可解释）

1. 规范化名称（小写去标点）相同；
2. 同篇论文中缩写—全称有对应说明；
3. 大小写/连字符变体。
防误并：同名不同对象不合并，列入 `uncertainty`。

## 指标合格线

`referential_integrity_rate / node_evidence_rate / edge_evidence_rate / vocab_compliance_rate / strength_compliance_rate` 均 = 1.0；`duplicate_suspects = 0`；`isolated_nodes = 0`（否则在 uncertainty 说明）；`query_count ≥ 3`。
