#!/usr/bin/env python3
"""Independent OOXML/source/revision/render verification for academic PPT build/edit.

python ppt_check.py --result /app/output/result.json --outdir /app/output
Reads source pages and OOXML directly; does not import the editor's operations.
"""
import argparse, hashlib, json, math, os, posixpath, re, subprocess, sys, unicodedata, zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

A = "http://schemas.openxmlformats.org/drawingml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
P = "http://schemas.openxmlformats.org/presentationml/2006/main"
TOKEN = re.compile(r"(?<![\w.])[+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?:[eE][+-]?\d+)?%?|(?:Fig(?:ure)?|Table|Eq\.?)\s*[A-Za-z0-9.\-]+", re.I)


def norm(text): return re.sub(r"\s+", "", unicodedata.normalize("NFKC", str(text or ""))).replace("−", "-")
def fact_tokens(text): return sorted(TOKEN.findall(str(text or "")))
def sha256(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def sha256_bytes(data): return hashlib.sha256(data).hexdigest()
def value_text(value):
    if isinstance(value, dict): return str(value.get("raw") or value.get("text") or value.get("value") or "")
    return str(value)


def source_pages(path):
    if str(path).lower().endswith(".pdf"):
        data = subprocess.check_output(["pdftotext", "-layout", str(path), "-"])
        return data.decode("utf-8").rstrip("\f").split("\f")
    return Path(path).read_text(encoding="utf-8-sig").split("\f")


def evidence_map(plan):
    raw = plan.get("evidence") or plan.get("evidence_records") or {}
    if isinstance(raw, list): return {str(e.get("id") or e.get("evidence_id")): e for e in raw}
    return raw


def pptx_stats(path):
    """Semantic fingerprint includes text, geometry, notes, formatting, images, charts and layout."""
    with zipfile.ZipFile(path) as z:
        names = set(z.namelist())
        slides = sorted((n for n in names if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)),
                        key=lambda n: int(re.search(r"slide(\d+)\.xml", n).group(1)))
        out = []
        for slide_name in slides:
            root = ET.fromstring(z.read(slide_name))
            texts = [t.text or "" for t in root.iter(f"{{{A}}}t")]
            sizes = [int(x.get("sz")) / 100 for x in root.iter(f"{{{A}}}rPr") if x.get("sz")]
            rel_name = f"ppt/slides/_rels/{os.path.basename(slide_name)}.rels"
            rels, layout, notes_name = {}, None, None
            if rel_name in names:
                rr = ET.fromstring(z.read(rel_name))
                for rel in rr:
                    rid, target, typ = rel.get("Id"), rel.get("Target"), rel.get("Type", "")
                    full = posixpath.normpath(posixpath.join("ppt/slides", target))
                    rels[rid] = (target, typ, full)
                    if typ.endswith("/slideLayout"): layout = target
                    if typ.endswith("/notesSlide"): notes_name = full
            image_hashes, chart_hashes = [], []
            for blip in root.iter(f"{{{A}}}blip"):
                rid = blip.get(f"{{{R}}}embed")
                if rid in rels and rels[rid][2] in names:
                    image_hashes.append(sha256_bytes(z.read(rels[rid][2])))
            for _, typ, full in rels.values():
                if typ.endswith("/chart") and full in names: chart_hashes.append(sha256_bytes(z.read(full)))
            geometry = []
            for xfrm in root.iter(f"{{{A}}}xfrm"):
                off, ext = xfrm.find(f"{{{A}}}off"), xfrm.find(f"{{{A}}}ext")
                geometry.append({"off": dict(off.attrib) if off is not None else {},
                                 "ext": dict(ext.attrib) if ext is not None else {},
                                 "rot": xfrm.get("rot"), "flipH": xfrm.get("flipH"), "flipV": xfrm.get("flipV")})
            formatting = []
            for rp in root.iter(f"{{{A}}}rPr"):
                fonts = {el.tag.split("}")[-1]: el.get("typeface") for el in rp if el.get("typeface")}
                formatting.append({"attrs": dict(rp.attrib), "fonts": fonts})
            shapes = [{"id": el.get("id"), "name": el.get("name")} for el in root.iter(f"{{{P}}}cNvPr")]
            notes_text = ""
            if notes_name in names:
                notes_root = ET.fromstring(z.read(notes_name))
                notes_text = " ".join((t.text or "") for t in notes_root.iter(f"{{{A}}}t"))
            text = " ".join(texts)
            semantic_data = {"text": text, "images": sorted(image_hashes), "layout": layout,
                             "geometry": geometry, "formatting": formatting, "notes": notes_text,
                             "charts": sorted(chart_hashes), "shapes": shapes}
            semantic = sha256_bytes(json.dumps(semantic_data, ensure_ascii=False, sort_keys=True).encode())
            out.append({"slide": slide_name, "chars": len(text), "min_font_pt": min(sizes) if sizes else None,
                        "text": text, "semantic": semantic, "notes": notes_text})
        notes = [n for n in names if re.fullmatch(r"ppt/notesSlides/notesSlide\d+\.xml", n)]
        return out, len(notes)


