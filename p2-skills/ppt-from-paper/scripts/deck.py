#!/usr/bin/env python3
"""Plan-driven academic PowerPoint construction, evidence checks and real rendering.

Commands:
  python deck.py inspect TEMPLATE.pptx
  python deck.py extract PAPER.pdf pages.json
  python deck.py build slide_plan.json /app/output
  python deck.py render /app/output
  python deck.py --self-test

Requires python-pptx. PDF text extraction uses pdftotext; rendering uses LibreOffice/soffice.
"""
import argparse, copy, datetime, hashlib, json, os, re, shutil, subprocess, sys, tempfile, unicodedata
from pathlib import Path
import pptx
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.enum.text import MSO_AUTO_SIZE


def norm(text):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", str(text or ""))).replace("−", "-")


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save_json(path, obj):
    Path(path).write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def source_pages(path):
    path = str(path)
    if Path(path).suffix.lower() != ".pdf":
        return Path(path).read_text(encoding="utf-8-sig").split("\f")
    data = subprocess.check_output(["pdftotext", "-layout", path, "-"])
    return data.decode("utf-8").rstrip("\f").split("\f")


def all_layouts(prs):
    return [layout for master in prs.slide_masters for layout in master.slide_layouts]


def describe_shapes(slide):
    return [{"id": s.shape_id, "name": s.name,
             "placeholder": s.placeholder_format.idx if s.is_placeholder else None,
             "box_inches": [round((v or 0) / 914400, 3) for v in (s.left, s.top, s.width, s.height)],
             "text": getattr(s, "text", "")[:160]} for s in slide.shapes]


def inspect(path):
    prs = Presentation(path)
    report = {"size_inches": [prs.slide_width / 914400, prs.slide_height / 914400],
              "layouts": [{"index": i, "name": l.name, "shapes": describe_shapes(l)} for i, l in enumerate(all_layouts(prs))],
              "slides": [{"slide": i, "layout": s.slide_layout.name, "shapes": describe_shapes(s)} for i, s in enumerate(prs.slides, 1)]}
    print(json.dumps(report, ensure_ascii=False, indent=2))


def put_text(shape, text, size=None):
    tf = shape.text_frame
    tf.clear()
    tf.word_wrap = True
    tf.auto_size = MSO_AUTO_SIZE.NONE
    for i, line in enumerate(str(text).split("\n")):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        run = p.add_run(); run.text = line
        if size:
            run.font.size = Pt(size)
            p.font.size = Pt(size)


def select_layout(prs, row):
    layouts = all_layouts(prs)
    if row.get("layout_name"):
        matches = [l for l in layouts if l.name == row["layout_name"]]
        if len(matches) != 1:
            raise ValueError(f"ambiguous or missing layout_name: {row['layout_name']}")
        return matches[0]
    index = int(row.get("layout", 1))
    if not 0 <= index < len(layouts):
        raise ValueError(f"layout index out of range: {index}")
    return layouts[index]


def validate_evidence(row, pages_by_source, slide_no):
    if not row.get("evidence"):
        raise ValueError(f"slide {slide_no}: missing evidence")
    for evidence in row["evidence"]:
        src, page = evidence.get("src"), evidence.get("page")
        if src not in pages_by_source:
            raise ValueError(f"slide {slide_no}: unknown source {src}")
        pages = pages_by_source[src]
        if not isinstance(page, int) or not 1 <= page <= len(pages):
            raise ValueError(f"slide {slide_no}: invalid physical page {page}")
        quote = evidence.get("quote") or ""
        if not norm(quote) or norm(quote) not in norm(pages[page - 1]):
            raise ValueError(f"slide {slide_no}: quote absent from {src} page {page}")
        for value in evidence.get("values") or []:
            if norm(value) not in norm(quote) and norm(value) not in norm(pages[page - 1]):
                raise ValueError(f"slide {slide_no}: value {value} absent from evidence page")


