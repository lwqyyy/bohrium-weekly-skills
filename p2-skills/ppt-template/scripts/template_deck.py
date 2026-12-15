#!/usr/bin/env python3
"""Executable academic template adaptation: inspect/build/audit/render and self-test.

python template_deck.py inspect TEMPLATE.pptx /app/output
python template_deck.py build adapt_plan.json /app/output
python template_deck.py audit adapt_plan.json /app/output
python template_deck.py render adapt_plan.json /app/output
python template_deck.py --self-test
"""
import argparse, collections, datetime, hashlib, json, os, re, shutil, subprocess, sys, tempfile, unicodedata, zipfile
from pathlib import Path
import xml.etree.ElementTree as ET
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.enum.text import MSO_AUTO_SIZE

A = "http://schemas.openxmlformats.org/drawingml/2006/main"


def write_json(path, obj):
    Path(path).write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def norm(text):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", str(text or "")))


def template_parts(path):
    z = zipfile.ZipFile(path)
    selected = (r"ppt/slideMasters/[^/]+\.xml", r"ppt/slideLayouts/[^/]+\.xml", r"ppt/theme/[^/]+\.xml")
    return {name: hashlib.sha256(z.read(name)).hexdigest() for name in z.namelist()
            if any(re.fullmatch(pattern, name) for pattern in selected)}


def all_layouts(prs):
    return [layout for master in prs.slide_masters for layout in master.slide_layouts]


def put_text(shape, text, size=None):
    tf = shape.text_frame; tf.clear(); tf.word_wrap = True; tf.auto_size = MSO_AUTO_SIZE.NONE
    for i, line in enumerate(str(text).split("\n")):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        run = p.add_run(); run.text = line
        if size:
            run.font.size = Pt(size)


def inspect(template, outdir):
    prs = Presentation(template)
    layouts = []
    for i, layout in enumerate(all_layouts(prs)):
        placeholders = [{"idx": s.placeholder_format.idx, "type": str(s.placeholder_format.type),
                         "box_inches": [round((v or 0) / 914400, 3) for v in (s.left, s.top, s.width, s.height)]}
                        for s in layout.placeholders]
        layouts.append({"index": i, "name": layout.name, "part": os.path.basename(str(layout.part.partname)),
                        "placeholders": placeholders})
    theme = {}
    z = zipfile.ZipFile(template)
    theme_names = [n for n in z.namelist() if re.fullmatch(r"ppt/theme/theme\d+\.xml", n)]
    if theme_names:
        root = ET.fromstring(z.read(theme_names[0]))
        for role in ("majorFont", "minorFont"):
            font = root.find(f".//{{{A}}}{role}/{{{A}}}latin")
            if font is not None:
                theme[role] = font.get("typeface")
        colors = {}
        scheme = root.find(f".//{{{A}}}clrScheme")
        if scheme is not None:
            for child in scheme:
                color = next(iter(child), None)
                if color is not None:
                    colors[local_name(child.tag)] = color.get("val") or color.get("lastClr")
        theme["colors"] = colors
    tokens = {"template": str(Path(template).resolve()), "template_sha256": sha256(template),
              "size_inches": [prs.slide_width / 914400, prs.slide_height / 914400],
              "layouts": layouts, "theme": theme}
    write_json(Path(outdir) / "design_tokens.json", tokens)
    print(json.dumps(tokens, ensure_ascii=False, indent=2))
    return tokens


def local_name(tag):
    return tag.rsplit("}", 1)[-1]


