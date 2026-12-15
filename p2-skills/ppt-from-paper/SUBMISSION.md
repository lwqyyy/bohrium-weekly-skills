# 论文转学术 PPT

## 好任务
论文转学术 PPT 的难点不是生成幻灯片，而是保持主线、图表归属、数字和引用准确，并在目标模板中交付可编辑、可汇报的文件。本 Skill 面向这一过程，不编造论文结果或替代图表。

## 好作品
SKILL.md 以一份 slide_plan.json 驱动完整流程。新增 scripts/deck.py 提供 inspect、extract、build、render：读取真实模板版式和占位符，按论文物理页抽取文本，生成可编辑 pptx、备注和证据引用，并调用实际 LibreOffice/soffice 导出 PDF。构建前逐条回查 quote 和关键值所在论文页，构建后回读页面文本与备注；伪造证据、缺关键值或备注复述 claim 均失败。scripts/ppt_check.py 独立复核证据、OOXML 页数、pptx 哈希、PDF 页数和渲染状态；无转换器时只能标 render_unverified + partial，finalize.py 对照契约。

## 好效果
本地用两页合成论文文本和真实 PPT 模板完成六项验收：两页可编辑 pptx 构建及原页证据通过；LibreOffice 24.2.7.2 实际导出两页 PDF，页数与逐页文本回读一致；独立检查通过；伪造 quote、页面缺 82% 关键值、备注仅复述 claim 分别被拒绝。结果页已渲染为 PNG 并实际查看，标题、82% 和项目符号正常，无明显裁切或重叠。尚未在平台正式案例上验证该版本。自动检查不能替代对科学归属和全部页面视觉质量的判断。
