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
import argparse, ast, copy, datetime, hashlib, json, math, operator, os, re, shutil, subprocess, sys, tempfile, unicodedata, zipfile
from pathlib import Path
import pptx
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.enum.text import MSO_AUTO_SIZE

SAFE_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
            ast.Div: operator.truediv, ast.Pow: operator.pow, ast.Mod: operator.mod}
SAFE_FUNCS = {"abs": abs, "sqrt": math.sqrt, "log": math.log, "log10": math.log10,
              "exp": math.exp, "pow": pow, "min": min, "max": max, "round": round}
RESULT_ROLES = {"result", "results", "finding", "conclusion"}
OWN_KINDS = {"own_experiment", "own_method", "derived"}
KINDS = OWN_KINDS | {"background", "cited_work", "schematic", "author_interpretation"}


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


def pdf_page_size(path, page):
    out = subprocess.check_output(["pdfinfo", "-f", str(page), "-l", str(page), str(path)], text=True)
    for line in out.splitlines():
        if re.search(r"Page\s+\d+\s+size:|Page size:", line):
            match = re.findall(r"[\d.]+", line.split(":", 1)[1])
            if len(match) >= 2:
                return float(match[0]), float(match[1])
    raise ValueError(f"pdfinfo gave no page size for {path} page {page}")


def crop_pdf(path, page, bbox, out, dpi=300):
    """Crop one PDF page in native PDF points (bottom-left origin) to a PNG."""
    path, out = str(path), str(out)
    if Path(out).suffix.lower() != ".png": raise ValueError("crop output must be .png")
    width, height = pdf_page_size(path, int(page))
    x0, y0, x1, y1 = [float(v) for v in bbox]
    if not (0 <= x0 < x1 <= width + 1 and 0 <= y0 < y1 <= height + 1):
        raise ValueError(f"bbox {bbox} outside page {width}x{height} pts")
    scale = float(dpi) / 72.0
    x = max(0, int(round(x0 * scale))); wpx = int(round((x1 - x0) * scale))
    y = max(0, int(round((height - y1) * scale))); hpx = int(round((y1 - y0) * scale))
    if wpx < 1 or hpx < 1: raise ValueError("crop region too small")
    root = str(Path(out).with_suffix(""))
    subprocess.run(["pdftoppm", "-f", str(page), "-l", str(page), "-r", str(dpi), "-png",
                    "-x", str(x), "-y", str(y), "-W", str(wpx), "-H", str(hpx),
                    "-singlefile", path, root], check=True, capture_output=True, text=True)
    if not os.path.isfile(out) or os.path.getsize(out) == 0:
        raise ValueError("crop produced no output PNG")
    return {"source": path, "page": int(page), "bbox": bbox, "dpi": int(dpi), "sha256": sha256(out)}


def safe_eval(expr, inputs):
    tree = ast.parse(str(expr), mode="eval")
    def ev(node):
        if isinstance(node, ast.Expression): return ev(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)): return float(node.value)
        if isinstance(node, ast.Name):
            if node.id not in inputs: raise ValueError(f"unknown derived input: {node.id}")
            return float(inputs[node.id])
        if isinstance(node, ast.BinOp) and type(node.op) in SAFE_OPS:
            return SAFE_OPS[type(node.op)](ev(node.left), ev(node.right))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            value = ev(node.operand); return value if isinstance(node.op, ast.UAdd) else -value
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in SAFE_FUNCS:
            return SAFE_FUNCS[node.func.id](*[ev(a) for a in node.args])
        raise ValueError(f"unsupported derived expression node: {type(node).__name__}")
    return ev(tree)


def round_derived(value, rounding):
    if rounding is None: return value
    if isinstance(rounding, int): return round(value, rounding)
    if rounding == "significant":
        if value == 0: return 0.0
        sig = 3
        return round(value, sig - int(math.floor(math.log10(abs(value)))) - 1)
    raise ValueError(f"unsupported rounding: {rounding}")


def value_text(value):
    if isinstance(value, dict): return str(value.get("raw") or value.get("text") or value.get("value") or "")
    return str(value)


