# 学术 PPT 模板与格式适配

## 好任务
把论文套进指定模板时，常见问题是母版没有真正继承、只修封面和前几页、图片被拉伸、字体或页脚不统一，以及导出 PDF 后版面变化。本 Skill 面向“论文+模板→可编辑 pptx+导出件”的完整适配过程。

## 好作品
SKILL.md 使用 scripts/template_deck.py 提供 inspect、build、audit、render。inspect 从模板生成真实 layout part、占位符几何和主题参数；build 按计划版式生成可编辑 pptx，并回读关键值；audit 从实际输出逐页生成格式报告，同时比较源模板与输出的 master/layout/theme 核心 XML 哈希；render 调用 LibreOffice/soffice 导出 PDF 并回读页数和文本。scripts/ppt_check.py 独立检查继承链、计划版式、报告与当前 pptx 的哈希绑定、图片比例、关键值和真实 PDF，finalize.py 对照契约。无渲染工具时只能标 render_unverified + partial。

## 好效果
本地用合成模板及封面、方法、结果、结论四类页面完成六项验收：正确继承、自动格式报告和真实四页 PDF 回读通过；错误计划版式、theme 篡改、2:1 图片被拉伸、结果页缺 82%、PDF 页数不符分别被拒绝。结果页已渲染查看，标题与 82% 文本正常。测试还确认备注页合法新增主题不应误报，源模板已有核心部分保持不变才是继承判据。尚未在平台正式案例上验证该版本；自动审计仍不能替代全部页面的视觉检查。
