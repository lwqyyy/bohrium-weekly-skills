# 输出契约（阅读10｜文献总结与结构化笔记）

环境 `output_contract` 优先，以下字段须补齐。

## result.json

| 字段 | 说明 |
|-|-|
| `source_text` | 原文提取文本（供数值保真核验） |
| `paper_sections[]` | 原文实际章节（保留层级与编号） |
| `section_notes[]` | `{section, summary, anchors[]}`，按原文章节对齐 |
| `cards[]` | `{field, content, anchor:{section,page,para,figure?}}` |
| `knowledge_items[]` | `{term, definition, anchor}`，同义归并、去重 |
| `verification.metrics` | notes_check.py 真实运行生成 |

## 必填字段

`research_question`、`data`（含版本）、`methods`（含条件）、`findings`（含数值与前提）、`limitations`（具体失效场景）。推荐：`contributions`、`setup`、`future_work`。

## 锚点格式

`{"section": "原文节名/编号", "page": 页码, "para": "P 编号", "figure": "Fig./Table 号（如适用）"}`——数值类笔记必须锚到段落或图表。

## 指标合格线

`field_coverage_rate=1.0`、`anchor_valid_rate=1.0`、`number_fidelity_rate=1.0`、`section_coverage_rate=1.0`。
