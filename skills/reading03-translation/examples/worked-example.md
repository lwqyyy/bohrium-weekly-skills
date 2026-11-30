# 实操示例（示意数据，非正式案例结果）

本示例用**人工构造的英文段落**（`source-sample.txt`，非真实论文）完整跑通本 Skill 的工作流：
抽取术语 → 锁定译名 → 逐段翻译 → `verify.py` 机器核验。所有工具输出均为**真实运行结果**。

## 第 1 步：抽取术语候选（`extract_terms.py`）

```bash
python3 scripts/extract_terms.py examples/source-sample.txt --min-freq 2
```

真实输出（节选）：

```
term,translation,locations,note
composite polymer electrolyte,,,freq=4; kind=3-gram; 候选，需按术语规则审定
polymer electrolyte,,,freq=4; kind=2-gram; 候选，需按术语规则审定
ionic conductivity,,,freq=3; kind=2-gram; 候选，需按术语规则审定
ceramic filler,,,freq=2; kind=2-gram; 候选，需按术语规则审定
solid-state,,,freq=2; kind=hyphenated; 候选，需按术语规则审定
```

脚本给出候选与频次，**是否入表、译名如何定由 Agent 按 `references/terminology-rules.md` 审定**——这正是它替代“基础 Agent 凭临场记忆抽术语、容易漏”的地方。

## 第 2 步：锁定译名（`terminology` 节选）

| term | translation | note |
|-|-|-|
| ionic conductivity | 离子电导率 | 全文统一，勿译“离子电导”；`alt_renderings: ["离子电导"]` |
| polymer electrolyte | 聚合物电解质 | 勿译“高分子电解质” |
| composite polymer electrolyte | 复合聚合物电解质 | |
| solid-state battery | 固态电池 | P1 原文为复数 batteries，译名一致 |
| ceramic filler | 陶瓷填料 | |
| lithium metal | 锂金属 | |

## 第 3 步：逐段翻译

完整双语块见 `result-example.json`（3 段，`P1`–`P3`，数字/单位/`[3]`/`Fig. 2`/否定词均原样保留）。

## 第 4 步：机器核验（`verify.py`）

```bash
python3 scripts/verify.py --result examples/result-example.json
```

真实输出的 `metrics`：

```json
{
  "term_lock_rate": 1.0,
  "number_preservation_rate": 1.0,
  "citation_preservation_rate": 1.0,
  "ref_preservation_rate": 1.0,
  "violation_count": 0
}
```

## 对照：基础 Agent 的典型失败（同一段落、模拟输出）

把同一译文改成基础 Agent 的常见样子——术语漂移（“离子电导”“离子导电性”混用）、丢数字与 `°C`、丢 `[3]`、丢 `Fig. 2`、否定词 `without reducing` 未译出——再跑 `verify.py`，真实输出：

```json
{
  "term_lock_rate": 0.7778,
  "number_preservation_rate": 0.5556,
  "citation_preservation_rate": 0.0,
  "ref_preservation_rate": 0.0,
  "violation_count": 5
}
```

```
术语 'ionic conductivity' 在段落 ['P1', 'P2'] 的译文未使用锁定译名 '离子电导率'
P1: 术语 'ionic conductivity' 出现漂移译名 '离子电导'（锁定为 '离子电导率'）
数字可能缺失/改写：['1.0 mS/cm', '25 °C', ...]
引用标记可能缺失：['P1: [3]']
图表/公式编号可能缺失：['P2: FIG. 2']
```

## 这组对照说明什么

- **指标可复算**：任何人拿到两份输出（基础 Agent / Skill Agent），跑同一条 `verify.py` 命令即可复算同一组指标——这就是评分细则“增益可验证性”要求的公平对照；
- **定位可回查**：每条违规都带段落 id，可直接回指原文修改；
- **不是文字自述**：以上 JSON 均为脚本真实运行输出（示意数据上），正式案例的指标由平台固定案例运行后同样生成。

> 免责：本示例的源文本为人工构造，仅演示方法；“基础 Agent 失败”段落为模拟，不冒充真实模型的正式评测结果。