def build(plan, outdir):
    out = Path(outdir); out.mkdir(parents=True, exist_ok=True)
    base = str(Path(plan["base"]).resolve())
    prs = Presentation(base)
    original = list(prs.slides)
    original_ids = list(prs.slides._sldIdLst)
    used, order, records, warnings = set(), [], [], []
    pages_by_source = {key: source_pages(path) for key, path in (plan.get("sources") or {}).items()}
    for slide_no, row in enumerate(plan.get("slides") or plan.get("pages") or [], 1):
        validate_evidence(row, pages_by_source, slide_no)
        if not norm(row.get("notes")) or norm(row.get("notes")) == norm(row.get("claim")):
            raise ValueError(f"slide {slide_no}: notes missing or merely repeat the claim")
        if "reuse" in row:
            index = int(row["reuse"]) - 1
            if not 0 <= index < len(original) or index in used:
                raise ValueError(f"slide {slide_no}: invalid/duplicate reuse")
            slide = original[index]; used.add(index); order.append(original_ids[index])
        else:
            slide = prs.slides.add_slide(select_layout(prs, row)); order.append(prs.slides._sldIdLst[-1])
        touched = []
        fill = row.get("fill") or {}
        if not fill:
            if slide.shapes.title is not None:
                put_text(slide.shapes.title, row.get("title") or row.get("claim"))
            body_text = "\n".join([row.get("claim", "")] + list(row.get("bullets") or []))
            candidates = [s for s in slide.placeholders if s != slide.shapes.title]
            if candidates:
                put_text(candidates[0], body_text)
                touched.append(candidates[0])
        by_id = {str(s.shape_id): s for s in slide.shapes}
        for key, text in fill.items():
            shape = by_id[key[1:]] if str(key).startswith("#") else slide.placeholders[int(key)]
            put_text(shape, text, (row.get("font_sizes") or {}).get(key))
            touched.append(shape)
        for obj in row.get("add_text") or []:
            x, y, w, h = [Inches(x) for x in obj["box"]]
            shape = slide.shapes.add_textbox(x, y, w, h)
            put_text(shape, obj["text"], obj.get("pt")); touched.append(shape)
        for obj in row.get("images") or []:
            x, y, w, h = [Inches(x) for x in obj["box"]]
            picture = slide.shapes.add_picture(obj["file"], x, y, width=w)
            if picture.height > h:
                picture.width = int(picture.width * h / picture.height); picture.height = h
            picture.left = x + (w - picture.width) // 2; picture.top = y + (h - picture.height) // 2
            picture._element.nvPicPr.cNvPr.set("descr", obj.get("alt") or obj.get("source") or "paper figure")
            touched.append(picture)
        for i, shape in enumerate(touched):
            if shape.left < 0 or shape.top < 0 or shape.left + shape.width > prs.slide_width + 500 or shape.top + shape.height > prs.slide_height + 500:
                warnings.append([slide_no, "out_of_bounds", shape.name])
            for other in touched[:i]:
                overlap_x = min(shape.left + shape.width, other.left + other.width) - max(shape.left, other.left)
                overlap_y = min(shape.top + shape.height, other.top + other.height) - max(shape.top, other.top)
                if overlap_x > 18000 and overlap_y > 18000:
                    warnings.append([slide_no, "overlap", shape.name, other.name])
        refs = [f"{e['src']} p.{e['page']} {e.get('loc', '')}".strip() for e in row["evidence"]]
        slide.notes_slide.notes_text_frame.text = row["notes"] + "\n" + "\n".join(refs)
        records.append(dict(row, slide=slide_no, actual_layout=slide.slide_layout.name))
    sequence = prs.slides._sldIdLst
    for el in list(sequence):
        sequence.remove(el)
    for i, el in enumerate(original_ids):
        if i not in used:
            pr.part.drop_rel(el.rId)
    for el in order:
        sequence.append(el)
    expected_count = plan.get("count", len(records))
    if expected_count != len(records):
        raise ValueError(f"slide count {len(records)} != required {expected_count}")
    total_seconds = sum(int(r.get("seconds", 0)) for r in records)
    if plan.get("budget_seconds") and total_seconds > int(plan["budget_seconds"]):
        raise ValueError("presentation time exceeds budget")
    output_name = plan.get("output") or "talk.pptx"
    destination = out / output_name
    if destination.resolve() == Path(base):
        raise ValueError("refusing to overwrite the input template")
    prs.save(destination)
    check = Presentation(destination)
    if len(check.slides) != len(records):
        raise ValueError("readback slide count mismatch")
    for record, slide in zip(records, check.slides):
        visible = "\n".join(getattr(shape, "text", "") for shape in slide.shapes)
        values = list(record.get("values") or [])
        for evidence in record["evidence"]:
            values.extend(evidence.get("values") or [])
        for value in values:
            if norm(value) not in norm(visible):
                raise ValueError(f"slide {record['slide']}: value {value} absent from editable slide text")
        if record["notes"] not in slide.notes_slide.notes_text_frame.text:
            raise ValueError(f"slide {record['slide']}: notes readback failed")
        record["visible"] = visible
    save_json(out / "evidence.json", records)
    save_json(out / "slide_plan.json", plan)
    audit = {"case_id": plan.get("case_id"), "seconds": total_seconds, "warnings": warnings,
             "input_sha256": {path: sha256(path) for path in [base, *(plan.get("sources") or {}).values()]},
             "output_sha256": sha256(destination), "python": sys.version, "python_pptx": pptx.__version__,
             "utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
             "render": {"status": "pending"}}
    save_json(out / "audit.json", audit)
    print(json.dumps({"pptx": str(destination), "slides": len(records), "warnings": warnings}, ensure_ascii=False, indent=2))
    return 0


