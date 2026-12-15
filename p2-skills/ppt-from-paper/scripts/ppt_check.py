#!/usr/bin/env python3
"""学术 PPT 类 Skill 的机械核验：pptx 可打开、页结构/备注/证据映射齐全、字号与溢出检查。
用法：python3 scripts/ppt_check.py --result /app/output/result.json [--pptx /app/output/deck.pptx]
用 zipfile 直接解析 OOXML，不依赖 python-pptx。纯标准库。"""
import argparse, hashlib, json, os, re, subprocess, sys, unicodedata, zipfile
import xml.etree.ElementTree as ET

NS = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main"}


def norm(text):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", str(text or ""))).replace("−", "-")


def source_pages(path):
    if not str(path).lower().endswith(".pdf"):
        return open(path, encoding="utf-8-sig").read().split("\f")
    return subprocess.check_output(["pdftotext", "-layout", str(path), "-"]).decode("utf-8").rstrip("\f").split("\f")


def sha256(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def pptx_stats(path):
    z = zipfile.ZipFile(path)
    slides = sorted(n for n in z.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n))
    out = []
    for s in slides:
        root = ET.fromstring(z.read(s))
        texts = [t.text or "" for t in root.iter(f"{{{NS['a']}}}t")]
        sizes = [int(r.get("sz")) / 100 for r in root.iter(f"{{{NS['a']}}}rPr") if r.get("sz")]
        out.append({
            "slide": s,
            "chars": sum(len(t) for t in texts),
            "min_font_pt": min(sizes) if sizes else None,
            "text": " ".join(texts),
        })
    notes = [n for n in z.namelist() if re.fullmatch(r"ppt/notesSlides/notesSlide\d+\.xml", n)]
    return out, len(notes)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--result", default="/app/output/result.json")
    ap.add_argument("--pptx", default=None)
    ap.add_argument("--outdir", default="/app/output")
    ap.add_argument("--plan", default=None)
    a = ap.parse_args()
    try:
        r = json.load(open(a.result, encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError) as e:
        print(json.dumps({"error": str(e)}, ensure_ascii=False)); sys.exit(2)
    v, m = [], {}
    resolve = lambda p: p if os.path.isabs(p) else os.path.join(a.outdir, p)
    slides = []
    pages = r.get("pages") or r.get("slides") or []
    if not pages:
        v.append("result.json 未列出 pages/slides（每页需有标题、要点与证据映射）")
    else:
        m["page_count"] = len(pages)
        for i, p in enumerate(pages, 1):
            if not (p.get("title") or p.get("claim")):
                v.append(f"第{i}页缺标题/主张")
            if not (p.get("evidence") or p.get("source")):
                v.append(f"第{i}页缺证据映射（论文图/表/章节/页码）")
    pptx = a.pptx or r.get("pptx") or r.get("artifacts", {}).get("pptx")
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
                v.append(f"字号 <10pt 的页面：{tiny}（疑似硬塞溢出）")
            dense = [s["slide"] for s in slides if s["chars"] > 900]
            if dense:
                v.append(f"文字过密页面（>900 字符）：{dense}")
        except Exception as e:
            v.append(f"pptx 解析失败：{e}")
    plan_path = a.plan or r.get("slide_plan") or r.get("artifacts", {}).get("slide_plan")
    if not plan_path and os.path.exists(os.path.join(a.outdir, "slide_plan.json")):
        plan_path = "slide_plan.json"
    if not plan_path:
        v.append("缺页级金标准 slide_plan.json")
    else:
        full_plan = plan_path if os.path.isabs(plan_path) else os.path.join(a.outdir, plan_path)
        try:
            plan = json.load(open(full_plan, encoding="utf-8"))
            pp = plan.get("pages") or plan.get("slides") or []
            if slides and len(pp) != len(slides):
                v.append(f"slide_plan 页数 {len(pp)} 与 pptx 页数 {len(slides)} 不一致")
            source_cache = {}
            plan_sources = plan.get("sources") or {}
            for i, p in enumerate(pp, 1):
                if not (p.get("evidence") or p.get("source")):
                    v.append(f"slide_plan 第{i}页缺证据位置")
                if not p.get("notes"):
                    v.append(f"slide_plan 第{i}页缺备注规划")
                evidence_items = p.get("evidence") or p.get("source") or []
                if isinstance(evidence_items, dict):
                    evidence_items = [evidence_items]
                for evidence in evidence_items:
                    if not isinstance(evidence, dict):
                        continue
                    src, page, quote = evidence.get("src"), evidence.get("page"), evidence.get("quote") or ""
                    source_path = plan_sources.get(src)
                    if not source_path:
                        v.append(f"第{i}页证据缺真实源文件：{src}"); continue
                    if not os.path.isabs(source_path):
                        source_path = os.path.join(os.path.dirname(full_plan), source_path)
                    try:
                        if src not in source_cache:
                            source_cache[src] = source_pages(source_path)
                        source_text = source_cache[src]
                        if not isinstance(page, int) or not 1 <= page <= len(source_text):
                            v.append(f"第{i}页证据物理页无效：{page}"); continue
                        if not norm(quote) or norm(quote) not in norm(source_text[page - 1]):
                            v.append(f"第{i}页 quote 不在 {src} 第{page}页")
                        for value in evidence.get("values") or []:
                            if norm(value) not in norm(quote) and norm(value) not in norm(source_text[page - 1]):
                                v.append(f"第{i}页关键值 {value} 不在证据页")
                    except Exception as exc:
                        v.append(f"第{i}页证据源不可读：{exc}")
                if i <= len(slides):
                    text = slides[i - 1]["text"]
                    values = p.get("values") or p.get("expected_values") or []
                    if isinstance(values, dict):
                        values = list(values.values())
                    for val in values:
                        if isinstance(val, dict):
                            val = val.get("text") or val.get("raw") or val.get("value")
                        if val is not None and str(val) not in text:
                            v.append(f"第{i}页缺金标准关键值：{val}")
            m["planned_pages"] = len(pp)
        except (FileNotFoundError, json.JSONDecodeError) as e:
            v.append(f"slide_plan 不可读：{e}")
    complete = r.get("case_status") == "complete" or r.get("status") == "complete"
    audit_path = r.get("audit") or r.get("artifacts", {}).get("audit")
    if not audit_path:
        v.append("缺构建/渲染审计 audit.json")
    else:
        try:
            audit = json.load(open(resolve(audit_path), encoding="utf-8"))
            if pptx and os.path.exists(resolve(pptx)) and audit.get("output_sha256") != sha256(resolve(pptx)):
                v.append("pptx 哈希与 audit.json 不符")
            render_status = (audit.get("render") or {}).get("status")
            if complete and render_status != "verified":
                v.append(f"complete 但真实渲染状态为 {render_status}")
        except Exception as exc:
            v.append(f"audit.json 不可读：{exc}")
    export = r.get("export") or r.get("artifacts", {}).get("pdf") or r.get("pdf")
    if complete and not export:
        v.append("complete 但缺少真实导出件（PDF/PNG）")
    elif export and not os.path.exists(resolve(export)):
        v.append(f"导出件不存在：{export}")
    elif export and str(export).lower().endswith(".pdf") and slides:
        try:
            pdf_pages = len(source_pages(resolve(export)))
            if pdf_pages != len(slides):
                v.append(f"PDF 页数 {pdf_pages} 与 pptx 页数 {len(slides)} 不一致")
        except Exception as exc:
            v.append(f"PDF 不可读：{exc}")
    m["violation_count"] = len(v)
    print(json.dumps({"metrics": m, "violations": v[:15]}, ensure_ascii=False, indent=2))
    sys.exit(0 if not v else 1)


if __name__ == "__main__":
    main()