def build(plan, outdir):
    out = Path(outdir); out.mkdir(parents=True, exist_ok=True)
    prs = Presentation(plan["template"])
    layouts = all_layouts(prs)
    by_part = {os.path.basename(str(l.part.partname)): l for l in layouts}
    for slide_id in list(prs.slides._sldIdLst):
        prs.part.drop_rel(slide_id.rId); prs.slides._sldIdLst.remove(slide_id)
    for i, row in enumerate(plan.get("slides") or plan.get("pages") or [], 1):
        part = row.get("layout_part")
        if part not in by_part:
            raise ValueError(f"slide {i}: layout_part absent from template: {part}")
        slide = prs.slides.add_slide(by_part[part])
        fill = row.get("fill") or {}
        if not fill:
            if slide.shapes.title is not None:
                put_text(slide.shapes.title, row.get("title") or row.get("claim") or row.get("page_type"))
            candidates = [s for s in slide.placeholders if s != slide.shapes.title]
            if candidates:
                put_text(candidates[0], "\n".join([row.get("claim", "")] + list(row.get("bullets") or [])))
        by_id = {str(s.shape_id): s for s in slide.shapes}
        for key, text in fill.items():
            shape = by_id[key[1:]] if str(key).startswith("#") else slide.placeholders[int(key)]
            put_text(shape, text, (row.get("font_sizes") or {}).get(key))
        for obj in row.get("images") or []:
            x, y, w, h = [Inches(float(v)) for v in obj["box"]]
            picture = slide.shapes.add_picture(obj["file"], x, y, width=w)
            if picture.height > h:
                picture.width = int(picture.width * h / picture.height); picture.height = h
            picture.left = x + (w - picture.width) // 2; picture.top = y + (h - picture.height) // 2
            picture._element.nvPicPr.cNvPr.set("descr", obj.get("source") or obj.get("alt") or "source figure")
        slide.notes_slide.notes_text_frame.text = row.get("notes") or "Explain the slide and its evidence."
    output = out / (plan.get("output") or "adapted.pptx")
    if output.resolve() == Path(plan["template"]).resolve():
        raise ValueError("refusing to overwrite template")
    prs.save(output)
    check = Presentation(output)
    if len(check.slides) != len(plan.get("slides") or plan.get("pages") or []):
        raise ValueError("slide readback count mismatch")
    for i, (row, slide) in enumerate(zip(plan.get("slides") or plan.get("pages") or [], check.slides), 1):
        visible = "\n".join(getattr(s, "text", "") for s in slide.shapes)
        for value in row.get("expected_values") or []:
            if str(value) not in visible:
                raise ValueError(f"slide {i}: expected value absent: {value}")
    write_json(out / "adapt_plan.json", plan)
    print(json.dumps({"pptx": str(output), "slides": len(check.slides)}, ensure_ascii=False))
    return output


