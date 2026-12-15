---
name: academic-slide-editing
description: 学术 PPT 生成与编辑：区分整册新建与局部编辑，按形状/占位符精确修改目标页，数字与图表绑定论文证据，用语义 diff 验证非目标页零改动，保存可回退版本并做真实渲染检查。Use when generating academic decks or making surgical slide edits with object-level targeting, source-bound values, non-target semantic diffs, version rollback and rendered-export QA.
---

# 学术 PPT 生成与编辑（对象级定位 · 非目标零改动 · 版本可回退）

**Quick start (EN)**: read `/input/case.json` + `task.md` → choose build or surgical-edit mode → freeze `edit_plan.json` with page-level evidence → edit a copied working deck → compare semantic hashes against baseline → render and inspect → run `ppt_check.py` + `finalize.py`.

## 1. 两种模式

- **新建**：从论文、数据表和模板生成整册，围绕主线组织页序；
- **局部编辑**：复制真实起始稿为工作版本，只改任务指定页面，绝不直接修改 `/input` 原文件。

数字、图表、图注和引用编号必须与论文/数据表一致，不按印象取整，不使用占位图。

## 2. Workflow

1. **读契约**：确认 `output_contract`、页数/页序、编辑范围、模板、备注和导出要求。
2. **冻结 `edit_plan.json`**：记录模式、目标页、每页金标准、expected values、证据位置、图表来源、备注要求和非目标页清单。数字或引用修改必须有证据。
3. **建立基线**：局部编辑先保存 `v0.pptx`，记录每页文本、图片哈希和版式关系；新建模式记录模板与页级计划。
4. **对象级编辑**：按 `shape_id`、占位符索引、形状名称或原文匹配定位；优先子串替换以保留 run、段落和字体格式。只有确需版面调整时才移动/缩放对象，不为改一个数字重建整页。
5. **图表与备注**：插入真实图表并保持纵横比，图号与正文引用一致；备注补充讲解逻辑、条件和转场，不复述页面。
6. **逐页语义 diff**：比较 v0 与交付版每页文本、图片内容哈希和版式关系；非目标页任一项变化都视为失败。目标页回读文本，核对金标准关键值。
7. **真实渲染**：用环境可用转换器导出 PDF/PNG，逐页检查溢出、字体替换、图片裁切和模板继承；条件允许时对照编辑前后渲染。无工具时明确标“视觉检查未验证”，不伪造预览。
8. **版本与交付**：保存 v0、交付版、diff、修改日志和 rollback manifest；重新执行编辑脚本应得到同一交付版。按契约写 `result.json`，运行 `ppt_check.py` 与 `finalize.py`。

## 3. 状态语义与证据

`case_status=complete` 仅当 目标页全部达到金标准、非目标页语义 diff 为零、备注与导出件齐全、版本可回退。论文缺图、位图无法取数、模板槽位不足、字体缺失、页数超限或导出失败时，写明影响与未完成项，不编造内容。每处修改的 evidence 取源材料逐字句。

## 4. Validation（至少 8 项）

1. 契约字段、页数、页序和文件名符合要求（finalize.py）；
2. 编辑范围与案例一致，未直接修改输入原稿；
3. 目标页关键数字、图注和引用回读通过（ppt_check.py）；
4. 非目标页文本、图片和版式语义 hash 不变；
5. 图表真实、比例不变形且与数据对应；
6. 备注、模板风格和导出件齐全，无 <10pt 字号或明显过密；
7. 真实渲染逐页检查，或明确标注未验证；
8. v0、交付版、diff、日志与 rollback manifest 完整，可复跑。

## 5. Failure modes

| 症状 | 动作 |
|-|-|
| 改一页波及全册 | 从 v0 恢复，按对象级定位重做目标页 |
| 非目标页语义变化 | 撤销该页改动，恢复基线内容 |
| 数字被取整/抄错 | 回证据原表逐字复制并重新回读 |
| 占位图或假曲线 | 换真实图表；无法取得则标 missing |
| 模板槽位不足/字体缺失 | 记录限制并采用不破坏母版的替代方案 |
| 导出或渲染失败 | 保存可编辑版本，标渲染未验证/导出失败 |
| 预算将尽 | 保存当前版本、diff 与日志，status=partial |

## 6. 预算与输出经济学

64 请求 / 900 秒 / 16384 tokens。每案例目标 ≤13 次：读输入 2 → edit_plan 与基线 2 → 编辑 3 → 语义 diff 1 → 渲染检查 2 → 版本与收尾 2。先生成可打开的早期版本，再用剩余预算精修。

## 7. 最小调用示例（示意，非正式案例结果）

任务只改第 2 页产率为 79%。编辑后第 2 页回读到 79% 且证据齐全，第 1、3 页文本/图片/版式 hash 与 v0 完全一致；若第 3 页文本也被改动，`ppt_check.py` 必须报错，修正后才允许 complete。