def core_parts(path):
    result = {}
    with zipfile.ZipFile(path) as z:
        for name in z.namelist():
            if re.match(r"ppt/(slideMasters|slideLayouts|theme)/", name): result[name] = sha256_bytes(z.read(name))
    return result


def validate_evidence(plan, v):
    sources = plan.get("sources") or {}; records = evidence_map(plan); cache = {}
    for eid, evidence in records.items():
        src, page = evidence.get("src"), evidence.get("page")
        if src not in sources:
            v.append(f"证据 {eid} 缺真实源文件 {src}"); continue
        source = sources[src]
        try:
            if evidence.get("source_sha256") and evidence["source_sha256"] != sha256(source): v.append(f"证据 {eid} 源文件哈希不符")
            if src not in cache: cache[src] = source_pages(source)
            pages = cache[src]
            if not isinstance(page, int) or not 1 <= page <= len(pages):
                v.append(f"证据 {eid} 物理页无效"); continue
            quote = evidence.get("quote") or ""
            if not norm(quote) or norm(quote) not in norm(pages[page - 1]): v.append(f"证据 {eid} quote 不在源页")
            for value in evidence.get("values") or []:
                text = value_text(value)
                if norm(text) not in norm(quote) and norm(text) not in norm(pages[page - 1]): v.append(f"证据 {eid} 值 {text} 不在源页")
        except Exception as exc: v.append(f"证据 {eid} 不可读：{exc}")
    return records


