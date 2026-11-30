# 输出契约（写作08｜引言与相关工作写作）

环境 `output_contract` 优先，以下字段须补齐。

## result.json

| 字段 | 说明 |
|-|-|
| `intro.background` | 背景段（脉络→问题→约束，禁空转铺垫） |
| `intro.related_work[]` | `{group, text, works[]}`：按路线分组，论断句挂 `[n]` |
| `intro.gap` | 由已引文献缺口推出，格式见下 |
| `intro.contributions[]` | `{id, text, evidence_anchor}` |
| `verification.metrics` | intro_check.py 真实运行生成 |
| `uncertainty` / `sources` / `change_log` | 常规 |

## 空白推导格式

`尽管 [a,b] 在 X 上取得进展，但它们在 Y（场景/条件）下仍…；本文通过 Z 填补这一缺口。`

空白必须被所引文献的局限支撑；支撑不足标 `〔空白依据不足，需作者确认〕` 并列入 `uncertainty`。

## 指标

| 指标 | 合格线（自检） |
|-|-|
| `element_completeness` | 1.0（四要素齐全） |
| `claim_citation_rate` | 1.0（相关工作论断句全部挂引用） |
| `contribution_evidence_rate` | 1.0（贡献全部挂证据锚点） |
| `gap_grounded` | true |
| `boilerplate_count` | 0 |
