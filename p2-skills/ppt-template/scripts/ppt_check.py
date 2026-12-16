#!/usr/bin/env python3
"""Independent source/OOXML/format/render verification for template adaptation.
python ppt_check.py --result /app/output/result.json --outdir /app/output
"""
import argparse, hashlib, io, json, os, posixpath, re, subprocess, sys, unicodedata, zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

A = "http://schemas.openxmlformats.org/drawingml/2006/main"
P = "http://schemas.openxmlformats.org/presentationml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def sha256(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def sha256_bytes(data): return hashlib.sha256(data).hexdigest()
def norm(text): return re.sub(r"\s+", "", unicodedata.normalize("NFKC", str(text or ""))).replace("−", "-")
def value_text(value):
    if isinstance(value, dict): return str(value.get("raw") or value.get("text") or value.get("value") or "")
    return str(value)
def source_pages(path):
    if str(path).lower().endswith(".pdf"):
        return subprocess.check_output(["pdftotext", "-layout", str(path), "-"]).decode("utf-8").rstrip("\f").split("\f")
    return Path(path).read_text(encoding="utf-8-sig").split("\f")
def evidence_map(plan):
    raw = plan.get("evidence") or {}
    return {str(e.get("id") or e.get("evidence_id")): e for e in raw} if isinstance(raw, list) else raw
def page_refs(page):
    refs = page.get("evidence") or page.get("evidence_refs") or []
    return [refs] if isinstance(refs, str) else list(refs)
def template_parts(path):
    with zipfile.ZipFile(path) as z:
        pats = (r"ppt/slideMasters/[^/]+\.xml", r"ppt/slideLayouts/[^/]+\.xml", r"ppt/theme/[^/]+\.xml")
        return {n: sha256_bytes(z.read(n)) for n in z.namelist() if any(re.fullmatch(p, n) for p in pats)}


def pptx_data(path):
    with zipfile.ZipFile(path) as z:
        names = set(z.namelist()); slides = []
        slide_names = sorted((n for n in names if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)), key=lambda n: int(re.search(r"slide(\d+)\.xml", n).group(1)))
        for name in slide_names:
            root = ET.fromstring(z.read(name)); text = " ".join(t.text or "" for t in root.iter(f"{{{A}}}t"))
            rel_name = f"ppt/slides/_rels/{os.path.basename(name)}.rels"; rels = {}; layout = None; notes = None
            if rel_name in names:
                for rel in ET.fromstring(z.read(rel_name)):
                    full = posixpath.normpath(posixpath.join("ppt/slides", rel.get("Target", "")))
                    rels[rel.get("Id")] = (rel.get("Target"), full)
                    if rel.get("Type", "").endswith("/slideLayout"): layout = full
                    if rel.get("Type", "").endswith("/notesSlide"): notes = full
            notes_text = ""
            if notes in names:
                notes_text = " ".join(t.text or "" for t in ET.fromstring(z.read(notes)).iter(f"{{{A}}}t"))
            sizes = [int(x.get("sz")) / 100 for x in root.iter(f"{{{A}}}rPr") if x.get("sz")]
            images = []
            for pic in root.iter(f"{{{P}}}pic"):
                blip = next(pic.iter(f"{{{A}}}blip"), None); ext = next((x for x in pic.iter(f"{{{A}}}ext") if x.get("cx") and x.get("cy")), None)
                if blip is None or ext is None: continue
                target = rels.get(blip.get(f"{{{R}}}embed"), (None, None))[1]
                if target not in names: continue
                data = z.read(target)
                images.append({"part": target, "sha256": sha256_bytes(data), "data": data,
                               "shown_ratio": int(ext.get("cx")) / int(ext.get("cy"))})
            slides.append({"text": text, "layout": os.path.basename(layout or ""), "layout_part": layout,
                           "notes": notes_text, "min_font": min(sizes) if sizes else None, "images": images})
        return slides


