#!/usr/bin/env python3
"""模板适配核验：slide→layout 继承、全册格式报告、图片等比与导出件页数。
用法：python3 scripts/ppt_check.py --result /app/output/result.json [--outdir /app/output]
直接解析 OOXML；图片原始尺寸使用 Pillow（不可用时明确跳过比例检查）。"""
import argparse, json, os, posixpath, re, sys, zipfile
import xml.etree.ElementTree as ET

A = "http://schemas.openxmlformats.org/drawingml/2006/main"
P = "http://schemas.openxmlformats.org/presentationml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--result", default="/app/output/result.json")
    ap.add_argument("--outdir", default="/app/output")
    ap.add_argument("--pptx", default=None)
    a = ap.parse_args()
    try:
        r = json.load(open(a.result, encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError) as e:
        print(json.dumps({"error": str(e)}, ensure_ascii=False)); sys.exit(2)
    v, m, info = [], {}, []
    artifacts = r.get("artifacts", {})
    resolve = lambda p: p if os.path.isabs(p) else os.path.join(a.outdir, p)
    pptx = a.pptx or r.get("pptx") or artifacts.get("pptx")
    if not pptx or not os.path.exists(resolve(pptx)):
        v.append("可编辑 pptx 缺失")
        print(json.dumps({"violations": v}, ensure_ascii=False, indent=2)); sys.exit(1)
    try:
        from PIL import Image
    except ImportError:
        Image = None
        info.append("Pillow 不可用：跳过图片比例复算")
    z = zipfile.ZipFile(resolve(pptx))
    names = set(z.namelist())
    slide_names = sorted((n for n in names if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)),
                         key=lambda n: int(re.search(r"slide(\d+)\.xml", n).group(1)))
    m["slides"] = len(slide_names)
    layouts_seen = []
    for idx, s in enumerate(slide_names, 1):
        root = ET.fromstring(z.read(s))
        rel_name = f"ppt/slides/_rels/{os.path.basename(s)}.rels"
        rels = {}
        layout = None
        if rel_name in names:
            for rel in ET.fromstring(z.read(rel_name)):
                rels[rel.get("Id")] = rel.get("Target")
                if rel.get("Type", "").endswith("/slideLayout"):
                    layout = rel.get("Target")
        if not layout:
            v.append(f"第{idx}页缺 slide→layout 继承关系")
        else:
            part = posixpath.normpath(posixpath.join("ppt/slides", layout))
            if part not in names:
                v.append(f"第{idx}页 layout 目标不存在：{part}")
            layouts_seen.append(os.path.basename(part))
        sizes = [int(x.get("sz")) / 100 for x in root.iter(f"{{{A}}}rPr") if x.get("sz")]
        if sizes and min(sizes) < 10:
            v.append(f"第{idx}页存在 <10pt 字号")
        for pic in root.iter(f"{{{P}}}pic"):
            blip = next(pic.iter(f"{{{A}}}blip"), None)
            ext = next((x for x in pic.iter(f"{{{A}}}ext") if x.get("cx") and x.get("cy")), None)
            if blip is None or ext is None or Image is None:
                continue
            target = rels.get(blip.get(f"{{{R}}}embed"))
            if not target:
                continue
            media = posixpath.normpath(posixpath.join("ppt/slides", target))
            if media not in names:
                continue
            import io
            try:
                im = Image.open(io.BytesIO(z.read(media)))
                original_ratio = im.width / im.height
                shape_ratio = int(ext.get("cx")) / int(ext.get("cy"))
                if abs(shape_ratio / original_ratio - 1) > 0.02:
                    v.append(f"第{idx}页图片 {os.path.basename(media)} 被拉伸：原比例 {original_ratio:.3f}，页面 {shape_ratio:.3f}")
            except Exception:
                info.append(f"第{idx}页图片尺寸无法读取：{media}")
    notes = [n for n in names if re.fullmatch(r"ppt/notesSlides/notesSlide\d+\.xml", n)]
    if len(notes) < len(slide_names):
        v.append(f"备注页数 {len(notes)} < 幻灯片页数 {len(slide_names)}")

    tokens_path = r.get("design_tokens") or artifacts.get("design_tokens") or "design_tokens.json"
    try:
        tokens = json.load(open(resolve(tokens_path), encoding="utf-8"))
        raw_layouts = tokens.get("layouts") or []
        allowed = {os.path.basename(str(x.get("part") or x.get("path") or x.get("name"))) if isinstance(x, dict) else os.path.basename(str(x))
                   for x in raw_layouts}
        if allowed:
            for i, layout in enumerate(layouts_seen, 1):
                if layout not in allowed:
                    v.append(f"第{i}页使用非模板记录的 layout：{layout}")
        m["template_layouts"] = len(allowed)
    except (FileNotFoundError, json.JSONDecodeError):
        v.append("缺可读的 design_tokens.json")

    report_path = r.get("format_report") or artifacts.get("format_report") or "format_report.json"
    try:
        report = json.load(open(resolve(report_path), encoding="utf-8"))
        rp = report.get("pages") or report.get("slides") or []
        if isinstance(rp, dict):
            rp = list(rp.values())
        if len(rp) != len(slide_names):
            v.append(f"format_report 页数 {len(rp)} 与 pptx 页数 {len(slide_names)} 不一致")
        for i, page in enumerate(rp, 1):
            if not page.get("layout"):
                v.append(f"format_report 第{i}页缺 layout")
            if not (page.get("fonts") or page.get("font") or page.get("theme_font")):
                v.append(f"format_report 第{i}页缺字体记录")
            if not (page.get("page_type") or page.get("role")):
                v.append(f"format_report 第{i}页缺页类型")
        m["format_report_pages"] = len(rp)
    except (FileNotFoundError, json.JSONDecodeError):
        v.append("缺可读的 format_report.json")

    export = r.get("export") or r.get("pdf") or artifacts.get("pdf")
    if not export:
        v.append("缺导出件记录")
    elif not os.path.exists(resolve(export)):
        v.append(f"导出件不存在：{export}")
    elif str(export).lower().endswith(".pdf"):
        data = open(resolve(export), "rb").read()
        count = len(re.findall(rb"/Type\s*/Page\b", data))
        if count and count != len(slide_names):
            v.append(f"导出 PDF 页数 {count} 与 pptx 页数 {len(slide_names)} 不一致")
        elif not count:
            info.append("PDF 页数无法由文本标记复算")
    m["violation_count"] = len(v)
    print(json.dumps({"metrics": m, "info": info, "violations": v[:20]}, ensure_ascii=False, indent=2))
    sys.exit(0 if not v else 1)


if __name__ == "__main__":
    main()
