# Nanopublication 构建 Skill（阅读14）

原子断言 + 受控谓词词表 + 最小充分证据 + 来源元数据 + 机器校验，把论文段落变成可回溯、可机读的知识单元。

## 要解决的失败

整段塞进一个“断言”字段；证据只给笼统出处；断言—证据—论文链路易断；字段随意无法机读。

## 方法

1. **原子化**：一断言=一主语+一谓词+一宾语+限定条件；并列/因果拆多条，限定写入 `qualifiers`；
2. **受控谓词**：10 个词表谓词，方向必须正确，词表外 `custom:` 前缀；
3. **证据绑定**：最小充分原文片段 + 页/段定位，区分 direct/indirect，找不到证据的断言不输出；
4. **机器校验**：`scripts/nanopub_check.py` 输出原子化率、证据绑定率、证据支持率、来源完整率、词表合规率。

## 使用

```bash
python3 scripts/nanopub_check.py --result /app/output/result.json
```

## 最小示例（示意）

原文 “…reaches 3.5 mS/cm at 25 °C and retains 92% capacity after 200 cycles.” 拆成 A1（3.5 mS/cm @25 °C）与 A2（92% @200 cycles）两条，各绑句段证据；合并成一条则脚本报原子化违规。（此为示意，非正式案例结果。）

## 增益对照（示意数据上的真实运行）

对照协议：同一原文，将「基础 Agent 输出」（模拟复合断言、证据缺失、谓词出词表、来源不全）与「Skill 输出」分别用 `nanopub_check.py` 核验，再用 `scripts/compare_reports.py` 取指标差值。

| 指标 | 基础 Agent | Skill Agent | Δ |
|-|-|-|-|
| `atomicity_rate` | 0.0 | 1.0 | +1 |
| `evidence_bound_rate` | 0.0 | 1.0 | +1 |
| `provenance_complete_rate` | 0.0 | 1.0 | +1 |
| `vocab_compliance_rate` | 0.0 | 1.0 | +1 |
| `violation_count` | 4 | 0 | -4 |

改善 5 项 · 退步 0 项。
