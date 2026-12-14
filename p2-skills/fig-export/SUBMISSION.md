# S06 规范导出与文件检查

## 好任务
科研图导出后常出现尺寸、分辨率、颜色模式不符或文字被裁，预检报告若虚构实测值会失去意义。

## 好作品
提供可复用的 scripts/export_artwork.py，按技术要求 JSON 调用 make_figure() 导出 TIFF/PDF/EPS，并对真实文件生成 required/measured/pass 的 preflight.json。

## 好效果
本地用合成 matplotlib 图分别测试 PDF 与 CMYK/LZW TIFF 导出，物理尺寸、300 dpi、颜色模式与字体嵌入检查均实测通过；未声称在任何外部软件中验证兼容性。
