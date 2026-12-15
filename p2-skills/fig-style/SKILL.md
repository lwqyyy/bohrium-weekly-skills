---
name: figure-series-style-consistency
description: 科研绘图 G01 系列图素材与风格统一：可编辑 SVG 采用确定性样式层与素材放置，栅格或新增视觉才调用生图模型；用一份配置复用对象画法、图标、配色、字体和素材映射，并独立核验科学文字、节点、连接、方向、素材数量和真实 SVG/PNG。Use when unifying scientific figure series while preserving exact content and editable structure.
---

# G01 系列图素材与风格统一（按输入路由 · 结构保真 · XML 独立核验）

**Quick start (EN)**: read `/input/case.json` + `task.md` → inspect all inputs → freeze one `series_config.json` → run `svg_style.py` for editable SVGs; use image generation only for raster/new visual content → deliver real SVG + PNG → run `series_check.py` and visually inspect every figure → `finalize.py`.

## 1. 原则与路径选择

- 科学内容以案例输入为准；参考图只提供风格，不自行创造、增删或改写科学内容。
- **可编辑 SVG 优先确定性编辑**：只改白名单视觉属性，不为统一样式调用生图模型重画。
- **栅格图或确需新增视觉**才使用生图/图像编辑；输入必须包括原图、参考图和指定素材。最终仍需真实可编辑 SVG 与 PNG，不能把栅格图改扩展名冒充 SVG。
- 无法构建或验证可编辑结构时标 `partial/failed`，不伪造完成。

## 2. 一份可复用配置

默认 `series_config.json`（案例另有要求时从其要求）：

- `assets`：稳定 `asset_id`、真实文件路径、可选 SHA-256、允许目标图及预期总数量；
- `style.rules`：简单选择器到视觉属性的映射；`style.allowed` 固定字体、配色、线宽等许可集；
- `figures`：每图 `id / source / output / preview / operation / placements`；
- `preserve`：精确文字、数字、单位、科学关系、横竖方向以及需要的节点/连接数量。

新增或替换图作为 `figures` 的新项，继续复用同一 assets 和 style，不另建一套样式。

## 3. 执行流程

1. **读契约并看图**：提取 `output_contract`、文件名、图稿数量、素材要求、保留区域和 SVG/PNG 要求；实际查看每张参考图、原图与素材，不按文件名猜测。
2. **冻结配置**：记录源文件、输出、操作类型、对象/素材数量和保留结构。样式只能使用 `fill/stroke/stroke-width/font-family/font-size/class/marker-*/透明度/线帽/线连接/虚线` 等白名单属性。
3. **确定性处理已有 SVG**：

   ```bash
   python scripts/svg_style.py --config /app/work/series_config.json --outdir /app/output
   ```

   运行器只修改白名单样式并按 `placements` 放置已声明素材；`d/viewBox/transform/x/y` 等结构项不得放入样式规则。
4. **栅格或新增图**：调用生图工具时，提示词逐项写明科学内容、指定素材及数量、完整样式规则、精确文字、节点与连接数量、横竖方向和非目标区域。不得只写“遵循配置文件”。生成后建立带真实文本/矢量结构的可编辑 SVG；做不到则说明限制。
5. **真实导出**：按契约保存 SVG 与 PNG 预览；PNG 必须有真实文件头和尺寸，不能用重命名代替转换。
6. **独立核验**：

   ```bash
   python scripts/series_check.py --result /app/output/result.json --outdir /app/output \
     --config /app/work/series_config.json
   ```

   检查器比较源/目标 XML 的 `text/tspan`、节点、路径、连接、几何、`viewBox` 和非样式属性，核验方向、素材数量、样式许可集及 PNG。新增图用 `preserve` 与 `data-role="node|connector"` 核验明确声明的数量。
7. **逐图视觉检查并交付**：查看实际 PNG，检查文字可读、素材未缺、方向未换、连接无遮挡和跨图一致性。机器通过不代替看图。按契约写 `result.json`，运行 `finalize.py`。

## 4. 完成判据

只有全部满足才标 `case_status=complete`：

1. 图稿数量、文件名和契约字段齐全，SVG 可编辑、PNG 真实；
2. 指定对象和素材数量逐图及全系列正确；
3. 画法、图标、配色和字体跨图一致且属于许可集；
4. 精确文字、数字、单位、节点、连接、几何和横竖方向完整保真；
5. `series_check.py` 零违规，逐图视觉检查完成，新增图可复用同一配置。

缺素材、对象含义不明或可编辑结构无法验证时写 `missing_information` 并标 `partial/failed`。预算将尽时保存已生成图稿、配置和核验报告。

## 5. 失败处理

| 症状 | 动作 |
|-|-|
| 为改颜色重画整张 SVG | 回源文件，用 `svg_style.py` 仅改样式层 |
| 科学文字/节点/连接被改 | 恢复原结构，只修复获批视觉属性 |
| 素材少放、多放或错图 | 修正 placements 后重新生成并复核数量 |
| 栅格扩展名冒充 SVG | 建立真实 SVG 结构，否则标 partial |
| 机器通过但文字/连接遮挡 | 修视觉布局中获批部分并重新导出、复看 |
| 无可用生图工具 | 可编辑 SVG 继续确定性处理；其余如实报限制 |

## 6. 预算

64 请求 / 900 秒 / 16384 tokens。每案例目标 ≤13 次：读输入与看图 3 → 配置 1 → 确定性编辑/生图 4 → XML 核验 1 → 逐图视觉检查 2 → 收尾 1。图像通过工具引用和查看，不粘贴 base64。

## 7. 自测（合成接口，不是正式案例结果）

`python scripts/series_check.py --self-test` 验证：样式层编辑与新增图配置复用通过；科学文字、viewBox/方向、节点结构和素材数量被篡改时分别拒绝。
