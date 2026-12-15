#!/usr/bin/env python3
"""学术 PPT 编辑核验：页结构/备注/字号 + 目标页关键值 + 非目标页语义零改动。
用法：python3 scripts/ppt_check.py --result /app/output/result.json [--outdir /app/output]
局部编辑需提供 edit_plan.json 与 baseline pptx。语义哈希包含文本、图片内容和版式关系。
直接解析 OOXML，不依赖 python-pptx。"""
import argparse, hashlib, json, os, posixpath, re, sys, zipfile
import xml.etree.ElementTree as ET

A = "http://schemas.openxmlformats.org/drawingml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PR = "http://schemas.openxmlformats.org/package/2006/relationships"
TOKEN = re.compile(r"\d+(?:\.\d+)?%?|(?:Fig(?:ure)?|Table|Eq\.?)\s*[A-Za-z0-9.\-]+", re.I)


def fact_tokens(text):
    return sorted(TOKEN.findall(str(text or "")))


def pptx_stats(path):
    z = zipfile.ZipFile(path)
    names = set(z.namelist())
    slides = sorted((n for n in names if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)),
                    key=lambda n: int(re.search(r"slide(\d+)\.xml", n).group(1)))
    out = []
    for s in slides:
        root = ET.fromstring(z.read(s))
        texts = [t.text or "" for t in root.iter(f"{{{A}}}t")]
        sizes = [int(x.get("sz")) / 100 for x in root.iter(f"{{{A}}}rPr") if x.get("sz")]
        rel_name = f"ppt/slides/_rels/{os.path.basename(s)}.rels"
        rels = {}
        layout = None
        if rel_name in names:
            rr = ET.fromstring(z.read(rel_name))
            for rel in rr:
                rid, target, typ = rel.get("Id"), rel.get("Target"), rel.get("Type", "")
                rels[rid] = target
                if typ.endswith("/slideLayout"):
                    layout = target
        image_hashes = []
        for blip in root.iter(f"{{{A}}}blip"):
            rid = blip.get(f"{{{R}}}embed")
            target = rels.get(rid)
            if target:
                media = posixpath.normpath(posixpath.join("ppt/slides", target))
                if media in names:
                    image_hashes.append(hashlib.sha256(z.read(media)).hexdigest())
        text = " ".join(texts)
        semantic = hashlib.sha256(json.dumps({"text": text, "images": sorted(image_hashes), "layout": layout},
                                             ensure_ascii=False, sort_keys=True).encode()).hexdigest()
        out.append({"slide": s, "chars": len(text), "min_font_pt": min(sizes) if sizes else None,
                    "text": text, "semantic": semantic})
    notes = [n for n in names if re.fullmatch(r"ppt/notesSlides/notesSlide\d+\.xml", n)]
    return out, len(notes)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--result", default="/app/output/result.json")
    ap.add_argument("--pptx", default=None)
    ap.add_argument("--outdir", default="/app/output")
    ap.add_argument("--baseline", default=None)
    ap.add_argument("--plan", default=None)
    a = ap.parse_args()
    try:
        r = json.load(open(a.result, encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError) as e:
        print(json.dumps({"error": str(e)}, ensure_ascii=False)); sys.exit(2)
    v, m = [], {}
    complete = r.get("case_status") == "complete" or r.get("status") == "complete"
    artifacts = r.get("artifacts", {})
    resolve = lambda p: p if os.path.isabs(p) else os.path.join(a.outdir, p)
    pages = r.get("pages") or r.get("slides") or []
    if not pages:
        v.append("result.json 未列出 pages/slides")
    else:
        m["page_count"] = len(pages)
        for i, p in enumerate(pages, 1):
            if not (p.get("title") or p.get("claim")):
                v.append(f"第{i}页缺标题/主张")
            if not (p.get("evidence") or p.get("source")):
                v.append(f"第{i}页缺证据映射")
    slides = []
    pptx = a.pptx or r.get("pptx") or artifacts.get("pptx")
    if not pptx:
        v.append("未给出可编辑 pptx 路径")
    elif not os.path.exists(resolve(pptx)):
        v.append(f"pptx 不存在：{pptx}")
    else:
        try:
            slides, notes = pptx_stats(resolve(pptx))
            m["pptx_slides"] = len(slides)
            m["notes_slides"] = notes
            if pages and len(slides) != len(pages):
                v.append(f"pptx 页数 {len(slides)} 与 result.json 页数 {len(pages)} 不一致")
            if notes < len(slides):
                v.append(f"演讲备注页数 {notes} < 幻灯片页数 {len(slides)}")
            tiny = [s["slide"] for s in slides if s["min_font_pt"] and s["min_font_pt"] < 10]
            if tiny:
                v.append(f"字号 <10pt 的页面：{tiny}")
            dense = [s["slide"] for s in slides if s["chars"] > 900]
            if dense:
                v.append(f"文字过密页面（>900 字符）：{dense}")
        except Exception as e:
            v.append(f"pptx 解析失败：{e}")

    plan_path = a.plan or r.get("edit_plan") or artifacts.get("edit_plan")
    if not plan_path and os.path.exists(os.path.join(a.outdir, "edit_plan.json")):
        plan_path = "edit_plan.json"
    plan = None
    if plan_path:
        try:
            plan = json.load(open(resolve(plan_path), encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError) as e:
            v.append(f"edit_plan 不可读：{e}")
    mode = (plan or {}).get("mode") or r.get("mode")
    is_edit = str(mode).lower() in ("edit", "surgical", "surgical_edit", "local_edit")
    if is_edit and not plan:
        v.append("局部编辑模式缺 edit_plan.json")
    if plan:
        targets = plan.get("target_slides") or plan.get("targets") or []
        targets = [int(x.get("slide")) if isinstance(x, dict) and x.get("slide") else int(x)
                   for x in targets if not isinstance(x, dict) or x.get("slide")]
        pp = plan.get("pages") or []
        for i, p in enumerate(pp, 1):
            if p.get("target") is True and i not in targets:
                targets.append(i)
        target_set = set(targets)
        for op in plan.get("operations") or []:
            kind = op.get("op")
            old, new = op.get("old_text") or "", op.get("new_text") or ""
            if kind == "replace_substring" and fact_tokens(old) != fact_tokens(new):
                if not op.get("allow_fact_change") or not op.get("evidence_ref"):
                    v.append(f"操作 {kind} 改变数字/引用但缺明确授权或 evidence_ref")
            if kind in ("replace_image", "insert_image") and not op.get("evidence_ref"):
                v.append(f"图像操作 {kind} 缺 evidence_ref")
            slide_no = op.get("slide") or op.get("slide_index")
            if slide_no is not None and int(slide_no) not in target_set:
                v.append(f"操作试图修改非目标页 {slide_no}")
        for t in sorted(target_set):
            candidates = [p for p in pp if p.get("slide") == t] or ([pp[t - 1]] if t <= len(pp) else [])
            for p in candidates:
                if not (p.get("evidence") or p.get("source")):
                    v.append(f"目标页 {t} 缺修改证据")
                values = p.get("expected_values") or p.get("values") or []
                if isinstance(values, dict):
                    values = list(values.values())
                if t <= len(slides):
                    for val in values:
                        if isinstance(val, dict):
                            val = val.get("text") or val.get("raw") or val.get("value")
                        if val is not None and str(val) not in slides[t - 1]["text"]:
                            v.append(f"目标页 {t} 缺关键值：{val}")
        baseline = a.baseline or r.get("baseline") or artifacts.get("baseline") or plan.get("baseline")
        if is_edit and not baseline:
            v.append("局部编辑缺 baseline pptx")
        if baseline:
            if not os.path.exists(resolve(baseline)):
                v.append(f"baseline 不存在：{baseline}")
            elif slides:
                try:
                    before, _ = pptx_stats(resolve(baseline))
                    if len(before) != len(slides):
                        v.append(f"编辑前后页数不同：{len(before)} vs {len(slides)}")
                    for i, (b0, b1) in enumerate(zip(before, slides), 1):
                        if i not in target_set and b0["semantic"] != b1["semantic"]:
                            v.append(f"非目标页 {i} 的文本/图片/版式发生变化")
                    m["non_target_pages_checked"] = max(0, len(slides) - len(target_set))
                except Exception as e:
                    v.append(f"baseline 解析失败：{e}")
    if is_edit:
        log_path = r.get("edit_log") or artifacts.get("edit_log") or "edit_log.json"
        try:
            edit_log = json.load(open(resolve(log_path), encoding="utf-8"))
            logged_ops = edit_log.get("operations") or []
            planned_ops = (plan or {}).get("operations") or []
            if len(logged_ops) != len(planned_ops):
                v.append("edit_log 操作数与 edit_plan 不一致")
            for i, logged in enumerate(logged_ops):
                if fact_tokens(logged.get("before")) != fact_tokens(logged.get("after")):
                    allowed = i < len(planned_ops) and planned_ops[i].get("allow_fact_change")
                    if not allowed or not logged.get("evidence_ref"):
                        v.append(f"实际编辑操作 {i + 1} 改变数字/引用但证据或授权不足")
        except Exception as exc:
            v.append(f"edit_log 不可读：{exc}")
        visual_path = r.get("visual_diff") or artifacts.get("visual_diff") or "visual_diff.json"
        try:
            visual = json.load(open(resolve(visual_path), encoding="utf-8"))
            if complete and visual.get("status") != "verified":
                v.append(f"complete 但视觉 diff 状态为 {visual.get('status')}")
            for page in visual.get("pages") or []:
                if not page.get("target") and not page.get("pass"):
                    v.append(f"非目标页 {page.get('slide')} 渲染像素发生变化")
        except Exception as exc:
            v.append(f"visual_diff 不可读：{exc}")
        rollback_path = r.get("rollback_manifest") or artifacts.get("rollback_manifest") or "rollback_manifest.json"
        try:
            rollback = json.load(open(resolve(rollback_path), encoding="utf-8"))
            if pptx and rollback.get("output_sha256") != hashlib.sha256(open(resolve(pptx), "rb").read()).hexdigest():
                v.append("交付版哈希与 rollback_manifest 不符")
            baseline_name = rollback.get("baseline")
            if baseline_name and rollback.get("baseline_sha256") != hashlib.sha256(open(resolve(baseline_name), "rb").read()).hexdigest():
                v.append("基线哈希与 rollback_manifest 不符")
        except Exception as exc:
            v.append(f"rollback_manifest 不可读：{exc}")
    export = r.get("export") or artifacts.get("pdf") or r.get("pdf")
    if complete and not export:
        v.append("complete 但缺少导出件（PDF/PNG）")
    elif export and not os.path.exists(resolve(export)):
        v.append(f"导出件不存在：{export}")
    m["violation_count"] = len(v)
    print(json.dumps({"metrics": m, "violations": v[:20]}, ensure_ascii=False, indent=2))
    sys.exit(0 if not v else 1)


if __name__ == "__main__":
    main()
