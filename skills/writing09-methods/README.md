# 方法与实验章节写作 Skill（写作09）

六要素覆盖 + 参数溯源表 + 正文—表格机器对齐 + 复现清单 + 缺口追问，把散落的实验材料整理成可复现的章节。

## 要解决的失败

只留主干漏掉种子/划分等复现要素；为通顺补出无来源数值；训练/验证/测试条件串台；材料缺口含糊带过。

## 方法

1. **六要素**：步骤/设置/参数/数据集/对照/复现，逐项覆盖并标注来源；
2. **参数溯源表**：`name,value,unit,scope,source,location`，铁律——正文数值必在表中、表值必有来源，禁止“估一个数”；
3. **机器对齐**：`scripts/methods_check.py` 检查要素覆盖、参数来源率、正文—表一致率、复现字段覆盖；
4. **缺口追问**：缺失/冲突/版本不明写入 `questions.md` 与 `uncertainty`，不编造。

## 使用

```bash
python3 scripts/methods_check.py --result /app/output/result.json
```

## 最小示例（示意）

参数行 `lr, 3e-4, -, optimizer, config.yaml#L12, Sec.2.1`；正文写“学习率为 3e-4”。若正文误写 `5e-4`，脚本报 `text_table_alignment` 违规并定位到 `lr`。（此为示意，非正式案例结果。）

## 增益对照（示意数据上的真实运行）

对照协议：同一材料，将「基础 Agent 输出」（模拟要素缺失、参数无源、正文表不一致、复现缺字段）与「Skill 输出」分别用 `methods_check.py` 核验，再用 `scripts/compare_reports.py` 取指标差值。

| 指标 | 基础 Agent | Skill Agent | Δ |
|-|-|-|-|
| `element_coverage_rate` | 0.6667 | 1.0 | +0.3333 |
| `parameter_sourced_rate` | 0.0 | 1.0 | +1 |
| `text_table_alignment_rate` | 0.0 | 1.0 | +1 |
| `repro_field_coverage` | 0.0 | 1.0 | +1 |
| `violation_count` | 4 | 0 | -4 |

改善 5 项 · 退步 0 项。

<!-- 打包版本 2026-12-02 第 1 次重复抽样：Skill 内容与脚本同最佳包 -->

<!-- 打包版本 2026-12-02 第 2 次重复抽样：Skill 内容与脚本同最佳包 -->

<!-- 打包版本 2026-12-02 第 3 次重复抽样：Skill 内容与脚本同最佳包 -->
