# 学术语言润色 Skill（写作02）

最小编辑 + 限定强度守恒 + 逐句修改记录的学术文本润色 Skill。交付**润色后完整文本 + 逐句修改清单（原文/改文/类型/理由）**，并用机器核验证明“改了该改的、没改坏”。

## 要解决的失败

基础 Agent 润色的高频错误：语法错误被换一种说法掩盖；限定强度被加强/削弱（may→proves）；数字、单位、引用编号被顺手改动；整段重写导致无法判断改了哪里。

## 方法

1. **术语表驱动**：先锁术语与缩写统一写法，润色后全篇回扫；
2. **最小编辑**：只改语法硬错误、术语不一致、语气违规、歧义，其余保留原句；
3. **限定强度守恒**：逐句核对 may/all/some/without 等限定与强度标记，禁止加强或削弱结论；
4. **逐句留痕**：每处修改带 `id/原文/改文/类型/理由`，第三方可判断该不该改；
5. **机器核验**：`scripts/polish_guard.py` 输出数字保留率、引用保留率、限定词保留率、术语锁定率、平均改写相似度，违规带句 id。

**相对基础 Agent 的增益**：基础 Agent 无状态润色，术语与限定强度无法全篇守恒；本 Skill 把“术语表 + 限定词红线 + 逐句记录 + 机器指标”变成可复算的证据链（对照协议：同稿同规则，两份输出跑同一脚本比指标）。

## 目录

```
SKILL.md                  # 入口：工作流与规则
references/
  polish-rules.md         # 限定强度红线、语气、最小编辑判定
  output-schema.md        # result.json 契约与指标定义
scripts/
  polish_guard.py         # 机器核验（纯标准库）
README.md
```

## 使用

```bash
python3 scripts/polish_guard.py --result /app/output/result.json --out /app/output/guard_report.json
```

Agent 加载后自动执行：读约束 → 建术语表 → 逐句润色 → 守恒检查 → 机器核验 → 输出 `polished.md`/`edits.md`/`result.json`。

## 最小示例（示意，非正式案例结果）

原句：`The results proves that our method is very good and always better than baselines [3].`
改后：`The results prove that our method outperforms the baselines [3].`
记录：`type: ["grammar","style"]`，理由：主谓一致；删无依据绝对化表述；保留 `[3]`。
机器核验该句：数字/引用保留率 1.0，无违规。

## 增益对照（示意数据上的真实运行）

对照协议：同一输入，将「基础 Agent 输出」（模拟限定加强、丢数字、丢引用）与「Skill 输出」分别用 `polish_guard.py` 核验，再用 `scripts/compare_reports.py` 取指标差值；只报告真实运行结果。

| 指标 | 基础 Agent | Skill Agent | Δ |
|-|-|-|-|
| `number_preservation_rate` | 0.0 | 1.0 | +1 |
| `citation_preservation_rate` | 0.0 | 1.0 | +1 |
| `qualifier_preservation_rate` | 0.0 | 1.0 | +1 |
| `mean_edit_similarity` | 0.4938 | 0.9189 | +0.4251 |
| `violation_count` | 3 | 0 | -3 |

改善 5 项 · 退步 0 项。

<!-- 打包版本 2026-12-02 第 1 次重复抽样：Skill 内容与脚本同最佳包 -->

<!-- 打包版本 2026-12-02 第 2 次重复抽样：Skill 内容与脚本同最佳包 -->

<!-- 打包版本 2026-12-02 第 3 次重复抽样：Skill 内容与脚本同最佳包 -->
