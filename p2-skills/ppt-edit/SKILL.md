---
name: academic-slide-editing
description: 学术 PPT 生成与编辑：区分整册新建与局部编辑，按形状/占位符精确修改目标页，数字与图表绑定论文证据，用语义 diff 验证非目标页零改动，保存可回退版本并做真实渲染检查。Use when generating academic decks or making surgical slide edits with object-level targeting, source-bound values, non-target semantic diffs, version rollback and rendered-export QA.
---

# 学术 PPT 生成与编辑（声明式局部编辑 · 事实保护 · 语义+像素双 diff）

**Quick start (EN)**: read `/input/case.json` + `task.md` → choose build or surgical-edit mode → freeze `edit_plan.json` with target pages, operations and evidence → run `slide_edit.py` on a copied baseline → inspect semantic and real rendered diffs → run `ppt_check.py` + `finalize.py`.

## 1. 两种模式

- **新建**：从论文、数据表和模板生成整册，围绕主线组织页序；
- **局部编辑**：复制真实起始稿为工作版本，只改任务指定页面，绝不直接修改 `/input` 原文件。

数字、图表、图注和引用编号必须与论文/数据表一致，不按印象取整，不使用占位图。

## 2. Workflow

1. **读契约**：确认 `output_contract`、页数/页序、编辑范围、模板、备注和导出要求。新建模式仍按主线与页级金标准生成整册。
2. **冻结 `edit_plan.json`**：局部编辑必须声明 `baseline / target_slides / pages / operations`；每页记录 expected values 和证据。任何操作落到非目标页都直接拒绝。
3. **声明式对象定位**：每项操作使用 `shape_id`、`placeholder_idx`、`shape_name` 或唯一原文匹配；支持 `replace_substring / replace_shape_text / move_resize_shape / replace_image / insert_image / update_notes`。匹配不唯一时失败，不猜测对象。
4. **受保护事实**：数字、百分比和 Fig./Table/Eq. 引用发生变化时，操作必须显式 `allow_fact_change=true` 且有 `evidence_ref`；普通润色不得顺带改变这些 token。图像替换/插入也必须给出来源证据。
5. **实际执行**：`python scripts/slide_edit.py --plan /app/work/edit_plan.json --outdir /app/output`。运行器复制起始稿为 `v0.pptx`，优先子串替换以保留 run/段落格式，保存交付版、edit_log、semantic_diff、visual_diff 和 rollback_manifest，绝不直接改 `/input`。
6. **目标页回读**：从交付 pptx 检查 expected values、备注和图表来源；目标页未达金标准时失败。
7. **非目标页双重 diff**：先比较文本、图片内容哈希和版式关系；再用真实 LibreOffice/soffice 分别导出编辑前后 PDF，以相同参数渲染 PNG 并做逐页像素 diff。抗锯齿容差默认 0.1%，非目标页超过阈值即失败。无真实工具时标 `visual_diff_unverified` 且只能 partial。
8. **独立复核与交付**：逐页查看目标页和必要预览；`ppt_check.py` 再查操作证据、语义/像素 diff、实际文件哈希和导出件。重新执行同一 plan 应得到语义一致的交付版；`finalize.py` 收尾。

## 3. 状态语义与证据

`case_status=complete` 仅当 目标页全部达到金标准、非目标页语义 diff 与真实像素 diff 均通过、备注与导出件齐全、版本可回退。论文缺图、位图无法取数、模板槽位不足、字体缺失、页数超限或导出失败时，写明影响与未完成项，不编造内容。每处修改的 evidence 取源材料逐字句。

## 4. Validation（至少 8 项）

1. 契约字段、页数、页序和文件名符合要求（finalize.py）；
2. 编辑范围与案例一致，未直接修改输入原稿；
3. 目标页关键数字、图注和引用回读通过（ppt_check.py）；
4. 非目标页文本、图片和版式语义 hash 不变；
5. 图表真实、比例不变形且与数据对应；
6. 备注、模板风格和导出件齐全，无 <10pt 字号或明显过密；
7. 真实渲染逐页检查；complete 时非目标页像素 diff 必须通过，未验证只能 partial；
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

## 7. 最小调用与自测（合成样例，非正式案例结果）

```bash
python scripts/slide_edit.py --plan /app/work/edit_plan.json --outdir /app/output
python scripts/slide_edit.py --self-test
```

依赖 `python-pptx`；真实视觉 diff 另需 LibreOffice/soffice、pdftoppm 和 Pillow。自测验证：证据齐全时仅第 2 页由 82% 改为 79%，第 1、3 页语义和像素均不变；无证据改数字、对象匹配不唯一、手工改动非目标页均被拒绝。
