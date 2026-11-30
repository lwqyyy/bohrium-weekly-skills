# LaTeX 写作与编译 Skill（写作13）

先静态核查后编译 + 错误分类定位 + 引用/标签机器核验 + 可重复构建记录，交付在指定模板下可编译、可维护、可复现构建的源码。

## 要解决的失败

级联报错只修表面；`\ref`/`\cite` 断链；交付无法编译的片段；不记录构建环境导致无法复现。

## 方法

1. **先静态核查**：`scripts/latex_check.py` 在编译前检查括号/环境/数学模式配对、标签唯一性、`\ref`/`\cite` 键存在性，硬伤清零再编译；
2. **错误分类定位**：六类错误（缺宏包/环境不配对/数学模式/未定义引用/未定义文献/模板必填项）定位到文件+行号+根因，逐轮收敛；
3. **可重复构建**：记录引擎、命令序列、轮次、TeX Live 版本与关键宏包。

## 使用

```bash
python3 scripts/latex_check.py --result /app/output/result.json
```

## 最小示例（示意）

正文 `见 \ref{fig:sem}` 但无 `\label{fig:sem}` → 脚本报 `undefined_refs` 并给出引用名；补 `\label` 后复检为 0。（此为示意，非正式案例结果。）

## 增益对照（示意数据上的真实运行）

对照协议：同一工程，将「基础 Agent 输出」（模拟环境不配对、ref/cite 断链）与「Skill 输出」分别用 `latex_check.py` 核验，再用 `scripts/compare_reports.py` 取指标差值。

| 指标 | 基础 Agent | Skill Agent | Δ |
|-|-|-|-|
| `env_mismatches` | 3 | 0 | -3 |
| `undefined_refs` | 1 | 0 | -1 |
| `undefined_cites` | 1 | 0 | -1 |
| `violation_count` | 5 | 0 | -5 |

改善 4 项 · 退步 0 项。
