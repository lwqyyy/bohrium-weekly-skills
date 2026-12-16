---
name: academic-slide-editing
description: 学术 PPT 生成与编辑：从真实模板生成整册，或对起始稿做对象级局部编辑；证据引用回查源文件物理页，跨 run 修改保留格式，非目标页用语义与真实像素 diff 保护，多轮版本不可覆盖，逐页渲染复看后才可 complete。Use when generating evidence-bound academic decks or making surgical PowerPoint edits with source verification, immutable revisions and rendered visual QA.
---

# 学术 PPT 生成与编辑（真实证据 · 格式安全 · 不可变版本 · 渲染验收）

**Quick start (EN)**: read `/input/case.json` + `task.md` → choose `mode=build` or `edit` → freeze `edit_plan.json` with sources, evidence records and page gold → run `slide_edit.py` → inspect actual rendered pages → set `visual_review.status=passed` and `case_status=complete` only after review → run `ppt_check.py` + `finalize.py`.

## 1. 共同证据结构

`edit_plan.json` 声明 `sources={证据源ID:文件路径}` 与 `evidence={证据ID:记录}`。每条记录含：

- `src / page / loc / quote`：真实文件、物理页、章节/图表/表格位置和逐字短句；
- `values`：原值字符串，或带 `raw/unit/group/condition` 的对象；
- `source_sha256`：可选声明，运行器始终计算实际哈希；
- `asset_sha256`：图像证据的实际资产哈希。

页面通过 `evidence:[证据ID]` 绑定证据。事实、图像和表格操作中的 `evidence_ref` 必须能解析到这些记录；quote、值或源页不符即失败。数字、百分比、科学计数和 Fig./Table/Eq. 引用改变时，另需 `allow_fact_change=true`。不按印象取整，不使用占位图。

## 2. 整册新建 `mode=build`

`baseline` 指向真实模板，`pages` 逐页声明 `title / claim / role / layout或layout_name / bullets或fill / notes / evidence / seconds / images / expected_values`。运行器：

- 用真实母版和版式添加页面，填充可编辑标题、正文和备注；
- 按 `count / required_roles / budget_seconds` 检查页数、主线角色和时长；
- 插入图像时保持比例，核对 `evidence_ref` 与图片哈希；
- 默认移除模板示例页，`keep_baseline_slides=true` 时才保留；
- 保留模板 slideMasters、slideLayouts 和 theme 核心部件。

新建页备注必须提供讲解和转场，不得仅复述 claim。标题/主张不能为空或重复。

## 3. 局部编辑 `mode=edit`

`baseline` 指向真实起始稿，`target_slides` 明确允许修改的页。操作落到非目标页直接拒绝。支持：

- `replace_substring`：优先保留 run/段落格式；跨 run 时保留前缀、后缀所在 run 的格式，无法安全映射则失败；
- `replace_shape_text`：替换整个对象文本并继承首个段落/run 的格式；
- `replace_table_cell`：编辑原生表格单元格，需 `row/column`；
- `move_resize_shape`：按英寸设置或调整位置尺寸；
- `replace_image / insert_image`：核对真实图片和来源证据；
- `update_notes`：更新备注并保护事实 token。

对象用 `shape_id / placeholder_idx / shape_name / 唯一原文` 定位；匹配不唯一即失败。不得直接修改 `/input` 原文件。SmartArt、任意复杂原生图表数据重写和无法确认格式的组合对象不在已验证接口内，须明确限制。

## 4. 不可变版本与回退

首次保存 `versions/v000.pptx` 基线，之后每轮生成新的 `versions/vNNN.pptx`，并更新交付别名。`history.json` 记录每轮基线、输出、操作数和哈希；旧版本不得覆盖。回退用 `rollback_to` 指向某个不可变版本并创建新版本，不能改写历史。`rollback_manifest.json` 给出当前版本和完整回退链。

## 5. 语义与真实渲染验收

```bash
python scripts/slide_edit.py --plan /app/work/edit_plan.json --outdir /app/output
python scripts/ppt_check.py --result /app/output/result.json --outdir /app/output
```

编辑模式逐页比较文本、几何、备注、字号/字体、图片、图表部件和版式关系；非目标页语义变化直接失败。LibreOffice/soffice 分别渲染基线和输出 PDF，pdftoppm 生成逐页 PNG，独立检查器用 Pillow 重算非目标页像素差，核对预览哈希、差异位置和比例。新建模式执行真实导出和逐页预览，不伪造“与基线相同”的结论。

技术通过后仍为 `case_status=partial / visual_review=pending`。实际查看所有目标页和其余页面，确认字体、裁切、溢出、遮挡、图像比例和母版继承后，才写 `visual_review.status=passed` 与 `case_status=complete`。无真实渲染器时只能 partial。

## 6. Validation

1. 契约字段、页数、页序、文件名与主线角色符合任务；
2. 每页证据引用可解析，quote/值/源页与哈希一致；
3. 目标页 expected values 和备注回读通过；
4. 跨 run 与整对象文本替换保留适用的字符格式；
5. 非目标页文本、几何、备注、格式、图片、图表和版式不变；
6. 模板核心部件与输入原稿保持；
7. 真实 PDF/逐页 PNG 完整，独立像素复核通过；
8. 不可变版本、回退、编辑日志与视觉复看记录齐全。

## 7. 预算与自测

64 请求 / 900 秒 / 16384 tokens。每案例目标 ≤13 次：读输入 2 → 证据与计划 2 → 构建/编辑 3 → 语义及像素复核 2 → 逐页复看 2 → 契约收尾 2。早期保存可打开版本，图像通过工具查看。

`python scripts/slide_edit.py --self-test` 用合成材料验证模板新建、证据化数字修改、跨 run 格式、原生表格、图像哈希、非目标几何/备注/格式篡改拦截、多轮不可变回退和视觉门控。合成测试不冒充平台正式案例结果。
