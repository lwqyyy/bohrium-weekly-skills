# 输出契约（阅读14｜Nanopublication）

环境 `output_contract` 优先，以下字段须补齐。

## assertions 条目

| 字段 | 说明 |
|-|-|
| `id` | 稳定断言 id（A1,A2,…） |
| `subject` / `predicate` / `object` | 单主语+单谓词+单宾语 |
| `qualifiers` | 条件与限定范围（温度、浓度、体系…），不得省略 |
| `evidence` | `{text, location:{page,para,figure?}, evidence_type: direct\|indirect}`，最小充分片段 |
| `provenance` | `{paper_id,title,authors,year,version,doi_or_arxiv}` |
| `confidence` / `confidence_basis` | 置信度与依据（indirect 必须写推论链） |

## 受控谓词词表

`hasProperty / uses / improves / outperforms / supports / contradicts / causes / correlatesWith / measuredIn / reports`；词表外用 `custom:xxx` 并注明。

## 指标合格线

`atomicity_rate / evidence_bound_rate / evidence_support_rate / provenance_complete_rate / vocab_compliance_rate` 均 = 1.0。
