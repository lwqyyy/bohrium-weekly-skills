---
name: lit-knowledge-graph
description: 文献知识图谱构建：从论文集合抽取真实出现的实体与有证据支持的关系，按可解释判据归一别名，为每个节点与每条边绑定论文位置和原文片段，导出可查询的图谱结构。用于把一批论文转成可回溯、可查询、可增量更新的知识图谱。Use when building an evidence-bound, queryable knowledge graph from a set of papers.
---

# 文献知识图谱构建（抽得准 · 连得对 · 对得齐 · 查得到、回得去）

## 1. 用途与适用场景

围绕明确主题，从一批论文构建知识图谱。解决基础 Agent 的高频失败：

1. **凭常识补全**——实体是模型“知道”的概念，不是论文里真实出现的对象；
2. **共现当关系**——同段出现就连边，没有直接证据；
3. **重复节点**——同一对象的大小写/缩写/全称各成一个节点；
4. **无法回溯**——节点和边找不到论文位置与原文片段。

核心方法：**证据驱动抽取 + 受控类型词表 + 可解释别名归一 + 节点/边全证据绑定 + 机器校验**。

**Quick start (EN)**: read `/input/case.json` and `task.md` → follow the workflow below → write `/app/output/result.json` incrementally → at the end run `python3 scripts/kg_check.py --result /app/output/result.json` (sanity check: `--self-test`) → finally run `python3 scripts/finalize.py` to confirm result.json parses and covers every field in the case output_contract.

## 2. 输入与输出

**输入**：`/input/case.json`、`/input/task.md`、论文集合（案例指明）。环境契约文件先读。

**输出**（`/app/output/`）：
- `result.json`（见 §5）——图谱（可机读）；
- `graph.md`——节点/边/证据的人类可读清单；
- `queries.md`——查询与结果子图。

## 3. 工作流（严格按序）

1. **读论文**：明确主题边界，逐篇提取文字。
2. **实体抽取**：只抽论文中真实出现的对象（§4.1），记录表述原文与位置，区分作者自述与他人转述。
3. **别名归一**：按 §4.2 判据合并别名，写明合并依据；疑似同名不同对象不合并。
4. **关系抽取**：只建有证据支持的关系（§4.3），标类型、方向与适用条件。
5. **来源绑定**：每个节点、每条边挂证据（论文 id + 位置 + 原文片段），标证据强度。
6. **查询**：至少 3 个真实查询，给出结果子图与支撑证据；查不到的关系如实说明。
7. **机器校验**：跑 `scripts/kg_check.py`，处理违规后输出。

## 4. 规则

### 4.1 实体（抽得准）
- 类型词表：`material（材料/对象）/ method（方法）/ task（任务）/ metric（指标）/ researcher（研究者）/ conclusion（结论）`；
- 实体必须有论文中的表述原文与位置；凭常识补全的概念禁止入图。

### 4.2 别名归一（对得齐）
满足任一即合并，记录 `merge_basis`：
1. 规范化名称（小写、去标点/空格）相同；
2. 缩写与全称在**同一篇论文**中有对应说明（如 “density functional theory (DFT)”）；
3. 大小写/连字符变体（`solid-state` vs `Solid State`）。
**防误并**：同名不同对象（如不同材料同名）不合并，列入 `uncertainty`。

### 4.3 关系（连得对）
- 谓词词表：`uses / improves / outperforms / supports / contradicts / comparesWith / measuredBy / causes`；
- 方向与原文一致；`supports/contradicts` 区分直接与间接证据；
- 共现、综述转述、推测**不算直接证据**：转述标 `evidence_strength: indirect`，推测不建边。

### 4.4 查询（查得到）
- 至少 3 个真实查询（如“哪些方法改善了 X 的离子电导率”“Y 与哪些工作结论矛盾”）；
- 每个查询给结果子图（实体+关系 id）与支撑证据；无结果的查询如实输出空集与原因。

### 4.5 连通性与证据强度自检
- 每条边必须标 `evidence_strength: direct|indirect`（缺失或非法值脚本判违规）；
- 图中的孤立节点（不参与任何关系）提示关系抽取遗漏：能连则连，确无关系的在 `uncertainty` 说明原因。

