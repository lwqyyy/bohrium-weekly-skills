# 输出契约（阅读01｜文献文档解析）

环境 `output_contract` 优先，以下字段须补齐。

## result.json

| 字段 | 说明 |
|-|-|
| `source_text` | 提取的原始文字层（供逐字保真核验） |
| `document` | `{title, authors[], affiliations[], abstract}` |
| `blocks[]` | `{id, type, page, order, section, text}` 按阅读顺序排列 |
| `verification.metrics` | parse_check.py 真实运行生成 |

## 块类型

`heading / paragraph / figure_caption / table_caption / table / formula / footnote / reference_entry / other`；heading 保留层级编号，formula 保留编号与 LaTeX 记法。

## 指标合格线

`structure_coverage=1.0`（标题/作者/摘要/章节/参考文献）、`verbatim_fidelity_rate=1.0`、`anchor_rate=1.0`、`order_inversions=0`。

## 剔除规则

页眉、页脚、页码、水印不进入 blocks，但在 `sources` 中说明被剔除的版式元素；不可读块标 `〔不可读〕` 并保留页码。
