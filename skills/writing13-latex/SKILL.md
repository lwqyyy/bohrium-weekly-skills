---
name: latex-build-fix
description: LaTeX 写作与编译：在指定模板下产出可编译源码，先静态核查再编译、按错误分类定位根因，核验交叉引用与文献键，并记录可重复构建所需的发行版、宏包、命令与轮次。用于交付结构清楚、可维护、可复现构建的 .tex 成果。Use when producing compilable LaTeX with static checks and reproducible build records.
---

# LaTeX 写作与编译（编译得通 · 交得可用 · 复现得了）

**Quick start (EN)**: read `/input/case.json` + `task.md` → write real `.tex`/`.bib` files under `/app/output/` → `python3 scripts/latex_check.py --tex-dir /app/output` → compile → assemble a compact `result.json` → `python3 scripts/finalize.py`.

## 1. 用途与目标

LaTeX 源码写作、模板迁移与编译修复。针对四类高频失败：级联报错只修表面、`\ref`/`\cite` 断链、交付无法编译的片段、构建不可复现。

## 2. 输出经济学（先读，决定成败）

执行预算 64 次模型请求 / 900 秒 / 单次 16384 tokens（含推理）。三案例分摊后每案约 20 次请求，而一次长生成约 30–60 秒——**调用次数与墙钟比 token 更早耗尽**。

**两条铁律**：

1. **单一事实源**：论文内容只存在于 `/app/output/` 下的真实 `.tex`/`.bib` 文件中。**不要把 .tex 全文复制进 result.json**；result.json 只放契约字段、产物路径、构建记录与核验指标。
2. **不重读、不重写**：写完的文件不要整文件读回；局部修改用精确替换，不整文件重写。

**调用预算表（每案例 ≤12 次）**：

| 步骤 | 次数 |
|-|-|
| 读 case.json / task.md / 模板与素材 | 2 |
| 写出 .tex 骨架（可编译的最小完整文档） | 1 |
| 静态核查 `latex_check.py --tex-dir` | 1 |
| 首次编译 | 1 |
| 分类修复 + 复检（2–3 轮） | 3 |
| 内容补全（正文/公式/表/参考文献） | 2 |
| 最终编译 + 读取日志 | 1 |
| 组装 result.json + `finalize.py` | 1 |

## 3. 两遍法（先能编译，再求完整）

- **第一遍**：最小可编译骨架——正确文档类、宏包、标题、章节框架、占位正文、`.bib` 条目、`\label`/`\cite` 全部指向真实存在的对象；立即静态核查 + 编译一次，拿到"能编译"的基线并保存。
- **第二遍**：在能编译的基线上补全内容与格式，每补一块就复检；任何时刻磁盘上都必须保留一个可编译版本。

## 4. 静态核查与错误分类

`python3 scripts/latex_check.py --tex-dir /app/output`（也可 `--self-test` 验证脚本可用）检查：花括号配对、`\begin/\end` 配对、数学模式 `$` 配对、`\label` 唯一性、`\ref` 目标存在、`\cite` 键在 .bib 中。

| 编译报错 | 根因与修法 |
|-|-|
| `File 'X.sty' not found` | 换可用宏包或补装，不要注释掉功能 |
| `\end{X}` 无 `\begin` | 栈式配对检查，补全或删除 |
| `Missing $ inserted` | 数学模式配对，正文中的 `_`/`^` 转义 |
| `Reference 'X' undefined` | 补 `\label` 或改拼写；再多跑一遍编译 |
| `Citation 'X' undefined` | 补 .bib 条目或修键名；重跑 bibtex/biber |
| 模板必填项警告 | 按模板说明补齐，不改模板文件 |

编译轮次通常 `pdflatex → bibtex/biber → pdflatex ×2`；以模板说明为准。

## 5. 源码与交付规范

- 主文件 + 子文件结构清晰，导言区集中，宏包按需加载（hyperref 最后）；
- 禁止用 `\resizebox`/`\scalebox` 掩盖表格溢出，宽表用 `longtable`/`tabularx`；
- 公式按含义编号与引用，变量斜体、单位正体；
- 交付物是**源码**，PDF 只是验证产物；构建记录写明 TeX 发行版、引擎、关键宏包、命令序列与轮次。

## 6. 状态语义与证据（由校验决定，不由乐观决定）

两个状态**互相独立**：

- `build.status`：`success / failed`——源码能不能编译通过；
- `case_status`：`complete / incomplete / blocked / failed`——题目合同要求的事做没做完。

规则：骨架阶段一律 `incomplete`；只有**全部合同必填字段都有值、静态核验清零、编译确实通过**，才允许写 `complete`；某项确实做不到时写入 `missing_information`（如"模板要求的宏包在环境中不存在"）并把 `case_status` 记为 `blocked`。**编译通过但合同字段为空 = 自相矛盾，比承认未完成更失分。**

**证据回查**：`evidence` 中每条结论给出 `{file, quote}`，`quote` 必须是该文件（.tex / .bib / build.log）里逐字存在的一行或一段；结论中的数字（编译轮次、错误数、警告数）必须能在 quote 中找到。核验脚本会逐条回原文比对。

**合同字段根级镜像**：案例 `output_contract` 要求的字段在 result 根上再写一份，使评委按 `result["<field>"]` 即可取值；`finalize.py` 会逐项核对覆盖情况。

## 7. result.json（紧凑，不内联源码）

```json
{
  "case_id": "…", "status": "success|partial|failed",
  "case_status": "complete|incomplete|blocked|failed",
  "artifacts": {"tex": ["main.tex"], "bib": ["refs.bib"], "pdf_preview": "main.pdf", "build_log": "build.log"},
  "build": {"engine": "pdflatex", "command": "pdflatex main && bibtex main && pdflatex main ×2", "passes": 4, "texlive": "2024", "status": "success", "warnings": []},
  "evidence": [{"file": "build.log", "quote": "Output written on main.pdf (4 pages)."}],
  "missing_information": [],
  "verification": {"metrics": {"brace_balanced": true, "env_mismatches": 0, "undefined_refs": 0, "undefined_cites": 0, "duplicate_labels": 0}, "violations": []},
  "uncertainty": [], "sources": [], "change_log": []
}
```

`verification.metrics` 由脚本真实运行生成；**案例 output_contract 中的字段一律优先并在根级覆盖**（finalize.py 会列出缺失项）；`case_status` 严格按 §6 的校验规则填写。

## 8. 异常速查

缺宏包/字体→给等效替代并记录；模板类文件缺失→用 article 类兜底并写入 uncertainty；报错级联→先修第一个根因再重编译；bib 缺字段→保留可见字段、缺项标〔缺〕；超时→保存当前可编译版本与错误清单，status=partial。

## 9. 最小调用示例（示意）

正文写了 `见 \ref{fig:sem}` 但没有对应 `\label` → 静态核查报 `undefined_refs` 并给出引用名；补上 `\label` 后复检为 0，编译通过。