def core_parts(path):
    result = {}
    with zipfile.ZipFile(path) as z:
        for name in z.namelist():
            if re.match(r"ppt/(slideMasters|slideLayouts|theme)/", name):
                result[name] = hashlib.sha256(z.read(name)).hexdigest()
    return result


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
        kind = evidence.get("kind")
        if kind and kind not in KINDS:
            raise ValueError(f"slide {slide_no}: unknown evidence kind {kind}")
        for value in evidence.get("values") or []:
            text = value_text(value)
            if norm(text) not in norm(quote) and norm(text) not in norm(pages[page - 1]):
                raise ValueError(f"slide {slide_no}: value {text} absent from evidence page")
    for derived in row.get("derived") or []:
        expression = derived.get("expression"); inputs = derived.get("inputs") or {}
        if not expression or "value" not in derived:
            raise ValueError(f"slide {slide_no}: derived entry needs expression, inputs and value")
        try:
            computed = safe_eval(expression, inputs)
            declared = float(derived["value"])
            computed = round_derived(computed, derived.get("rounding"))
            if round_derived(declared, derived.get("rounding")) != computed:
                raise ValueError(f"slide {slide_no}: derived value {derived['value']} != recomputed {computed}")
        except ValueError as exc:
            raise ValueError(f"slide {slide_no}: derived check failed: {exc}")


def validate_kinds(row, slide_no):
    role = str(row.get("role") or "").lower()
    kinds = [e.get("kind") for e in row.get("evidence") or [] if e.get("kind")]
    if role in RESULT_ROLES and kinds and not any(k in OWN_KINDS for k in kinds):
        raise ValueError(f"slide {slide_no}: {role} role has only {sorted(set(kinds))} evidence, none from this paper's experiment/method/derivation")


