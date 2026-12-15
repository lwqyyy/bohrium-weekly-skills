#!/usr/bin/env python3
"""模板适配核验：slide→layout 继承、全册格式报告、图片等比与导出件页数。
用法：python3 scripts/ppt_check.py --result /app/output/result.json [--outdir /app/output]
直接解析 OOXML；图片原始尺寸使用 Pillow（不可用时明确跳过比例检查）。"""
import argparse, hashlib, json, os, posixpath, re, subprocess, sys, zipfile
import xml.etree.ElementTree as ET

A = "http://schemas.openxmlformats.org/drawingml/2006/main"
P = "http://schemas.openxmlformats.org/presentationml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def package_parts(path):
    z = zipfile.ZipFile(path)
    patterns = (r"ppt/slideMasters/[^/]+\.xml", r"ppt/slideLayouts/[^/]+\.xml", r"ppt/theme/[^/]+\.xml")
    return {name: hashlib.sha256(z.read(name)).hexdigest() for name in z.namelist()
            if any(re.fullmatch(pattern, name) for pattern in patterns)}


def pdf_pages(path):
    return subprocess.check_output(["pdftotext", "-layout", str(path), "-"]).decode("utf-8").rstrip("\f").split("\f")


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
    complete = r.get("case_status") == "complete" or r.get("status") == "complete"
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
    slide_texts = []
    for idx, s in enumerate(slide_names, 1):
        root = ET.fromstring(z.read(s))
        slide_texts.append(" ".join(t.text or "" for t in root.iter(f"{{{A}}}t")))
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

    plan_path = r.get("adapt_plan") or artifacts.get("adapt_plan") or "adapt_plan.json"
    try:
        plan = json.load(open(resolve(plan_path), encoding="utf-8"))
        template = plan.get("template")
        if template and os.path.exists(template):
            before_parts = package_parts(template); after_parts = package_parts(resolve(pptx))
            for part, digest in before_parts.items():
                if after_parts.get(part) != digest:
                    v.append(f"模板核心 part 被改变或缺失：{part}")
        else:
            v.append("adapt_plan 的源模板不可读")
        planned = plan.get("slides") or plan.get("pages") or []
        if len(planned) != len(slide_names):
            v.append("adapt_plan 页数与 pptx 不一致")
        for i, page in enumerate(planned, 1):
            if i <= len(layouts_seen) and page.get("layout_part") and layouts_seen[i - 1] != page["layout_part"]:
                v.append(f"第{i}页未使用计划版式：{layouts_seen[i - 1]} != {page['layout_part']}")
            if i <= len(slide_texts):
                for value in page.get("expected_values") or []:
                    if str(value) not in slide_texts[i - 1]:
                        v.append(f"第{i}页缺关键值：{value}")
    except (FileNotFoundError, json.JSONDecodeError) as exc:
        v.append(f"缺可读的 adapt_plan.json：{exc}")

    report_path = r.get("format_report") or artifacts.get("format_report") or "format_report.json"
    try:
        report = json.load(open(resolve(report_path), encoding="utf-8"))
        actual_pptx_hash = hashlib.sha256(open(resolve(pptx), "rb").read()).hexdigest()
        if report.get("output_sha256") != actual_pptx_hash:
            v.append("format_report 与当前 pptx 哈希不一致")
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

    render_path = r.get("render_audit") or artifacts.get("render_audit") or "render_audit.json"
    try:
        render_report = json.load(open(resolve(render_path), encoding="utf-8"))
        if complete and render_report.get("status") != "verified":
            v.append(f"complete 但渲染状态为 {render_report.get('status')}")
        if render_report.get("missing_text"):
            v.append("渲染回读存在缺失文本")
    except (FileNotFoundError, json.JSONDecodeError):
        v.append("缺可读的 render_audit.json")
    export = r.get("export") or r.get("pdf") or artifacts.get("pdf")
    if complete and not export:
        v.append("complete 但缺导出件")
    elif export and not os.path.exists(resolve(export)):
        v.append(f"导出件不存在：{export}")
    elif export and str(export).lower().endswith(".pdf"):
        try:
            count = len(pdf_pages(resolve(export)))
            if count != len(slide_names):
                v.append(f"导出 PDF 页数 {count} 与 pptx 页数 {len(slide_names)} 不一致")
        except Exception as exc:
            v.append(f"PDF 不可读：{exc}")
    m["violation_count"] = len(v)
    print(json.dumps({"metrics": m, "info": info, "violations": v[:20]}, ensure_ascii=False, indent=2))
    sys.exit(0 if not v else 1)


if __name__ == "__main__":
    main()
