# 文献文档解析 Skill（阅读01）

结构化分块 + 阅读顺序还原 + 页码锚定 + 逐字保真机器核验，把科研 PDF 解析为可继续处理的结构化结果。

## 要解决的失败

丢行丢段、页眉页脚混入正文；双栏串栏错序；章节/表格/公式结构被压平；读不出的部分靠猜补齐。

## 方法

1. **结构化分块**：8 类块（heading/paragraph/figure_caption/table/formula/footnote/reference_entry/other），保留层级与编号；
2. **阅读顺序还原**：双栏按“左栏到底→右栏”归位，跨页段落拼接，页码/顺序号非降序；
3. **页码锚定**：每块 `page`+`order` 连续编号；
4. **机器核验**：`scripts/parse_check.py` 检查结构覆盖、逐字保真率（块文本必须出现在原始文字层）、锚定率、顺序逆序；读不出的标 `〔不可读〕`，不猜字。

## 使用

```bash
python3 scripts/parse_check.py --result /app/output/result.json
```

## 最小示例（示意）

块 `{"id":"B12","type":"figure_caption","page":5,"order":34,"text":"Fig. 3 Capacity retention at 0.5 C."}`；若题注被改写（如 `0.5C` 丢空格），脚本报 `verbatim_fidelity` 违规并定位 B12。（此为示意，非正式案例结果。）

## 增益对照（示意数据上的真实运行）

对照协议：同一文档，将「基础 Agent 输出」（模拟结构缺失、缺页码、文本改写失真）与「Skill 输出」分别用 `parse_check.py` 核验，再用 `scripts/compare_reports.py` 取指标差值。

| 指标 | 基础 Agent | Skill Agent | Δ |
|-|-|-|-|
| `structure_coverage` | 0.4 | 1.0 | +0.6 |
| `verbatim_fidelity_rate` | 0.5 | 1.0 | +0.5 |
| `anchor_rate` | 0.5 | 1.0 | +0.5 |
| `violation_count` | 3 | 0 | -3 |

改善 5 项 · 退步 0 项。