def render(outdir):
    out = Path(outdir).resolve()
    audit = json.loads((out / "audit.json").read_text(encoding="utf-8"))
    plan = json.loads((out / "slide_plan.json").read_text(encoding="utf-8"))
    deck = out / (plan.get("output") or "talk.pptx")
    if sha256(deck) != audit["output_sha256"]:
        raise ValueError("deck changed after build; rebuild before rendering")
    executable = shutil.which("libreoffice") or shutil.which("soffice")
    if not executable:
        audit["render"] = {"status": "unverified", "reason": "LibreOffice/soffice unavailable"}
        save_json(out / "audit.json", audit)
        print(json.dumps(audit["render"], ensure_ascii=False)); return 2
    with tempfile.TemporaryDirectory(prefix="deck-render-") as temp:
        subprocess.run([executable, "-env:UserInstallation=" + Path(temp).resolve().as_uri(),
                        "--headless", "--convert-to", "pdf", "--outdir", temp, str(deck)], check=True, timeout=120)
        generated = Path(temp) / (deck.stem + ".pdf")
        pages = source_pages(generated)
        records = json.loads((out / "evidence.json").read_text(encoding="utf-8"))
        if len(pages) != len(records):
            raise ValueError("rendered PDF page count differs from deck")
        missing = []
        for record, page in zip(records, pages):
            for line in record["visible"].splitlines():
                if norm(line) and norm(line) not in norm(page):
                    missing.append([record["slide"], line])
        pdf_out = out / (deck.stem + ".pdf")
        shutil.copyfile(generated, pdf_out)
        audit["render"] = {"status": "verified" if not missing else "failed",
                           "engine": subprocess.check_output([executable, "--version"], text=True).strip(),
                           "pdf": pdf_out.name, "pdf_sha256": sha256(pdf_out), "pages": len(pages), "missing_text": missing}
        save_json(out / "audit.json", audit)
        print(json.dumps(audit["render"], ensure_ascii=False, indent=2))
        return 0 if not missing else 1