### 4.6 增量更新
新论文加入时保留既有节点 id；新增/合并/冲突关系写入 `change_log`，冲突关系不得静默覆盖。

## 5. 输出格式（result.json）

```json
{
  "case_id": "…", "status": "success|partial|failed",
  "entities": [{"id": "E1", "name": "composite polymer electrolyte", "type": "material", "aliases": ["CPE"], "merge_basis": "规范化名称相同", "evidence": [{"paper_id": "p1", "location": {"page": 1, "para": "P2"}, "snippet": "…"}]}],
  "relations": [{"subject": "E1", "predicate": "outperforms", "object": "E2", "qualifiers": {"condition": "25 °C"}, "evidence": [{"paper_id": "p1", "location": {"page": 4, "para": "P9"}, "snippet": "…"}], "evidence_strength": "direct"}],
  "queries": [{"question": "…", "answer_entity_ids": ["E1"], "answer_relation_ids": [0], "evidence": ["p1/P9"]}],
  "verification": {"metrics": {"referential_integrity_rate": 1.0, "node_evidence_rate": 1.0, "edge_evidence_rate": 1.0, "duplicate_suspects": 0, "vocab_compliance_rate": 1.0, "query_count": 3}, "violations": []},
  "uncertainty": [], "sources": [], "change_log": []
}
```

`verification.metrics` 由 `scripts/kg_check.py` 真实运行生成。

## 6. 异常处理

- **PDF 无法解析**：该篇跳过并在 `sources` 说明，不凭题名补实体；
- **实体同名冲突**：不合并，列入 `uncertainty` 由人工定夺；
- **关系证据冲突**：两条边都保留并互相标 `contradicts` 候选，写入 `uncertainty`；
- **查询无结果**：输出空集与原因，不编造答案；
- **文献缺失**：按可见文献建图，覆盖范围写入 `sources`。

## 7. 执行要点（预算 · 自检 · 失败对策）

**预算纪律**：执行预算 64 次模型请求 / 900 秒 / 单次 16384 tokens。references/ 按需读取；开工后先写 `result.json` 骨架并逐步填充保存，实体/关系与证据绑定优先于图谱规模。

**开工自检**：先用 §8 的最小示例走一遍“论文→节点边→`kg_check.py`”流程，确认契约与脚本可用。

**常见失败与对策**：

| 失败 | 对策 |
|-|-|
| 凭常识补全实体 | §4.1 证据强制；脚本节点证据率 |
| 共现/推测当关系 | §4.3 直接证据限定；转述标 indirect |
| 同一对象多个节点 | §4.2 归一判据；脚本别名冲突检测 |
| 节点边不可回溯 | §3 第 5 步全证据绑定（id+位置+片段） |

## 8. 最小调用示例（示意，非正式案例结果）

论文 p1：“CPE outperforms PEO at 25 °C [Fig. 2]。” → 实体 E1（CPE，material）、E2（PEO，material）；边 E1—outperforms→E2（qualifier 25 °C，证据 p1/P9 片段）。若凭常识再加节点 “LLZO”（论文未出现），`kg_check.py` 报节点无证据违规。

## 状态语义与证据（由校验决定，不由乐观决定）

**双状态**：解析/抽取是否顺利与本题合同是否答完是两件事，分开记录。`case_status` 取值 `complete / incomplete / blocked / failed`：骨架阶段一律 `incomplete`；只有**全部合同必填字段有值、且每条答案的证据通过机检**，才允许写 `complete`；确实答不出的字段写入 `missing_information`（原因：`对象不存在 / 原文未报告 / 解析失败`），`case_status` 记 `blocked`。**字段为空却标 complete，比承认未完成更失分。**

**证据回查**：`evidence` 数组中每条答案记 `{"field": "<合同字段名>", "page": 页码, "quote": "原文逐字片段"}`，quote 取支撑该三元组的原文句子；实体名与数值须能在 quote 中找到。

**合同字段根级镜像**：案例 `output_contract` 要求的字段在 result 根上再写一份，使评委按 `result["<field>"]` 即可取值。

**机检**：`python3 scripts/evidence_check.py --result /app/output/result.json` 输出 `evidence_quote_hit_rate`、`number_trace_rate`、`status_consistent`，违规逐条定位；收尾仍跑 `finalize.py` 核对合同字段覆盖。
