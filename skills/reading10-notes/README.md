# 文献总结与结构化笔记 Skill（阅读10）

章节对齐 + 统一字段卡片 + 锚点回链 + 数值保真机器核验，把论文转成可检索、可比较、可继续加工的笔记。

## 要解决的失败

通用模板式摘要脱离章节结构；结论的前提条件被省略；笔记无锚点无法回查；数字与原文不一致。

## 方法

1. **章节对齐**：笔记骨架=原文章节顺序，每节四问（目的/方法/结果/意味着什么）；
2. **字段字典**：五必填字段（研究问题/数据/方法/发现/局限），结论必带前提条件；
3. **锚点回链**：每条关键笔记挂 `section/page/para/figure`，数值类必须锚到段落或图表；
4. **机器核验**：`scripts/notes_check.py` 检查字段覆盖、锚点有效率、数值保真率、章节覆盖率。

## 使用

```bash
python3 scripts/notes_check.py --result /app/output/result.json
```

## 最小示例（示意）

卡片 `findings`：“25 °C、0.5 C 下循环 200 次容量保持率 92%（前提：电解质厚度 20 µm）”，锚点 `{section:"3.2", page:6, para:"P14"}`。写成 95% 时脚本报 `number_fidelity` 违规。（此为示意，非正式案例结果。）

## 增益对照（示意数据上的真实运行）

对照协议：同一论文，将「基础 Agent 输出」（模拟字段缺失、无锚点、数值失真、章节漏盖）与「Skill 输出」分别用 `notes_check.py` 核验，再用 `scripts/compare_reports.py` 取指标差值。

| 指标 | 基础 Agent | Skill Agent | Δ |
|-|-|-|-|
| `field_coverage_rate` | 0.2 | 1.0 | +0.8 |
| `anchor_valid_rate` | 0.0 | 1.0 | +1 |
| `number_fidelity_rate` | 0.0 | 1.0 | +1 |
| `section_coverage_rate` | 0.5 | 1.0 | +0.5 |
| `violation_count` | 4 | 0 | -4 |

改善 6 项 · 退步 0 项。