def self_test():
    root = Path(tempfile.mkdtemp(prefix="paper-ppt-v4-")); out = root / "output"
    source = root / "paper.txt"
    source.write_text("We investigate condition X and describe the method in Fig. 1.\fThe yield was 82% under condition X; see Fig. 2b.", encoding="utf-8")
    template = root / "template.pptx"; Presentation().save(template)
    plan = {"case_id": "synthetic", "base": str(template), "sources": {"paper": str(source)},
            "count": 2, "budget_seconds": 120, "slides": [
                {"title": "Study question", "claim": "We tested condition X", "role": "method", "layout": 1,
                 "seconds": 40, "notes": "Explain the comparison and transition to results.",
                 "evidence": [{"src": "paper", "page": 1, "loc": "Fig. 1", "quote": "describe the method in Fig. 1"}]},
                {"title": "Yield under X", "claim": "Yield was measured under condition X", "role": "result", "layout": 1,
                 "seconds": 50, "bullets": ["Yield was 82% under condition X"],
                 "notes": "Read Fig. 2b and state the experimental condition.",
                 "evidence": [{"src": "paper", "page": 2, "loc": "Fig. 2b", "quote": "The yield was 82% under condition X", "values": ["82%"]}]}]}
    plan_path = root / "plan.json"; save_json(plan_path, plan)
    results = {}
    assert build(plan, out) == 0
    results["editable_build_and_source_evidence"] = "PASS"
    renderer_available = bool(shutil.which("libreoffice") or shutil.which("soffice"))
    render_code = render(out)
    audit = json.loads((out / "audit.json").read_text(encoding="utf-8"))
    if renderer_available:
        assert render_code == 0 and audit["render"]["status"] == "verified"
        results["real_pdf_render"] = "PASS"
    else:
        assert render_code == 2 and audit["render"]["status"] == "unverified"
        results["renderer_absence_honestly_flagged"] = "PASS"
    result = {"case_id": "synthetic", "case_status": "complete" if renderer_available else "partial",
              "pptx": str(out / "talk.pptx"), "slide_plan": str(out / "slide_plan.json"),
              "audit": str(out / "audit.json"), "pages": [{"title": r.get("title"), "evidence": r["evidence"]} for r in plan["slides"]],
              "export": str(out / "talk.pdf") if renderer_available else None}
    save_json(out / "result.json", result)
    checker = Path(__file__).with_name("ppt_check.py")
    checked = subprocess.run([sys.executable, str(checker), "--result", str(out / "result.json"), "--outdir", str(out)], capture_output=True, text=True)
    assert checked.returncode == 0, checked.stdout
    results["independent_contract_and_evidence_check"] = "PASS"
    bad = copy.deepcopy(plan); bad["slides"][1]["evidence"][0]["quote"] = "fabricated quote"
    try:
        build(bad, root / "bad_quote"); raise AssertionError("wrong quote accepted")
    except ValueError as exc:
        assert "quote absent" in str(exc)
    results["fabricated_quote_rejected"] = "PASS"
    bad = copy.deepcopy(plan); bad["slides"][1]["bullets"] = ["No numerical result shown"]
    try:
        build(bad, root / "bad_value"); raise AssertionError("missing value accepted")
    except ValueError as exc:
        assert "absent from editable slide text" in str(exc)
    results["missing_editable_value_rejected"] = "PASS"
    bad = copy.deepcopy(plan); bad["slides"][0]["notes"] = bad["slides"][0]["claim"]
    try:
        build(bad, root / "bad_notes"); raise AssertionError("repeated notes accepted")
    except ValueError as exc:
        assert "notes" in str(exc)
    results["repeated_claim_notes_rejected"] = "PASS"
    print(json.dumps({"self_test": results, "workspace": str(root)}, ensure_ascii=False, indent=2))
    return 0


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--self-test":
        return self_test()
    if len(sys.argv) < 2:
        raise SystemExit("expected inspect/extract/build/render or --self-test")
    command = sys.argv[1]
    if command == "inspect":
        inspect(sys.argv[2]); return 0
    if command == "extract":
        save_json(sys.argv[3], {str(i): text for i, text in enumerate(source_pages(sys.argv[2]), 1)}); return 0
    if command == "build":
        return build(json.loads(Path(sys.argv[2]).read_text(encoding="utf-8")), sys.argv[3])
    if command == "render":
        return render(sys.argv[2])
    raise ValueError(command)


if __name__ == "__main__":
    sys.exit(main())
