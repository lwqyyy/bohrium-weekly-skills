# 输出契约与去重判据（写作04｜参考文献与引用管理）

环境 `interface-example`/`execution-contract` 的 `output_contract` 优先，以下字段须补齐。

## result.json 字段

| 字段 | 必填 | 说明 |
|-|-|-|
| `case_id` / `status` | 是 | 常规 |
| `manuscript_text` | 是 | 更新引用后的稿件全文（含 `[n]`） |
| `references` | 是 | `{id,title,authors[],year,venue,doi,merged_from[],note}` |
| `citation_actions` | 是 | `{type: insert\|renumber\|merge\|verify\|format, location, detail, evidence}`，每步改动留痕 |
| `verification.metrics` | 是 | cite_check.py 真实运行生成 |
| `uncertainty` / `sources` / `change_log` | 是/否 | 常规 |

## 指标

| 指标 | 含义 |
|-|-|
| `citation_coverage_rate` | 正文 `[n]` 在文献表中存在的比例 |
| `reference_utilization_rate` | 文献表被引用比例（未引用的进 uncertainty，不擅删） |
| `numbering_continuous` | 编号连续 1..N |
| `duplicate_suspects` | 重复嫌疑对数（含依据） |
| `doi_valid_rate` | DOI 格式合法率 |

## 去重判据（可解释）

满足任一即合并，记录 `merged_from` 与依据：
1. 规范化题名（小写去标点）相同；
2. 题名 token 重合度 ≥ 0.8 且第一作者姓与年份相同；
3. DOI 相同，或 arXiv 预印本与正式版明确对应（保留正式版并注明）。

防误并：题名相似但作者不同/同年不同刊 → 不合并，进 `uncertainty`。

## GB/T 7714—2015 要点

- 期刊：作者. 题名[J]. 刊名, 年, 卷(期): 起页-止页. DOI.
- 会议：作者. 题名[C]//会议名. 出版地: 出版者, 年: 页码.
- 预印本：作者. 题名[EB/OL]. arXiv:编号, 年.
- 英文作者姓全称+名首字母；≥4 位作者列前 3 位加 "et al."（中文加 "等"）。