def validate_sources(plan, v):
    sources = plan.get("sources") or {}; records = evidence_map(plan); cache = {}
    for eid, record in records.items():
        src, page = record.get("src"), record.get("page")
        if src not in sources or not os.path.isfile(sources.get(src, "")):
            v.append(f"证据 {eid} 源文件不可读"); continue
        source = sources[src]
        try:
            if record.get("source_sha256") and record["source_sha256"] != sha256(source): v.append(f"证据 {eid} 源哈希不符")
            if src not in cache: cache[src] = source_pages(source)
            pages = cache[src]
            if not isinstance(page, int) or not 1 <= page <= len(pages): v.append(f"证据 {eid} 物理页无效"); continue
            quote = record.get("quote") or ""
            if not norm(quote) or norm(quote) not in norm(pages[page - 1]): v.append(f"证据 {eid} quote 不在源页")
            for value in record.get("values") or []:
                text = value_text(value)
                if norm(text) not in norm(quote) and norm(text) not in norm(pages[page - 1]): v.append(f"证据 {eid} 值不在源页")
        except Exception as exc: v.append(f"证据 {eid} 读取失败：{exc}")
    return records


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--result", default="/app/output/result.json"); ap.add_argument("--outdir", default="/app/output"); ap.add_argument("--pptx")
    a = ap.parse_args(); resolve = lambda p: p if os.path.isabs(str(p)) else os.path.join(a.outdir, str(p)); v = []; m = {}
    try: result = json.load(open(a.result, encoding="utf-8"))
    except Exception as exc: print(json.dumps({"error": str(exc)}, ensure_ascii=False)); return 2
    pptx = a.pptx or result.get("pptx") or (result.get("artifacts") or {}).get("pptx")
    if not pptx or not os.path.exists(resolve(pptx)): print(json.dumps({"violations": ["可编辑 pptx 缺失"]}, ensure_ascii=False)); return 1
    try:
        slides = pptx_data(resolve(pptx)); m["slides"] = len(slides); actual_pptx_hash = sha256(resolve(pptx))
    except Exception as exc: print(json.dumps({"violations": [f"pptx 解析失败：{exc}"]}, ensure_ascii=False)); return 1
    for i, slide in enumerate(slides, 1):
        if slide["min_font"] and slide["min_font"] < 10: v.append(f"第{i}页存在 <10pt 字号")
        if not slide["layout"]: v.append(f"第{i}页缺 slide→layout 关系")
        if not slide["notes"]: v.append(f"第{i}页缺演讲备注")
        from PIL import Image
        for image in slide["images"]:
            try:
                im = Image.open(io.BytesIO(image["data"])); ratio = im.width / im.height
                if abs(image["shown_ratio"] / ratio - 1) > .02: v.append(f"第{i}页图片被拉伸：{image['part']}")
            except Exception as exc: v.append(f"第{i}页图片不可读：{exc}")
    try:
        tokens = json.load(open(resolve(result.get("design_tokens") or "design_tokens.json"), encoding="utf-8"))
        layout_records = {x.get("part"): x for x in tokens.get("layouts") or []}
        for i, slide in enumerate(slides, 1):
            record = layout_records.get(slide["layout"])
            if not record: v.append(f"第{i}页使用未记录 layout：{slide['layout']}")
            elif not record.get("master_part") or not record.get("theme_part"): v.append(f"design_tokens 第{i}页缺 master/theme 映射")
    except Exception as exc: v.append(f"design_tokens 不可读：{exc}"); layout_records = {}
    try: plan = json.load(open(resolve(result.get("adapt_plan") or "adapt_plan.json"), encoding="utf-8"))
    except Exception as exc:
        print(json.dumps({"metrics": m, "violations": v + [f"adapt_plan 不可读：{exc}"]}, ensure_ascii=False, indent=2)); return 1
    records = validate_sources(plan, v); planned = plan.get("slides") or plan.get("pages") or []
    if len(planned) != len(slides): v.append("adapt_plan 页数与 pptx 不一致")
    required = [str(x).lower() for x in plan.get("required_page_types") or []]
    roles = [str(p.get("page_type") or p.get("role") or "").lower() for p in planned]
    for role in required:
        if role not in roles: v.append(f"缺必需页型 {role}")
    template = plan.get("template")
    if template and os.path.isfile(template):
        before, after = template_parts(template), template_parts(resolve(pptx))
        for part, digest in before.items():
            if after.get(part) != digest: v.append(f"模板核心 part 被改变或缺失：{part}")
    else: v.append("源模板不可读")
    for i, page in enumerate(planned, 1):
        if i > len(slides): continue
        slide = slides[i - 1]
        if page.get("layout_part") and slide["layout"] != page["layout_part"]: v.append(f"第{i}页未使用计划版式：{slide['layout']} != {page['layout_part']}")
        refs = page_refs(page)
        if not refs: v.append(f"第{i}页缺证据")
        for ref in refs:
            if ref not in records: v.append(f"第{i}页证据引用无法解析：{ref}")
        for value in page.get("expected_values") or []:
            if norm(value_text(value)) not in norm(slide["text"]): v.append(f"第{i}页缺关键值：{value_text(value)}")
        if page.get("notes") and norm(page["notes"]) not in norm(slide["notes"]): v.append(f"第{i}页计划备注未进入实际备注")
        for image in page.get("images") or []:
            ref = image.get("evidence_ref"); expected = image.get("sha256") or (records.get(ref) or {}).get("asset_sha256")
            if ref not in records: v.append(f"第{i}页图片证据无法解析：{ref}")
            if expected:
                if not image.get("file") or not os.path.isfile(image["file"]) or sha256(image["file"]) != expected: v.append(f"第{i}页源图片哈希与证据不符")
                if expected not in [x["sha256"] for x in slide["images"]]: v.append(f"第{i}页未嵌入证据图片")
    try:
        report = json.load(open(resolve(result.get("format_report") or "format_report.json"), encoding="utf-8"))
        if report.get("output_sha256") != actual_pptx_hash: v.append("format_report 与当前 pptx 哈希不一致")
        if report.get("status") != "passed": v.append(f"全册格式审计未通过：{report.get('status')}")
        rp = report.get("pages") or []
        if len(rp) != len(slides): v.append("format_report 页数与 pptx 不一致")
        if report.get("batch_inconsistencies"): v.append("存在未处置的批量一致性偏差")
        risks = report.get("risk_counts") or {}
        if any(int(x or 0) for x in risks.values()): v.append(f"格式风险未清零：{risks}")
        m["format_report_pages"] = len(rp)
    except Exception as exc: v.append(f"format_report 不可读：{exc}")
    try:
        render = json.load(open(resolve(result.get("render_audit") or "render_audit.json"), encoding="utf-8"))
        if render.get("status") != "verified": v.append(f"真实渲染未通过：{render.get('status')}")
        if render.get("pptx_sha256") != actual_pptx_hash: v.append("渲染记录与当前 PPT 哈希不一致（旧渲染）")
        if render.get("missing_text"): v.append("渲染回读存在缺失文本")
        previews = render.get("previews") or []
        if len(previews) != len(slides): v.append("逐页预览数量与 PPT 页数不一致")
        for item in previews:
            path = item.get("file")
            if not path or not os.path.isfile(resolve(path)) or item.get("sha256") != sha256(resolve(path)): v.append(f"第{item.get('slide')}页预览缺失或哈希不符")
        m["previews"] = len(previews)
    except Exception as exc: v.append(f"render_audit 不可读：{exc}")
    export = result.get("export") or (result.get("artifacts") or {}).get("pdf")
    if not export or not os.path.isfile(resolve(export)): v.append("真实导出 PDF 缺失")
    else:
        try:
            if len(source_pages(resolve(export))) != len(slides): v.append("导出 PDF 页数与 pptx 不一致")
            if render.get("pdf_sha256") != sha256(resolve(export)): v.append("PDF 哈希与 render_audit 不一致")
        except Exception as exc: v.append(f"PDF 不可读：{exc}")
    if (result.get("visual_review") or {}).get("status") != "passed": v.append("逐页视觉检查未通过（visual_review.status 应为 passed）")
    if result.get("case_status") == "complete" and result.get("technical_status") != "passed": v.append("complete 但 technical_status 未通过")
    m["violation_count"] = len(v); print(json.dumps({"metrics": m, "violations": v[:30]}, ensure_ascii=False, indent=2)); return 0 if not v else 1


if __name__ == "__main__": sys.exit(main())
