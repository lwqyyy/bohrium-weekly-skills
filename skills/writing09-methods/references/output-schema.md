# 输出契约（写作09｜方法与实验章节写作）

环境 `output_contract` 优先，以下字段须补齐。

## result.json

| 字段 | 说明 |
|-|-|
| `sections.steps` | 有序步骤，每步含输入/操作/输出/判断条件 |
| `sections.setup` | 硬件、版本、环境、种子、重复次数（训练/验证/测试分开） |
| `sections.parameters_text` | 正文参数叙述（数值与参数表一致） |
| `sections.dataset` | 名称/版本/规模/预处理/划分/子集用途 |
| `sections.baselines` | 基线及版本、同预算条件、指标与统计方式 |
| `sections.reproducibility` | 代码版本/环境/命令/种子/数据版本与获取 |
| `parameters[]` | `{name,value,unit,scope,source,location}` 参数溯源表 |
| `verification.metrics` | methods_check.py 真实运行生成 |

## 指标与自检合格线

| 指标 | 合格线 |
|-|-|
| `element_coverage_rate` | 1.0 |
| `parameter_sourced_rate` | 1.0（无来源者标〔来源缺失〕） |
| `text_table_alignment_rate` | 1.0 |
| `repro_field_coverage` | 1.0（seed/version/environment/command/data_version） |

## 限制条件写法

落到具体失效场景：`本方法在 X 条件下失效（如 Y>Z 时），适用范围为…`；禁止 `存在一定局限性` 类套话。