def audit(plan, outdir):
    out = Path(outdir); output = out / (plan.get("output") or "adapted.pptx")
    prs = Presentation(output)
    source_parts = template_parts(plan["template"]); output_parts = template_parts(output)
    part_rows = [{"part": p, "match": output_parts.get(p) == h} for p, h in source_parts.items()]
    pages = []
    for i, (row, slide) in enumerate(zip(plan.get("slides") or plan.get("pages") or [], prs.slides), 1):
        fonts, sizes, image_rows, shapes = [], [], [], list(slide.shapes)
        for shape in shapes:
            if getattr(shape, "has_text_frame", False):
                for paragraph in shape.text_frame.paragraphs:
                    for run in paragraph.runs:
                        if run.font.name: fonts.append(run.font.name)
                        if run.font.size: sizes.append(round(run.font.size.pt, 2))
            if hasattr(shape, "image"):
                original = shape.image.size[0] / shape.image.size[1]
                shown = shape.width / shape.height
                image_rows.append({"name": shape.name, "original_ratio": original, "shown_ratio": shown,
                                   "undistorted": abs(shown / original - 1) <= 0.02})
        bounds = [s.name for s in shapes if s.left < 0 or s.top < 0 or s.left + s.width > prs.slide_width + 500 or s.top + s.height > prs.slide_height + 500]
        overlaps = []
        for j, shape in enumerate(shapes):
            for other in shapes[:j]:
                ox = min(shape.left + shape.width, other.left + other.width) - max(shape.left, other.left)
                oy = min(shape.top + shape.height, other.top + other.height) - max(shape.top, other.top)
                if ox > 18000 and oy > 18000:
                    overlaps.append([shape.name, other.name])
        pages.append({"slide": i, "page_type": row.get("page_type") or row.get("role"),
                      "layout": os.path.basename(str(slide.slide_layout.part.partname)),
                      "fonts": sorted(set(fonts)) or ["theme-inherited"], "font_sizes": sorted(set(sizes)),
                      "expected_values": row.get("expected_values") or [], "images": image_rows,
                      "out_of_bounds": bounds, "overlaps": overlaps})
    report = {"output": output.name, "output_sha256": sha256(output), "pages": pages,
              "inheritance": part_rows, "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat()}
    write_json(out / "format_report.json", report)
    write_json(out / "inheritance.json", part_rows)
    print(json.dumps({"pages": len(pages), "inheritance_pass": all(x["match"] for x in part_rows)}, ensure_ascii=False))
    return report


def pdf_pages(path):
    return subprocess.check_output(["pdftotext", "-layout", str(path), "-"]).decode("utf-8").rstrip("\f").split("\f")


def render(plan, outdir):
    out = Path(outdir); deck = out / (plan.get("output") or "adapted.pptx")
    executable = shutil.which("libreoffice") or shutil.which("soffice")
    if not executable:
        report = {"status": "unverified", "reason": "LibreOffice/soffice unavailable"}
        write_json(out / "render_audit.json", report); return report
    profile = out / "lo-profile"; profile.mkdir(exist_ok=True)
    subprocess.run([executable, "-env:UserInstallation=" + profile.resolve().as_uri(), "--headless", "--convert-to", "pdf",
                    "--outdir", str(out), str(deck)], check=True, timeout=120, capture_output=True)
    pdf = out / (deck.stem + ".pdf")
    texts = pdf_pages(pdf)
    prs = Presentation(deck); rows = plan.get("slides") or plan.get("pages") or []
    if len(texts) != len(prs.slides):
        raise ValueError("PDF page count mismatch")
    missing = []
    for i, (slide, page) in enumerate(zip(prs.slides, texts), 1):
        visible = "\n".join(getattr(s, "text", "") for s in slide.shapes)
        for line in visible.splitlines():
            if norm(line) and norm(line) not in norm(page):
                missing.append([i, line])
    report = {"status": "verified" if not missing else "failed", "engine": "LibreOffice/soffice + pdftotext",
              "pdf": pdf.name, "pages": len(texts), "missing_text": missing,
              "pdf_sha256": sha256(pdf), "pptx_sha256": sha256(deck)}
    write_json(out / "render_audit.json", report)
    print(json.dumps(report, ensure_ascii=False))
    return report


def make_result(plan, out):
    out = Path(out); render_report = json.loads((out / "render_audit.json").read_text())
    complete = render_report.get("status") == "verified"
    result = {"case_id": plan.get("case_id"), "case_status": "complete" if complete else "partial",
              "pptx": plan.get("output") or "adapted.pptx", "adapt_plan": "adapt_plan.json",
              "design_tokens": "design_tokens.json", "format_report": "format_report.json",
              "inheritance": "inheritance.json", "render_audit": "render_audit.json",
              "export": render_report.get("pdf"), "pages": plan.get("slides") or plan.get("pages") or []}
    write_json(out / "result.json", result)
    return result


def self_test():
    root = Path(tempfile.mkdtemp(prefix="ppt-template-v4-")); out = root / "output"; out.mkdir()
    template = root / "template.pptx"; prs = Presentation(); prs.save(template)
    parts = [os.path.basename(str(l.part.partname)) for l in all_layouts(Presentation(template))]
    from PIL import Image
    image = root / "figure.png"; Image.new("RGB", (400, 200), "white").save(image)
    inspect(template, out)
    rows = []
    for i, role in enumerate(("cover", "method", "result", "conclusion")):
        row = {"page_type": role, "layout_part": parts[0] if i == 0 else parts[1], "title": role.title(),
               "claim": f"{role} claim", "notes": f"Explain {role} and transition.", "evidence": "synthetic source"}
        if role == "result":
            row["bullets"] = ["Yield was 82%"]; row["expected_values"] = ["82%"]
            row["images"] = [{"file": str(image), "box": [1, 3.2, 4, 2], "source": "synthetic figure"}]
        rows.append(row)
    plan = {"case_id": "synthetic", "template": str(template), "output": "adapted.pptx", "slides": rows}
    results = {}
    build(plan, out); audit(plan, out); rendered = render(plan, out); make_result(plan, out)
    assert rendered["status"] == "verified"
    checker = Path(__file__).with_name("ppt_check.py")
    def check():
        return subprocess.run([sys.executable, str(checker), "--result", str(out / "result.json"), "--outdir", str(out)], capture_output=True, text=True)
    passed = check(); assert passed.returncode == 0, passed.stdout
    results["inheritance_auto_audit_and_real_pdf"] = "PASS"
    modified = copy_plan = json.loads(json.dumps(plan)); modified["slides"][2]["layout_part"] = parts[2]
    write_json(out / "adapt_plan.json", modified)
    rejected = check(); assert rejected.returncode != 0 and "计划版式" in rejected.stdout, rejected.stdout
    results["wrong_slide_layout_rejected"] = "PASS"; write_json(out / "adapt_plan.json", plan)
    deck = out / "adapted.pptx"; temp = root / "theme_tampered.pptx"
    with zipfile.ZipFile(deck) as zin, zipfile.ZipFile(temp, "w") as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == "ppt/theme/theme1.xml": data += b"<!-- theme tampered -->"
            zout.writestr(item, data)
    shutil.copyfile(temp, deck)
    rejected = check(); assert rejected.returncode != 0 and "核心" in rejected.stdout, rejected.stdout
    results["modified_theme_rejected"] = "PASS"
    build(plan, out); audit(plan, out); render(plan, out); make_result(plan, out)
    changed = Presentation(deck); picture = next(s for s in changed.slides[2].shapes if hasattr(s, "image")); picture.height = picture.width
    changed.save(deck)
    rejected = check(); assert rejected.returncode != 0 and "拉伸" in rejected.stdout, rejected.stdout
    results["stretched_image_rejected"] = "PASS"
    build(plan, out); audit(plan, out); render(plan, out); make_result(plan, out)
    changed = Presentation(deck); changed.slides[2].placeholders[1].text = "No value"; changed.save(deck)
    rejected = check(); assert rejected.returncode != 0 and "关键值" in rejected.stdout, rejected.stdout
    results["missing_key_value_rejected"] = "PASS"
    build(plan, out); audit(plan, out); render(plan, out); make_result(plan, out)
    one = Presentation(); s = one.slides.add_slide(one.slide_layouts[1]); s.shapes.title.text = "One"; one.save(root / "one.pptx")
    subprocess.run(["libreoffice", "--headless", "--convert-to", "pdf", "--outdir", str(root), str(root / "one.pptx")], check=True, capture_output=True)
    shutil.copyfile(root / "one.pdf", out / "adapted.pdf")
    rejected = check(); assert rejected.returncode != 0 and "PDF 页数" in rejected.stdout, rejected.stdout
    results["pdf_page_mismatch_rejected"] = "PASS"
    print(json.dumps({"self_test": results, "workspace": str(root)}, ensure_ascii=False, indent=2))
    return 0


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--self-test":
        return self_test()
    if len(sys.argv) < 2:
        raise SystemExit("expected inspect/build/audit/render or --self-test")
    command = sys.argv[1]
    if command == "inspect":
        inspect(sys.argv[2], sys.argv[3]); return 0
    plan = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
    if command == "build": build(plan, sys.argv[3]); return 0
    if command == "audit": audit(plan, sys.argv[3]); return 0
    if command == "render": return 0 if render(plan, sys.argv[3])["status"] == "verified" else 2
    raise ValueError(command)


if __name__ == "__main__":
    sys.exit(main())
