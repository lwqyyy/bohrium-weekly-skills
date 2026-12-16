#!/usr/bin/env python3
"""Evidence-bound academic template adaptation with full-deck and rendered audits.

python template_deck.py inspect TEMPLATE.pptx /app/output
python template_deck.py build adapt_plan.json /app/output
python template_deck.py audit adapt_plan.json /app/output
python template_deck.py render adapt_plan.json /app/output
python template_deck.py --self-test

Technical success leaves visual_review=pending and case_status=partial.
"""
import argparse, copy, datetime, hashlib, json, math, os, re, shutil, subprocess, sys, tempfile, unicodedata, zipfile
from pathlib import Path
import xml.etree.ElementTree as ET
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.enum.text import MSO_AUTO_SIZE

A = "http://schemas.openxmlformats.org/drawingml/2006/main"


def write_json(path, obj): Path(path).write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
def sha256(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def sha256_bytes(data): return hashlib.sha256(data).hexdigest()
def norm(text): return re.sub(r"\s+", "", unicodedata.normalize("NFKC", str(text or ""))).replace("−", "-")


def source_pages(path):
    if str(path).lower().endswith(".pdf"):
        return subprocess.check_output(["pdftotext", "-layout", str(path), "-"]).decode("utf-8").rstrip("\f").split("\f")
    return Path(path).read_text(encoding="utf-8-sig").split("\f")


def value_text(value):
    if isinstance(value, dict): return str(value.get("raw") or value.get("text") or value.get("value") or "")
    return str(value)


def evidence_map(plan):
    raw = plan.get("evidence") or {}
    if isinstance(raw, list): return {str(e.get("id") or e.get("evidence_id")): e for e in raw}
    return raw


def validate_evidence(plan):
    sources = plan.get("sources") or {}; records = evidence_map(plan); cache = {}; validated = {}
    for eid, record in records.items():
        src, page = record.get("src"), record.get("page")
        if src not in sources: raise ValueError(f"evidence {eid}: unknown source {src}")
        source = sources[src]
        if record.get("source_sha256") and record["source_sha256"] != sha256(source): raise ValueError(f"evidence {eid}: source hash mismatch")
        if src not in cache: cache[src] = source_pages(source)
        pages = cache[src]
        if not isinstance(page, int) or not 1 <= page <= len(pages): raise ValueError(f"evidence {eid}: invalid source page")
        quote = record.get("quote") or ""
        if not norm(quote) or norm(quote) not in norm(pages[page - 1]): raise ValueError(f"evidence {eid}: quote absent from source page")
        for value in record.get("values") or []:
            text = value_text(value)
            if norm(text) not in norm(quote) and norm(text) not in norm(pages[page - 1]): raise ValueError(f"evidence {eid}: value absent from source")
        validated[eid] = dict(record, source_sha256=sha256(source))
    return validated


def page_refs(page):
    refs = page.get("evidence") or page.get("evidence_refs") or []
    return [refs] if isinstance(refs, str) else list(refs)


def validate_page(page, index, plan):
    refs = page_refs(page)
    if not refs: raise ValueError(f"slide {index}: missing evidence")
    records = evidence_map(plan)
    for ref in refs:
        if ref not in records: raise ValueError(f"slide {index}: unresolved evidence_ref {ref}")
    notes = page.get("notes") or ""
    if not norm(notes) or norm(notes) == norm(page.get("claim")) or notes == "Explain the slide and its evidence.":
        raise ValueError(f"slide {index}: notes missing, generic or merely repeat claim")
    for value in page.get("expected_values") or []:
        text = value_text(value)
        if not any(norm(text) in norm(records[ref].get("quote")) or any(norm(text) == norm(value_text(v)) for v in records[ref].get("values") or []) for ref in refs):
            raise ValueError(f"slide {index}: expected value lacks evidence: {text}")


def template_parts(path):
    with zipfile.ZipFile(path) as z:
        selected = (r"ppt/slideMasters/[^/]+\.xml", r"ppt/slideLayouts/[^/]+\.xml", r"ppt/theme/[^/]+\.xml")
        return {name: sha256_bytes(z.read(name)) for name in z.namelist() if any(re.fullmatch(p, name) for p in selected)}


def local_name(tag): return tag.rsplit("}", 1)[-1]


def theme_tokens(data):
    root = ET.fromstring(data); result = {}
    for role in ("majorFont", "minorFont"):
        font = root.find(f".//{{{A}}}{role}/{{{A}}}latin")
        if font is not None: result[role] = font.get("typeface")
    colors = {}; scheme = root.find(f".//{{{A}}}clrScheme")
    if scheme is not None:
        for child in scheme:
            color = next(iter(child), None)
            if color is not None: colors[local_name(child.tag)] = color.get("val") or color.get("lastClr")
    result["colors"] = colors; return result


def inspect(template, outdir):
    out = Path(outdir); out.mkdir(parents=True, exist_ok=True); prs = Presentation(template)
    with zipfile.ZipFile(template) as z:
        themes = {}
        for name in z.namelist():
            if re.fullmatch(r"ppt/theme/theme\d+\.xml", name): themes[os.path.basename(name)] = theme_tokens(z.read(name))
    layouts = []; index = 0
    for master in prs.slide_masters:
        master_part = os.path.basename(str(master.part.partname)); theme_part = None
        for rel in master.part.rels.values():
            if rel.reltype.endswith("/theme"): theme_part = os.path.basename(str(rel.target_part.partname))
        for layout in master.slide_layouts:
            placeholders = [{"idx": s.placeholder_format.idx, "type": str(s.placeholder_format.type),
                             "box_inches": [round((v or 0) / 914400, 3) for v in (s.left, s.top, s.width, s.height)]} for s in layout.placeholders]
            if placeholders:
                safe = [min(p["box_inches"][0] for p in placeholders), min(p["box_inches"][1] for p in placeholders),
                        max(p["box_inches"][0] + p["box_inches"][2] for p in placeholders), max(p["box_inches"][1] + p["box_inches"][3] for p in placeholders)]
            else: safe = None
            layouts.append({"index": index, "name": layout.name, "part": os.path.basename(str(layout.part.partname)),
                            "master_part": master_part, "theme_part": theme_part, "placeholders": placeholders, "safe_area_inches": safe})
            index += 1
    tokens = {"template": str(Path(template).resolve()), "template_sha256": sha256(template),
              "size_inches": [prs.slide_width / 914400, prs.slide_height / 914400], "layouts": layouts, "themes": themes}
    write_json(out / "design_tokens.json", tokens); print(json.dumps({"layouts": len(layouts), "themes": len(themes), "tokens": str(out / 'design_tokens.json')}, ensure_ascii=False))
    return tokens


def put_text(shape, text, size=None):
    if size is not None and float(size) < 10: raise ValueError("font size below 10pt is not an accepted overflow remedy")
    tf = shape.text_frame; tf.clear(); tf.word_wrap = True; tf.auto_size = MSO_AUTO_SIZE.NONE
    for i, line in enumerate(str(text).split("\n")):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph(); run = p.add_run(); run.text = line
        if size is not None: run.font.size = Pt(float(size))


def all_layouts(prs): return [layout for master in prs.slide_masters for layout in master.slide_layouts]


def visible_text(slide):
    parts = []
    for shape in slide.shapes:
        if getattr(shape, "has_table", False): parts.extend(cell.text for row in shape.table.rows for cell in row.cells)
        elif hasattr(shape, "text"): parts.append(shape.text)
    return "\n".join(parts)


def verify_image(obj, records):
    ref = obj.get("evidence_ref")
    if ref not in records: raise ValueError(f"image has unresolved evidence_ref: {ref}")
    path = obj.get("file")
    if not path or not os.path.isfile(path): raise ValueError("image source file missing")
    expected = obj.get("sha256") or records[ref].get("asset_sha256")
    if expected and sha256(path) != expected: raise ValueError("image hash differs from evidence asset")
    return sha256(path)


def build(plan, outdir):
    out = Path(outdir); out.mkdir(parents=True, exist_ok=True); validated = validate_evidence(plan)
    if not (out / "design_tokens.json").exists(): inspect(plan["template"], out)
    pages = plan.get("slides") or plan.get("pages") or []
    if not pages: raise ValueError("no slides in adaptation plan")
    required = [str(x).lower() for x in plan.get("required_page_types") or []]
    roles = [str(p.get("page_type") or p.get("role") or "").lower() for p in pages]
    missing = [r for r in required if r not in roles]
    if missing: raise ValueError(f"missing required page types: {missing}")
    if plan.get("count") is not None and len(pages) != int(plan["count"]): raise ValueError("planned page count differs from required count")
    prs = Presentation(plan["template"]); by_part = {os.path.basename(str(l.part.partname)): l for l in all_layouts(prs)}
    for slide_id in list(prs.slides._sldIdLst): prs.part.drop_rel(slide_id.rId); prs.slides._sldIdLst.remove(slide_id)
    image_records = []
    for i, row in enumerate(pages, 1):
        validate_page(row, i, plan); part = row.get("layout_part")
        if part not in by_part: raise ValueError(f"slide {i}: layout_part absent from template: {part}")
        slide = prs.slides.add_slide(by_part[part]); fill = row.get("fill") or {}
        if not fill:
            if slide.shapes.title is not None: put_text(slide.shapes.title, row.get("title") or row.get("claim") or row.get("page_type"))
            candidates = [s for s in slide.placeholders if s != slide.shapes.title]
            if candidates: put_text(candidates[0], "\n".join([row.get("claim", "")] + list(row.get("bullets") or [])))
        by_id = {str(s.shape_id): s for s in slide.shapes}
        for key, text in fill.items():
            shape = by_id[key[1:]] if str(key).startswith("#") else slide.placeholders[int(key)]
            put_text(shape, text, (row.get("font_sizes") or {}).get(key))
        for obj in row.get("images") or []:
            image_hash = verify_image(obj, validated); x, y, w, h = [Inches(float(v)) for v in obj["box"]]
            picture = slide.shapes.add_picture(obj["file"], x, y, width=w)
            if picture.height > h:
                picture.width = int(picture.width * h / picture.height); picture.height = h
            picture.left = x + (w - picture.width) // 2; picture.top = y + (h - picture.height) // 2
            picture._element.nvPicPr.cNvPr.set("descr", obj.get("alt") or obj["evidence_ref"])
            image_records.append({"slide": i, "shape_id": picture.shape_id, "evidence_ref": obj["evidence_ref"], "sha256": image_hash})
        refs = page_refs(row); slide.notes_slide.notes_text_frame.text = row["notes"] + "\nEvidence: " + ", ".join(refs)
    output = out / (plan.get("output") or "adapted.pptx")
    if output.resolve() == Path(plan["template"]).resolve(): raise ValueError("refusing to overwrite template")
    prs.save(output); check = Presentation(output)
    if len(check.slides) != len(pages): raise ValueError("slide readback count mismatch")
    for i, (row, slide) in enumerate(zip(pages, check.slides), 1):
        visible = visible_text(slide)
        for value in row.get("expected_values") or []:
            if norm(value_text(value)) not in norm(visible): raise ValueError(f"slide {i}: expected value absent: {value_text(value)}")
        if row["notes"] not in slide.notes_slide.notes_text_frame.text: raise ValueError(f"slide {i}: notes readback failed")
    write_json(out / "adapt_plan.json", plan); write_json(out / "evidence_map.json", validated); write_json(out / "image_map.json", image_records)
    print(json.dumps({"pptx": str(output), "slides": len(check.slides), "evidence": len(validated)}, ensure_ascii=False)); return output


def display_len(text): return sum(2 if unicodedata.east_asian_width(ch) in "WFA" else 1 for ch in str(text))


def assumed_font_size(shape):
    if shape.is_placeholder and ("TITLE" in str(shape.placeholder_format.type)): return 36.0
    return 32.0


def text_blocks(shape):
    """Estimated rendered line blocks, used only for actionable overlap screening."""
    if not getattr(shape, "has_text_frame", False) or not norm(shape.text): return []
    tf = shape.text_frame; available = max(1, (shape.width - tf.margin_left - tf.margin_right) / 12700)
    y = shape.top + tf.margin_top; blocks = []
    for p in tf.paragraphs:
        if not norm(p.text): continue
        sizes = [r.font.size.pt for r in p.runs if r.font.size]; size = max(sizes) if sizes else assumed_font_size(shape)
        raw_width = max(size * .55, display_len(p.text) * size * .55); lines = max(1, math.ceil(raw_width / available))
        width = available if lines > 1 else raw_width; height = lines * size * 1.25
        blocks.append({"shape": shape.name, "left": shape.left + tf.margin_left, "top": y,
                       "width": min(available, width) * 12700, "height": height * 12700})
        y += height * 12700 + 4 * 12700
    return blocks


def boxes_intersect(a, b):
    ox = min(a["left"] + a["width"], b["left"] + b["width"]) - max(a["left"], b["left"])
    oy = min(a["top"] + a["height"], b["top"] + b["height"]) - max(a["top"], b["top"])
    return ox > 18000 and oy > 18000


def overflow_estimate(shape):
    if not getattr(shape, "has_text_frame", False) or not norm(shape.text): return None
    tf = shape.text_frame; width_pt = max(1, (shape.width - tf.margin_left - tf.margin_right) / 12700)
    height_pt = max(1, (shape.height - tf.margin_top - tf.margin_bottom) / 12700); required = 0.0; unknown = False
    for p in tf.paragraphs:
        sizes = [r.font.size.pt for r in p.runs if r.font.size]
        if sizes: size = max(sizes)
        else: size, unknown = assumed_font_size(shape), True
        capacity = max(1, int(width_pt / (size * .55)))
        lines = max(1, math.ceil(display_len(p.text) / capacity)); required += lines * size * 1.25 + 4
    if required > height_pt * 1.03:
        return {"shape": shape.name, "estimated_required_pt": round(required, 2), "available_pt": round(height_pt, 2), "font_inheritance_assumed": unknown}
    return None


def audit(plan, outdir):
    out = Path(outdir); output = out / (plan.get("output") or "adapted.pptx"); prs = Presentation(output)
    source_parts, output_parts = template_parts(plan["template"]), template_parts(output)
    inheritance = [{"part": p, "match": output_parts.get(p) == h} for p, h in source_parts.items()]
    pages = []; consistency = {}
    for i, (row, slide) in enumerate(zip(plan.get("slides") or plan.get("pages") or [], prs.slides), 1):
        fonts, sizes, images, paragraphs, inherited_runs = [], [], [], [], 0
        shapes = list(slide.shapes); out_bounds = []; overflow = []
        for shape in shapes:
            if shape.left < 0 or shape.top < 0 or shape.left + shape.width > prs.slide_width + 500 or shape.top + shape.height > prs.slide_height + 500:
                if shape.name not in (row.get("allow_out_of_bounds") or []): out_bounds.append(shape.name)
            risk = overflow_estimate(shape)
            if risk and shape.name not in (row.get("allow_overflow") or []): overflow.append(risk)
            if getattr(shape, "has_text_frame", False):
                for paragraph in shape.text_frame.paragraphs:
                    paragraphs.append({"space_before": paragraph.space_before.pt if paragraph.space_before else None,
                                       "space_after": paragraph.space_after.pt if paragraph.space_after else None,
                                       "line_spacing": str(paragraph.line_spacing) if paragraph.line_spacing else None})
                    for run in paragraph.runs:
                        if run.font.name: fonts.append(run.font.name)
                        if run.font.size: sizes.append(round(run.font.size.pt, 2))
                        else: inherited_runs += 1
            if hasattr(shape, "image"):
                original = shape.image.size[0] / shape.image.size[1]; shown = shape.width / shape.height
                images.append({"name": shape.name, "original_ratio": original, "shown_ratio": shown, "undistorted": abs(shown / original - 1) <= .02})
        overlaps = []
        content = [s for s in shapes if norm(getattr(s, "text", ""))]
        allowed_overlaps = row.get("allow_overlaps") or []
        for j, shape in enumerate(content):
            for other in content[:j]:
                ox = min(shape.left + shape.width, other.left + other.width) - max(shape.left, other.left)
                oy = min(shape.top + shape.height, other.top + other.height) - max(shape.top, other.top)
                if ox > 18000 and oy > 18000:
                    pair = sorted([shape.name, other.name])
                    if pair not in allowed_overlaps: overlaps.append(pair)
        pictures = [s for s in shapes if hasattr(s, "image")]
        for picture in pictures:
            pbox = {"left": picture.left, "top": picture.top, "width": picture.width, "height": picture.height}
            for shape in content:
                if any(boxes_intersect(pbox, block) for block in text_blocks(shape)):
                    pair = sorted([picture.name, shape.name])
                    if pair not in allowed_overlaps and pair not in overlaps: overlaps.append(pair)
        title = slide.shapes.title
        title_geometry = [title.left, title.top, title.width, title.height] if title is not None else None
        page = {"slide": i, "page_type": row.get("page_type") or row.get("role"),
                "layout": os.path.basename(str(slide.slide_layout.part.partname)), "fonts": sorted(set(fonts)) or ["theme-inherited-unresolved"],
                "font_sizes": sorted(set(sizes)), "inherited_run_count": inherited_runs, "paragraphs": paragraphs,
                "expected_values": row.get("expected_values") or [], "images": images,
                "out_of_bounds": out_bounds, "overflow_risks": overflow, "overlaps": overlaps,
                "title_geometry": title_geometry,
                "footer_present": any(s.is_placeholder and "FOOTER" in str(s.placeholder_format.type) for s in shapes)}
        pages.append(page)
        key = page["layout"]
        signature = {"title_geometry": title_geometry, "font_sizes": page["font_sizes"]}
        if key in consistency and consistency[key][0] != signature:
            consistency[key][1].append(i)
        else: consistency.setdefault(key, [signature, []])
    inconsistencies = [{"layout": key, "slides": slides} for key, (_, slides) in consistency.items() if slides]
    fatal = out_bounds_count = sum(len(p["out_of_bounds"]) for p in pages)
    overflow_count = sum(len(p["overflow_risks"]) for p in pages); overlap_count = sum(len(p["overlaps"]) for p in pages)
    distorted = [i for p in pages for i in p["images"] if not i["undistorted"]]
    passed = all(x["match"] for x in inheritance) and not (fatal or overflow_count or overlap_count or distorted or inconsistencies)
    report = {"output": output.name, "output_sha256": sha256(output), "status": "passed" if passed else "failed",
              "pages": pages, "inheritance": inheritance, "batch_inconsistencies": inconsistencies,
              "risk_counts": {"out_of_bounds": out_bounds_count, "overflow": overflow_count, "overlap": overlap_count,
                              "distorted_images": len(distorted), "batch_inconsistency": len(inconsistencies)},
              "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat()}
    write_json(out / "format_report.json", report); write_json(out / "inheritance.json", inheritance)
    print(json.dumps({"pages": len(pages), "status": report["status"], "risks": report["risk_counts"]}, ensure_ascii=False)); return report


def pdf_pages(path): return subprocess.check_output(["pdftotext", "-layout", str(path), "-"]).decode("utf-8").rstrip("\f").split("\f")


def render(plan, outdir):
    out = Path(outdir); deck = out / (plan.get("output") or "adapted.pptx"); executable = shutil.which("libreoffice") or shutil.which("soffice")
    if not executable:
        report = {"status": "unverified", "reason": "LibreOffice/soffice unavailable", "pptx_sha256": sha256(deck), "visual_review": "pending"}
        write_json(out / "render_audit.json", report); return report
    profile = out / "lo-profile"; profile.mkdir(exist_ok=True)
    subprocess.run([executable, "-env:UserInstallation=" + profile.resolve().as_uri(), "--headless", "--convert-to", "pdf",
                    "--outdir", str(out), str(deck)], check=True, timeout=120, capture_output=True)
    pdf = out / (deck.stem + ".pdf"); texts = pdf_pages(pdf); prs = Presentation(deck)
    if len(texts) != len(prs.slides): raise ValueError("PDF page count mismatch")
    missing = []
    for i, (slide, page) in enumerate(zip(prs.slides, texts), 1):
        for line in visible_text(slide).splitlines():
            if norm(line) and norm(line) not in norm(page): missing.append([i, line])
    preview_dir = out / "previews"; preview_dir.mkdir(exist_ok=True)
    subprocess.run(["pdftoppm", "-png", "-scale-to", "1440", str(pdf), str(preview_dir / "slide")], check=True, timeout=120, capture_output=True)
    paths = sorted(preview_dir.glob("slide-*.png"), key=lambda p: int(re.search(r"-(\d+)\.png$", p.name).group(1)))
    if len(paths) != len(texts): raise ValueError("preview count mismatch")
    previews = [{"slide": i, "file": f"previews/{p.name}", "sha256": sha256(p)} for i, p in enumerate(paths, 1)]
    report = {"status": "verified" if not missing else "failed", "engine": "LibreOffice/soffice + pdftotext + pdftoppm",
              "pdf": pdf.name, "pages": len(texts), "missing_text": missing, "pdf_sha256": sha256(pdf), "pptx_sha256": sha256(deck),
              "previews": previews, "visual_review": "pending"}
    write_json(out / "render_audit.json", report); print(json.dumps({"status": report["status"], "pages": len(texts), "previews": len(previews)}, ensure_ascii=False)); return report


def make_result(plan, out):
    out = Path(out); render_report = json.loads((out / "render_audit.json").read_text()); format_report = json.loads((out / "format_report.json").read_text())
    technical = render_report.get("status") == "verified" and format_report.get("status") == "passed"
    result = {"case_id": plan.get("case_id"), "case_status": "partial", "technical_status": "passed" if technical else "failed",
              "pptx": plan.get("output") or "adapted.pptx", "adapt_plan": "adapt_plan.json", "design_tokens": "design_tokens.json",
              "evidence_map": "evidence_map.json", "image_map": "image_map.json", "format_report": "format_report.json",
              "inheritance": "inheritance.json", "render_audit": "render_audit.json", "export": render_report.get("pdf"),
              "pages": plan.get("slides") or plan.get("pages") or [],
              "visual_review": {"status": "pending", "reason": "inspect every actual rendered page before completion"}}
    write_json(out / "result.json", result); return result


def self_test():
    root = Path(tempfile.mkdtemp(prefix="ppt-template-v5-")); out = root / "output"; out.mkdir()
    template = root / "template.pptx"; Presentation().save(template); parts = [os.path.basename(str(l.part.partname)) for l in all_layouts(Presentation(template))]
    source = root / "paper.txt"; source.write_text("Study of condition X.\fMethod uses paired measurements.\fYield was 82% under condition X.\fConclusion applies only to condition X.", encoding="utf-8")
    from PIL import Image, ImageDraw
    image = root / "figure.png"; im = Image.new("RGB", (400, 200), "white"); ImageDraw.Draw(im).rectangle((20, 20, 380, 180), outline="#0072B2", width=4); im.save(image)
    evidence = {
        "cover": {"src": "paper", "page": 1, "quote": "Study of condition X."},
        "method": {"src": "paper", "page": 2, "quote": "Method uses paired measurements."},
        "yield": {"src": "paper", "page": 3, "quote": "Yield was 82% under condition X.", "values": ["82%"]},
        "figure": {"src": "paper", "page": 3, "quote": "Yield was 82% under condition X.", "asset_sha256": sha256(image)},
        "conclusion": {"src": "paper", "page": 4, "quote": "Conclusion applies only to condition X."}}
    inspect(template, out); rows = []
    for i, role in enumerate(("cover", "method", "result", "conclusion")):
        row = {"page_type": role, "layout_part": parts[0] if i == 0 else parts[1], "title": role.title(),
               "claim": f"{role} claim", "notes": f"Explain {role}, evidence and transition.",
               "evidence": [{"cover": "cover", "method": "method", "result": "yield", "conclusion": "conclusion"}[role]]}
        if role == "result":
            row.update({"claim": "Yield was 82% under condition X", "bullets": ["Paired measurements"], "expected_values": ["82%"],
                        "images": [{"file": str(image), "box": [5.8, 4.3, 3.5, 2.0], "evidence_ref": "figure", "alt": "Result figure"}]})
        rows.append(row)
    plan = {"case_id": "synthetic", "template": str(template), "output": "adapted.pptx", "sources": {"paper": str(source)},
            "evidence": evidence, "required_page_types": ["cover", "method", "result", "conclusion"], "slides": rows}
    build(plan, out); audited = audit(plan, out); rendered = render(plan, out); result = make_result(plan, out)
    assert audited["status"] == "passed" and rendered["status"] == "verified" and result["case_status"] == "partial"
    checker = Path(__file__).with_name("ppt_check.py")
    def check(): return subprocess.run([sys.executable, str(checker), "--result", str(out / "result.json"), "--outdir", str(out)], capture_output=True, text=True)
    rejected = check(); assert rejected.returncode != 0 and "视觉" in rejected.stdout
    results = {"inheritance_evidence_audit_real_pdf_previews": "PASS", "complete_gated_on_visual_review": "PASS"}
    bad = copy.deepcopy(plan); bad["evidence"]["yield"]["quote"] = "fabricated"
    try: build(bad, root / "badquote"); raise AssertionError("fabricated evidence accepted")
    except ValueError as exc: assert "quote absent" in str(exc)
    results["fabricated_evidence_rejected"] = "PASS"
    bad = copy.deepcopy(plan); bad["evidence"]["figure"]["asset_sha256"] = "0" * 64
    try: build(bad, root / "badimage"); raise AssertionError("wrong image hash accepted")
    except ValueError as exc: assert "image hash" in str(exc)
    results["tampered_image_hash_rejected"] = "PASS"
    bad = copy.deepcopy(plan); bad["required_page_types"] = ["cover", "method", "result", "conclusion", "limitation"]
    try: build(bad, root / "badroles"); raise AssertionError("missing role accepted")
    except ValueError as exc: assert "limitation" in str(exc)
    results["missing_required_page_type_rejected"] = "PASS"
    # Restore clean artifacts, then reject a wrong planned layout.
    modified = copy.deepcopy(plan); modified["slides"][2]["layout_part"] = parts[2]; write_json(out / "adapt_plan.json", modified)
    rejected = check(); assert rejected.returncode != 0 and "计划版式" in rejected.stdout
    results["wrong_slide_layout_rejected"] = "PASS"; write_json(out / "adapt_plan.json", plan)
    # Theme tamper.
    deck = out / "adapted.pptx"; temp = root / "theme_tampered.pptx"
    with zipfile.ZipFile(deck) as zin, zipfile.ZipFile(temp, "w") as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == "ppt/theme/theme1.xml": data += b"<!-- theme tampered -->"
            zout.writestr(item, data)
    shutil.copyfile(temp, deck); rejected = check(); assert rejected.returncode != 0 and "核心" in rejected.stdout
    results["modified_theme_rejected"] = "PASS"
    # Rebuild, then distort image.
    build(plan, out); audit(plan, out); render(plan, out); make_result(plan, out)
    changed = Presentation(deck); picture = next(s for s in changed.slides[2].shapes if hasattr(s, "image")); picture.height = picture.width; changed.save(deck)
    rejected = check(); assert rejected.returncode != 0 and ("拉伸" in rejected.stdout or "图片" in rejected.stdout)
    results["stretched_image_rejected"] = "PASS"
    # Rebuild, then remove expected value.
    build(plan, out); audit(plan, out); render(plan, out); make_result(plan, out)
    changed = Presentation(deck); changed.slides[2].placeholders[1].text = "No value"; changed.save(deck)
    rejected = check(); assert rejected.returncode != 0 and "关键值" in rejected.stdout
    results["missing_key_value_rejected"] = "PASS"
    # Stale render must be caught even before checking visual review.
    rejected = check(); assert rejected.returncode != 0 and "渲染" in rejected.stdout
    results["stale_render_hash_rejected"] = "PASS"
    # Actual overflow risk in a fresh deck.
    overflow_plan = copy.deepcopy(plan); overflow_plan["slides"][1]["bullets"] = ["Long methods text " * 80]
    overflow_out = root / "overflow"; build(overflow_plan, overflow_out); overflow_report = audit(overflow_plan, overflow_out)
    assert overflow_report["status"] == "failed" and overflow_report["risk_counts"]["overflow"] > 0
    results["text_overflow_rejected"] = "PASS"
    # The actual visual defect found in review: image covering a text line must fail automatically.
    image_overlap_plan = copy.deepcopy(plan); image_overlap_plan["slides"][2]["images"][0]["box"] = [5.8, 2.0, 3.5, 2.0]
    image_overlap_out = root / "image_overlap"; build(image_overlap_plan, image_overlap_out)
    image_overlap_report = audit(image_overlap_plan, image_overlap_out)
    assert image_overlap_report["status"] == "failed" and image_overlap_report["risk_counts"]["overlap"] > 0
    results["image_text_overlap_rejected"] = "PASS"
    # Two nonempty text objects overlapping are rejected.
    overlap_plan = copy.deepcopy(plan); overlap_out = root / "overlap"; build(overlap_plan, overlap_out)
    overlap_deck = Presentation(overlap_out / "adapted.pptx"); slide = overlap_deck.slides[1]
    body = slide.placeholders[1]; other = slide.shapes.add_textbox(body.left, body.top, body.width, body.height); other.text = "Overlapping content"
    overlap_deck.save(overlap_out / "adapted.pptx"); overlap_report = audit(overlap_plan, overlap_out)
    assert overlap_report["status"] == "failed" and overlap_report["risk_counts"]["overlap"] > 0
    results["unwaived_text_overlap_rejected"] = "PASS"
    # Restore final clean four-page artifacts for actual external visual review.
    build(plan, out); audit(plan, out); render(plan, out); make_result(plan, out)
    print(json.dumps({"self_test": results, "workspace": str(root)}, ensure_ascii=False, indent=2)); return 0


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--self-test": return self_test()
    if len(sys.argv) < 2: raise SystemExit("expected inspect/build/audit/render or --self-test")
    command = sys.argv[1]
    if command == "inspect": inspect(sys.argv[2], sys.argv[3]); return 0
    plan = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
    if command == "build": build(plan, sys.argv[3]); return 0
    if command == "audit": return 0 if audit(plan, sys.argv[3])["status"] == "passed" else 1
    if command == "render":
        report = render(plan, sys.argv[3]); make_result(plan, sys.argv[3]); return 0 if report["status"] == "verified" else 2
    raise ValueError(command)


if __name__ == "__main__": sys.exit(main())