def validate_narrative(plan, records):
    required = [str(r).lower() for r in plan.get("required_roles") or []]
    roles = [str(r.get("role") or "").lower() for r in records]
    missing = [r for r in required if r not in roles]
    if missing:
        raise ValueError(f"missing required narrative roles: {missing}")
    claims = [norm(r.get("claim") or r.get("title")) for r in records]
    if any(not claim for claim in claims):
        raise ValueError("every slide needs a non-empty title or claim")
    if len(set(claims)) != len(claims):
        raise ValueError("duplicate slide claims/titles break the narrative")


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
        validate_kinds(row, slide_no)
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
            if obj.get("provenance") and obj["provenance"].get("sha256"):
                actual = sha256(obj["file"])
                if actual != obj["provenance"]["sha256"]:
                    raise ValueError(f"slide {slide_no}: image {obj['file']} hash differs from declared provenance")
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
    validate_narrative(plan, records)
    sequence = prs.slides._sldIdLst
    for el in list(sequence):
        sequence.remove(el)
    for i, el in enumerate(original_ids):
        if i not in used:
            prs.part.drop_rel(el.rId)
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
        for derived in record.get("derived") or []:
            values.append(str(derived.get("value")))
        for value in values:
            if norm(value_text(value)) not in norm(visible):
                raise ValueError(f"slide {record['slide']}: value {value_text(value)} absent from editable slide text")
        if record["notes"] not in slide.notes_slide.notes_text_frame.text:
            raise ValueError(f"slide {record['slide']}: notes readback failed")
        record["visible"] = visible
    save_json(out / "evidence.json", records)
    save_json(out / "slide_plan.json", plan)
    missing_core = []
    for part, digest in core_parts(base).items():
        if core_parts(destination).get(part) != digest:
            missing_core.append(part)
    if missing_core:
        raise ValueError(f"template core parts not preserved: {missing_core[:5]}")
    audit = {"case_id": plan.get("case_id"), "seconds": total_seconds, "warnings": warnings,
             "input_sha256": {path: sha256(path) for path in [base, *(plan.get("sources") or {}).values()]},
             "output_sha256": sha256(destination), "python": sys.version, "python_pptx": pptx.__version__,
             "template_core_parts_preserved": True, "required_roles": plan.get("required_roles") or [],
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
        previews_dir = out / "previews"; previews_dir.mkdir(exist_ok=True)
        previews = []
        if shutil.which("pdftoppm"):
            subprocess.run(["pdftoppm", "-png", "-scale-to", "1440", str(pdf_out), str(previews_dir / "page")],
                           check=True, capture_output=True, text=True)
            for i, preview in enumerate(sorted(previews_dir.glob("page-*.png")), 1):
                previews.append({"page": i, "file": f"previews/{preview.name}", "sha256": sha256(preview)})
            if len(previews) != len(pages):
                raise ValueError("per-page preview count differs from PDF pages")
        audit["render"] = {"status": "verified" if not missing else "failed",
                           "engine": subprocess.check_output([executable, "--version"], text=True).strip(),
                           "pdf": pdf_out.name, "pdf_sha256": sha256(pdf_out), "pages": len(pages),
                           "previews": previews, "visual_review": "pending", "missing_text": missing}
        save_json(out / "audit.json", audit)
        print(json.dumps(audit["render"], ensure_ascii=False, indent=2))
        return 0 if not missing else 1


def self_test():
    root = Path(tempfile.mkdtemp(prefix="paper-ppt-v5-")); out = root / "output"
    source = root / "paper.txt"
    source.write_text("We investigate condition X and describe the method in Fig. 1.\fThe yield was 82% under condition X; see Fig. 2b.", encoding="utf-8")
    # A real PDF for cropping a figure.
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    paper_fig = root / "paper_fig.pdf"
    fig, ax = plt.subplots(figsize=(6, 4)); ax.add_patch(plt.Rectangle((0.2, 0.2), 0.6, 0.6, color="#0072B2"))
    ax.text(0.5, 0.5, "Fig. 2b", ha="center", va="center", fontsize=14); ax.axis("off")
    fig.savefig(paper_fig, format="pdf"); plt.close(fig)
    cropped = root / "fig1.png"
    provenance = crop_pdf(paper_fig, 1, [216, 144, 360, 288], cropped, 200)
    template = root / "template.pptx"; Presentation().save(template)
    plan = {"case_id": "synthetic", "base": str(template), "sources": {"paper": str(source)},
            "count": 2, "budget_seconds": 120, "required_roles": ["method", "result"], "slides": [
                {"title": "Study question", "claim": "We tested condition X", "role": "method", "layout": 1,
                 "seconds": 40, "notes": "Explain the comparison and transition to results.",
                 "images": [{"file": str(cropped), "box": [5.2, 1.4, 3.6, 2.7], "alt": "Fig. 2b",
                             "provenance": {"source": str(paper_fig), "page": 1, "bbox": [216, 144, 360, 288], "sha256": provenance["sha256"]}}],
                 "evidence": [{"src": "paper", "page": 1, "loc": "Fig. 1", "kind": "own_method",
                               "quote": "describe the method in Fig. 1"}]},
                {"title": "Yield under X", "claim": "Yield was measured under condition X", "role": "result", "layout": 1,
                 "seconds": 50, "bullets": ["Yield was 82% under condition X", "Fraction yield 0.82"],
                 "derived": [{"expression": "yield_percent / 100", "inputs": {"yield_percent": 82}, "value": 0.82, "rounding": 2, "unit": "fraction"}],
                 "notes": "Read Fig. 2b and state the experimental condition.",
                 "evidence": [{"src": "paper", "page": 2, "loc": "Fig. 2b", "kind": "own_experiment",
                               "quote": "The yield was 82% under condition X", "values": ["82%"]}]}]}
    plan_path = root / "plan.json"; save_json(plan_path, plan)
    results = {}
    assert build(plan, out) == 0
    audit = json.loads((out / "audit.json").read_text(encoding="utf-8"))
    assert audit["template_core_parts_preserved"] is True
    results["editable_build_crop_evidence_derived_roles"] = "PASS"
    results["cropped_figure_provenance_and_template_preserved"] = "PASS"
    renderer_available = bool(shutil.which("libreoffice") or shutil.which("soffice"))
    render_code = render(out)
    audit = json.loads((out / "audit.json").read_text(encoding="utf-8"))
    if renderer_available:
        assert render_code == 0 and audit["render"]["status"] == "verified"
        assert len(audit["render"]["previews"]) == 2 and audit["render"]["visual_review"] == "pending"
        results["real_pdf_render_and_per_page_previews"] = "PASS"
    else:
        assert render_code == 2 and audit["render"]["status"] == "unverified"
        results["renderer_absence_honestly_flagged"] = "PASS"
    checker = Path(__file__).with_name("ppt_check.py")
    result = {"case_id": "synthetic", "case_status": "complete" if renderer_available else "partial",
              "pptx": str(out / "talk.pptx"), "slide_plan": str(out / "slide_plan.json"),
              "audit": str(out / "audit.json"), "pages": [{"title": r.get("title"), "evidence": r["evidence"]} for r in plan["slides"]],
              "export": str(out / "talk.pdf") if renderer_available else None,
              "visual_review": {"status": "pending"}}
    save_json(out / "result.json", result)
    checked = subprocess.run([sys.executable, str(checker), "--result", str(out / "result.json"), "--outdir", str(out)], capture_output=True, text=True)
    assert checked.returncode != 0, "complete without visual review should fail"
    results["complete_gated_on_visual_review"] = "PASS"
    result["visual_review"] = {"status": "passed", "reviewed": ["previews/page-1.png", "previews/page-2.png"]}
    save_json(out / "result.json", result)
    checked = subprocess.run([sys.executable, str(checker), "--result", str(out / "result.json"), "--outdir", str(out)], capture_output=True, text=True)
    assert checked.returncode == 0, checked.stdout
    results["independent_contract_and_evidence_check"] = "PASS"
    bad = copy.deepcopy(plan); bad["slides"][1]["evidence"][0]["kind"] = "schematic"
    try:
        build(bad, root / "bad_schematic"); raise AssertionError("schematic result accepted")
    except ValueError as exc:
        assert "experiment" in str(exc)
    results["schematic_result_rejected"] = "PASS"
    bad = copy.deepcopy(plan); bad["slides"][1]["evidence"][0]["kind"] = "cited_work"
    try:
        build(bad, root / "bad_cited"); raise AssertionError("cited result accepted")
    except ValueError as exc:
        assert "experiment" in str(exc)
    results["cited_work_result_rejected"] = "PASS"
    bad = copy.deepcopy(plan); bad["required_roles"] = ["method", "result", "conclusion"]
    try:
        build(bad, root / "bad_roles"); raise AssertionError("missing role accepted")
    except ValueError as exc:
        assert "conclusion" in str(exc)
    results["missing_required_role_rejected"] = "PASS"
    bad = copy.deepcopy(plan); bad["slides"][1]["derived"][0]["value"] = 0.5
    try:
        build(bad, root / "bad_derived"); raise AssertionError("tampered derived accepted")
    except ValueError as exc:
        assert "derived" in str(exc)
    results["tampered_derived_rejected"] = "PASS"
    bad = copy.deepcopy(plan); bad["slides"][0]["images"][0]["provenance"]["sha256"] = "0" * 64
    try:
        build(bad, root / "bad_image_hash"); raise AssertionError("wrong image hash accepted")
    except ValueError as exc:
        assert "hash differs" in str(exc)
    results["tampered_image_provenance_rejected"] = "PASS"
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
        pages = source_pages(sys.argv[2])
        inventory = {"source": str(Path(sys.argv[2]).resolve()), "page_count": len(pages),
                     "print_offset": 0, "pages": {str(i): text for i, text in enumerate(pages, 1)},
                     "assets": [], "note": "set print_offset when printed pages differ from physical pages; locate figures with crop"}
        save_json(sys.argv[3], inventory); return 0
    if command == "crop":
        if len(sys.argv) < 6:
            raise SystemExit("usage: crop PAPER.pdf PAGE 'x0,y0,x1,y1' OUT.png [DPI]")
        page = int(sys.argv[3]); bbox = [float(v) for v in re.split(r"[,x ]+", sys.argv[4].strip()) if v != ""]
        if len(bbox) != 4: raise SystemExit("bbox must have four numbers: x0,y0,x1,y1")
        dpi = int(sys.argv[6]) if len(sys.argv) > 6 else 300
        provenance = crop_pdf(sys.argv[2], page, bbox, sys.argv[5], dpi)
        print(json.dumps(provenance, ensure_ascii=False, indent=2)); return 0
    if command == "build":
        return build(json.loads(Path(sys.argv[2]).read_text(encoding="utf-8")), sys.argv[3])
    if command == "render":
        return render(sys.argv[2])
    raise ValueError(command)


if __name__ == "__main__":
    sys.exit(main())