def close(a, b):
    try: return math.isclose(float(a), float(b), rel_tol=1e-8, abs_tol=1e-10)
    except (TypeError, ValueError): return False


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--result", default="/app/output/result.json")
    ap.add_argument("--outdir", default="/app/output"); ap.add_argument("--pptx"); ap.add_argument("--baseline"); ap.add_argument("--plan")
    args = ap.parse_args(); resolve = lambda p: p if os.path.isabs(str(p)) else os.path.join(args.outdir, str(p))
    try: result = json.load(open(args.result, encoding="utf-8"))
    except Exception as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False)); return 2
    v, m = [], {}; complete = result.get("case_status") == "complete" or result.get("status") == "complete"
    artifacts = result.get("artifacts") or {}; pages = result.get("pages") or result.get("slides") or []
    if not pages: v.append("result.json 未列出 pages/slides")
    m["page_count"] = len(pages)
    for i, page in enumerate(pages, 1):
        if not (page.get("title") or page.get("claim")): v.append(f"第{i}页缺标题/主张")
        if not (page.get("evidence") or page.get("evidence_refs") or page.get("source")): v.append(f"第{i}页缺证据映射")
    pptx = args.pptx or result.get("pptx") or artifacts.get("pptx"); slides = []
    if not pptx: v.append("未给出可编辑 pptx")
    elif not os.path.exists(resolve(pptx)): v.append("pptx 不存在")
    else:
        try:
            slides, notes = pptx_stats(resolve(pptx)); m.update({"pptx_slides": len(slides), "notes_slides": notes})
            if pages and len(slides) != len(pages): v.append("pptx 页数与 result.json 不一致")
            if notes < len(slides): v.append("演讲备注页数少于幻灯片页数")
            tiny = [s["slide"] for s in slides if s["min_font_pt"] and s["min_font_pt"] < 10]
            if tiny: v.append(f"字号 <10pt 的页面：{tiny}")
            dense = [s["slide"] for s in slides if s["chars"] > 900]
            if dense: v.append(f"文字过密页面：{dense}")
        except Exception as exc: v.append(f"pptx 解析失败：{exc}")
    plan_path = args.plan or result.get("edit_plan") or artifacts.get("edit_plan") or "edit_plan.json"
    try: plan = json.load(open(resolve(plan_path), encoding="utf-8"))
    except Exception as exc:
        print(json.dumps({"metrics": m, "violations": v + [f"edit_plan 不可读：{exc}"]}, ensure_ascii=False, indent=2)); return 1
    mode = str(plan.get("mode") or result.get("mode") or "edit").lower(); is_edit = mode in ("edit", "surgical", "local_edit")
    records = validate_evidence(plan, v)
    targets = {int(x) for x in plan.get("target_slides") or []}
    pp = plan.get("pages") or []
    for i, page in enumerate(pp, 1):
        slide_no = int(page.get("slide") or i)
        refs = page.get("evidence") or page.get("evidence_refs") or []
        if isinstance(refs, str): refs = [refs]
        for ref in refs:
            if ref not in records: v.append(f"第{slide_no}页引用不存在的证据 {ref}")
        if slide_no <= len(slides):
            for value in page.get("expected_values") or page.get("values") or []:
                if norm(value_text(value)) not in norm(slides[slide_no - 1]["text"]): v.append(f"目标页 {slide_no} 缺关键值 {value_text(value)}")
    for op in plan.get("operations") or []:
        kind = op.get("op"); slide_no = int(op.get("slide") or op.get("slide_index"))
        if slide_no not in targets: v.append(f"操作试图修改非目标页 {slide_no}")
        old, new = op.get("old_text") or "", op.get("new_text") or ""
        if kind in ("replace_substring", "replace_table_cell", "replace_shape_text", "update_notes") and fact_tokens(old) != fact_tokens(new):
            if not op.get("allow_fact_change") or op.get("evidence_ref") not in records: v.append(f"操作 {kind} 改变事实但授权/证据不足")
        if kind in ("replace_image", "insert_image"):
            ref = op.get("evidence_ref")
            if ref not in records: v.append(f"图像操作缺可解析证据 {ref}")
            elif op.get("image_path") and os.path.isfile(op["image_path"]):
                expected = op.get("image_sha256") or records[ref].get("asset_sha256")
                if expected and sha256(op["image_path"]) != expected: v.append("图片哈希与证据资产不符")
    baseline = args.baseline or result.get("baseline") or artifacts.get("baseline") or plan.get("baseline")
    if baseline and os.path.exists(resolve(baseline)) and slides:
        try:
            before, _ = pptx_stats(resolve(baseline))
            if is_edit:
                if len(before) != len(slides): v.append("编辑前后页数不同")
                for i, (b0, b1) in enumerate(zip(before, slides), 1):
                    if i not in targets and b0["semantic"] != b1["semantic"]: v.append(f"非目标页 {i} 的文本/几何/备注/格式/图片/版式变化")
            base_core, out_core = core_parts(resolve(baseline)), core_parts(resolve(pptx))
            missing = [name for name, digest in base_core.items() if out_core.get(name) != digest]
            if missing: v.append(f"模板核心部件未保留：{missing[:5]}")
            m["non_target_pages_checked"] = max(0, len(slides) - len(targets)) if is_edit else 0
        except Exception as exc: v.append(f"baseline 复核失败：{exc}")
    elif is_edit: v.append("局部编辑缺可读 baseline")
    if not is_edit:
        required = [str(x).lower() for x in plan.get("required_roles") or []]
        roles = [str(p.get("role") or "").lower() for p in pp]
        for role in required:
            if role not in roles: v.append(f"缺必需主线角色 {role}")
    log_path = result.get("edit_log") or "edit_log.json"
    try:
        edit_log = json.load(open(resolve(log_path), encoding="utf-8")); logged = edit_log.get("operations") or []
        if is_edit and len(logged) != len(plan.get("operations") or []): v.append("edit_log 操作数与计划不一致")
        for i, entry in enumerate(logged):
            if is_edit and fact_tokens(entry.get("before")) != fact_tokens(entry.get("after")):
                planned = (plan.get("operations") or [])[i]
                if not planned.get("allow_fact_change") or entry.get("evidence_ref") not in records: v.append(f"实际操作 {i + 1} 改事实但证据不足")
    except Exception as exc: v.append(f"edit_log 不可读：{exc}")
    visual_path = result.get("visual_diff") or "visual_diff.json"
    try:
        visual = json.load(open(resolve(visual_path), encoding="utf-8"))
        if visual.get("status") != "verified": v.append(f"视觉渲染/diff 未通过：{visual.get('status')}")
        from PIL import Image, ImageChops
        for page in visual.get("pages") or []:
            after = page.get("after"); before = page.get("before")
            if not after or not os.path.exists(resolve(after)): v.append(f"第{page.get('slide')}页渲染预览缺失"); continue
            if page.get("after_sha256") != sha256(resolve(after)): v.append(f"第{page.get('slide')}页预览哈希不符")
            if before:
                if not os.path.exists(resolve(before)) or page.get("before_sha256") != sha256(resolve(before)):
                    v.append(f"第{page.get('slide')}页基线预览缺失/哈希不符"); continue
                im0, im1 = Image.open(resolve(before)).convert("RGB"), Image.open(resolve(after)).convert("RGB")
                diff = ImageChops.difference(im0, im1).convert("L"); hist = diff.histogram(); ratio = sum(hist[13:]) / (im0.width * im0.height)
                if not close(ratio, page.get("changed_pixel_ratio")): v.append(f"第{page.get('slide')}页像素比例记录不实")
                if not page.get("target") and ratio > float(visual.get("tolerance", .001)): v.append(f"非目标页 {page.get('slide')} 渲染像素变化超限")
    except Exception as exc: v.append(f"visual_diff 独立复核失败：{exc}")
    try:
        history = json.load(open(resolve(result.get("history") or "history.json"), encoding="utf-8"))
        revisions = history.get("revisions") or []
        if not revisions: v.append("缺不可变版本历史")
        for revision in revisions:
            if not os.path.exists(resolve(revision.get("path"))) or revision.get("sha256") != sha256(resolve(revision["path"])):
                v.append(f"版本缺失或哈希不符：{revision.get('path')}")
        current = result.get("current_version")
        if current and sha256(resolve(current)) != sha256(resolve(pptx)): v.append("当前版本与交付别名哈希不一致")
    except Exception as exc: v.append(f"history 不可读：{exc}")
    try:
        rollback = json.load(open(resolve(result.get("rollback_manifest") or "rollback_manifest.json"), encoding="utf-8"))
        if rollback.get("output_sha256") != sha256(resolve(pptx)): v.append("交付版哈希与 rollback_manifest 不符")
        if rollback.get("baseline_sha256") != sha256(resolve(rollback.get("baseline"))): v.append("基线哈希与 rollback_manifest 不符")
    except Exception as exc: v.append(f"rollback_manifest 不可读：{exc}")
    export = result.get("export") or artifacts.get("pdf")
    if not export or not os.path.exists(resolve(export)): v.append("缺真实导出 PDF")
    elif slides:
        try:
            if len(source_pages(resolve(export))) != len(slides): v.append("PDF 页数与 PPT 页数不一致")
        except Exception as exc: v.append(f"PDF 不可读：{exc}")
    if (result.get("visual_review") or {}).get("status") != "passed": v.append("逐页视觉检查未通过（visual_review.status 应为 passed）")
    if complete and result.get("technical_status") != "passed": v.append("complete 但 technical_status 未通过")
    m["violation_count"] = len(v)
    print(json.dumps({"metrics": m, "violations": v[:25]}, ensure_ascii=False, indent=2)); return 0 if not v else 1


if __name__ == "__main__": sys.exit(main())
