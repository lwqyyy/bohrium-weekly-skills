# result.json 输出契约（写作02｜学术语言润色）

若环境 `interface-example`/`execution-contract` 给出 `output_contract`，以其为准并补齐下列字段。

| 字段 | 类型 | 必填 | 说明 |
|-|-|-|-|
| `case_id` | string | 是 | 取自 `/input/case.json` |
| `status` | enum | 是 | `success`/`partial`/`failed` |
| `terminology` | array | 是 | `{term, locked, note, alt_renderings?}`，锁定全篇统一写法 |
| `pairs` | array | 是 | 逐句修改记录，见下 |
| `verification` | object | 是 | `metrics` 由 polish_guard.py 真实运行生成 |
| `uncertainty` | array<string> | 是 | 待作者确认项，无则 `[]` |
| `sources` | array<string> | 是 | 稿件路径 |
| `change_log` | array<string> | 否 | 改动说明 |

## pairs 条目

```json
{"id": "S1", "original": "原句", "polished": "改后句", "type": ["grammar"], "reason": "理由", "severity": "minor|major"}
```

- `id` 建议 `S{段落}.{句序}`，与 `edits.md` 一致，可回指。
- `type` 取值：`grammar | term | style | clarity | concision | keep`。
- 未改动段落不逐句列出，`change_log` 注明。

## verification.metrics（机器生成）

| 指标 | 含义 |
|-|-|
| `number_preservation_rate` | 数字/单位保留率 |
| `citation_preservation_rate` | 引用与图表编号保留率 |
| `qualifier_preservation_rate` | 限定/强度标记保留率 |
| `term_lock_rate` | 术语锁定率 |
| `mean_edit_similarity` | 平均改写相似度（佐证“最小编辑”） |

另：`over_edit_suspects`（相似度 < 0.45 的句子）为人工确认项，不作违规。
