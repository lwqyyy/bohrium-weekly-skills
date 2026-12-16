#!/usr/bin/env python3
"""Evidence-bound academic PowerPoint generation and surgical local editing.

python slide_edit.py --plan /app/work/edit_plan.json --outdir /app/output
python slide_edit.py --self-test

Requires python-pptx. Rendering uses LibreOffice/soffice + pdftoppm; pixel checks use Pillow.
A technical pass leaves visual_review=pending and case_status=partial until actual review.
"""
import argparse, copy, datetime, hashlib, json, os, re, shutil, subprocess, sys, tempfile, unicodedata, zipfile
from pathlib import Path
from pptx import Presentation
from pptx.util import Inches
from pptx.enum.text import MSO_AUTO_SIZE
from ppt_check import pptx_stats

TOKEN = re.compile(r"(?<![\w.])[+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?:[eE][+-]?\d+)?%?|(?:Fig(?:ure)?|Table|Eq\.?)\s*[A-Za-z0-9.\-]+", re.I)
STAGES = {"question", "method", "result", "limitation", "conclusion"}


def write_json(path, obj):
    Path(path).write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def sha256(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def norm(text): return re.sub(r"\s+", "", unicodedata.normalize("NFKC", str(text or ""))).replace("−", "-")


def source_pages(path):
    if str(path).lower().endswith(".pdf"):
        data = subprocess.check_output(["pdftotext", "-layout", str(path), "-"])
        return data.decode("utf-8").rstrip("\f").split("\f")
    return Path(path).read_text(encoding="utf-8-sig").split("\f")


def value_text(value):
    if isinstance(value, dict): return str(value.get("raw") or value.get("text") or value.get("value") or "")
    return str(value)


def fact_tokens(text): return sorted(TOKEN.findall(str(text or "")))


def evidence_map(plan):
    raw = plan.get("evidence") or plan.get("evidence_records") or {}
    if isinstance(raw, list): return {str(e.get("id") or e.get("evidence_id")): e for e in raw}
    return raw


def evidence_record(plan, ref):
    records = evidence_map(plan)
    if not isinstance(ref, str) or ref not in records:
        raise ValueError(f"unresolved evidence_ref: {ref}")
    return records[ref]


def validate_evidence(plan):
    sources = plan.get("sources") or {}; records = evidence_map(plan); cache = {}; validated = {}
    for eid, evidence in records.items():
        src, page = evidence.get("src"), evidence.get("page")
        if src not in sources: raise ValueError(f"evidence {eid}: unknown source {src}")
        source = sources[src]
        if evidence.get("source_sha256") and evidence["source_sha256"] != sha256(source):
            raise ValueError(f"evidence {eid}: source hash mismatch")
        if src not in cache: cache[src] = source_pages(source)
        pages = cache[src]
        if not isinstance(page, int) or not 1 <= page <= len(pages):
            raise ValueError(f"evidence {eid}: invalid physical page")
        quote = evidence.get("quote") or ""
        if not norm(quote) or norm(quote) not in norm(pages[page - 1]):
            raise ValueError(f"evidence {eid}: quote absent from source page")
        for value in evidence.get("values") or []:
            text = value_text(value)
            if norm(text) not in norm(quote) and norm(text) not in norm(pages[page - 1]):
                raise ValueError(f"evidence {eid}: value {text} absent from source page")
        validated[eid] = dict(evidence, source_sha256=sha256(source))
    return validated


def validate_page_evidence(plan, page, slide_no):
    refs = page.get("evidence") or page.get("evidence_refs") or []
    if isinstance(refs, str): refs = [refs]
    if not refs: raise ValueError(f"slide {slide_no}: missing evidence reference")
    for ref in refs: evidence_record(plan, ref)


def guard_fact_change(before, after, op, plan):
    if fact_tokens(before) == fact_tokens(after): return
    if not op.get("allow_fact_change") or not op.get("evidence_ref"):
        raise ValueError("number/citation change requires allow_fact_change=true and evidence_ref")
    evidence_record(plan, op["evidence_ref"])


def verify_image_asset(op, plan):
    evidence = evidence_record(plan, op.get("evidence_ref"))
    path = op.get("image_path")
    if not path or not os.path.isfile(path): raise ValueError("image_path is missing or not a file")
    expected = op.get("image_sha256") or evidence.get("asset_sha256")
    if expected and sha256(path) != expected: raise ValueError("image hash differs from declared evidence asset")
    return sha256(path)


def shapes_recursive(shapes):
    for shape in shapes:
        yield shape
        if hasattr(shape, "shapes"): yield from shapes_recursive(shape.shapes)


def locate_shape(slide, op):
    candidates = list(shapes_recursive(slide.shapes))
    if op.get("shape_id") is not None:
        matched = [s for s in candidates if s.shape_id == int(op["shape_id"])]
    elif op.get("placeholder_idx") is not None:
        matched = [s for s in candidates if s.is_placeholder and s.placeholder_format.idx == int(op["placeholder_idx"])]
    elif op.get("shape_name"):
        matched = [s for s in candidates if s.name == op["shape_name"]]
    else:
        needle = op.get("match_text") or op.get("old_text")
        matched = [s for s in candidates if needle and needle in getattr(s, "text", "")]
    if len(matched) != 1: raise ValueError(f"object targeting must be unique; matched {len(matched)}")
    return matched[0]


def replace_substring(shape, old, new):
    occurrences = sum(p.text.count(old) for p in shape.text_frame.paragraphs)
    if occurrences != 1: raise ValueError(f"old_text must occur exactly once in shape; found {occurrences}")
    for paragraph in shape.text_frame.paragraphs:
        full = paragraph.text
        start = full.find(old)
        if start < 0: continue
        runs = list(paragraph.runs)
        offsets = []; cursor = 0
        for run in runs:
            offsets.append((cursor, cursor + len(run.text))); cursor += len(run.text)
        end = start + len(old)
        start_idx = end_idx = None
        for i, (lo, hi) in enumerate(offsets):
            if start_idx is None and lo <= start < hi: start_idx = i
            if end_idx is None and lo < end <= hi: end_idx = i
        if start_idx is None or end_idx is None:
            if len(runs) == 1 and not old: raise ValueError("empty old_text is forbidden")
            raise ValueError("cannot map replacement to text runs safely")
        if start_idx == end_idx:
            run = runs[start_idx]; local = start - offsets[start_idx][0]
            run.text = run.text[:local] + new + run.text[local + len(old):]
        else:
            slo, _ = offsets[start_idx]; elo, _ = offsets[end_idx]
            prefix = runs[start_idx].text[:start - slo]
            suffix = runs[end_idx].text[end - elo:]
            runs[start_idx].text = prefix + new
            for i in range(start_idx + 1, end_idx): runs[i].text = ""
            runs[end_idx].text = suffix
        return
    raise ValueError(f"old_text not found: {old}")


def replace_all_text(shape, new_text):
    tf = shape.text_frame
    first_p = tf.paragraphs[0] if tf.paragraphs else None
    first_r = first_p.runs[0] if first_p is not None and first_p.runs else None
    ppr = copy.deepcopy(first_p._p.pPr) if first_p is not None and first_p._p.pPr is not None else None
    rpr = copy.deepcopy(first_r._r.rPr) if first_r is not None and first_r._r.rPr is not None else None
    tf.clear(); tf.word_wrap = True; tf.auto_size = MSO_AUTO_SIZE.NONE
    for i, line in enumerate(str(new_text).split("\n")):
        paragraph = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        if ppr is not None:
            if paragraph._p.pPr is not None: paragraph._p.remove(paragraph._p.pPr)
            paragraph._p.insert(0, copy.deepcopy(ppr))
        run = paragraph.add_run(); run.text = line
        if rpr is not None:
            if run._r.rPr is not None: run._r.remove(run._r.rPr)
            run._r.insert(0, copy.deepcopy(rpr))


def add_image(slide, op, plan):
    image_hash = verify_image_asset(op, plan)
    x, y, w, h = [Inches(float(v)) for v in op["box_inches"]]
    picture = slide.shapes.add_picture(op["image_path"], x, y, width=w)
    if picture.height > h:
        picture.width = int(picture.width * h / picture.height); picture.height = h
    picture.left = x + (w - picture.width) // 2; picture.top = y + (h - picture.height) // 2
    picture._element.nvPicPr.cNvPr.set("descr", op.get("alt") or op["evidence_ref"])
    return picture, image_hash


def apply_operation(prs, op, plan):
    kind = op.get("op"); slide_no = int(op.get("slide") or op.get("slide_index"))
    slide = prs.slides[slide_no - 1]
    if kind == "update_notes":
        before = slide.notes_slide.notes_text_frame.text; after = op.get("new_text") or ""
        guard_fact_change(before, after, op, plan)
        slide.notes_slide.notes_text_frame.text = after
        return {"slide": slide_no, "op": kind, "before_sha256": hashlib.sha256(before.encode()).hexdigest(),
                "after_sha256": hashlib.sha256(after.encode()).hexdigest(), "evidence_ref": op.get("evidence_ref")}
    shape = locate_shape(slide, op); before = getattr(shape, "text", ""); extra = {}
    if kind == "replace_substring":
        after = before.replace(op.get("old_text") or "", op.get("new_text") or "", 1)
        guard_fact_change(before, after, op, plan); replace_substring(shape, op["old_text"], op.get("new_text") or "")
    elif kind == "replace_shape_text":
        after = op.get("new_text") or ""; guard_fact_change(before, after, op, plan); replace_all_text(shape, after)
    elif kind == "replace_table_cell":
        if not getattr(shape, "has_table", False): raise ValueError("replace_table_cell target is not a native table")
        row, col = int(op["row"]), int(op["column"]); cell = shape.table.cell(row, col)
        before = cell.text; after = op.get("new_text") or ""; guard_fact_change(before, after, op, plan)
        replace_all_text(cell, after); extra = {"row": row, "column": col}
    elif kind == "move_resize_shape":
        for key, attr in (("left_in", "left"), ("top_in", "top"), ("width_in", "width"), ("height_in", "height")):
            if op.get(key) is not None: setattr(shape, attr, Inches(float(op[key])))
        for key, attr in (("dx_in", "left"), ("dy_in", "top"), ("dw_in", "width"), ("dh_in", "height")):
            if op.get(key) is not None: setattr(shape, attr, int(getattr(shape, attr) + Inches(float(op[key]))))
    elif kind == "replace_image":
        image_hash = verify_image_asset(op, plan)
        image_part, rid = slide.part.get_or_add_image_part(op["image_path"]); shape._element.blipFill.blip.rEmbed = rid
        extra = {"image_sha256": image_hash}
    elif kind == "insert_image":
        shape, image_hash = add_image(slide, op, plan); extra = {"image_sha256": image_hash}
    else: raise ValueError(f"unsupported operation: {kind}")
    return {"slide": slide_no, "op": kind, "shape_id": shape.shape_id, "before": before,
            "after": getattr(shape, "text", ""), "evidence_ref": op.get("evidence_ref"),
            "reason": op.get("reason"), **extra}


def all_layouts(prs): return [layout for master in prs.slide_masters for layout in master.slide_layouts]


def select_layout(prs, page):
    layouts = all_layouts(prs)
    if page.get("layout_name"):
        matched = [x for x in layouts if x.name == page["layout_name"]]
        if len(matched) != 1: raise ValueError(f"ambiguous/missing layout_name: {page['layout_name']}")
        return matched[0]
    index = int(page.get("layout", 1))
    if not 0 <= index < len(layouts): raise ValueError("layout index out of range")
    return layouts[index]


def build_deck(prs, plan):
    original_ids = list(prs.slides._sldIdLst)
    pages = plan.get("pages") or []; operations = []
    if not pages: raise ValueError("build mode requires pages")
    for index, page in enumerate(pages, 1):
        validate_page_evidence(plan, page, index)
        if not norm(page.get("notes")) or norm(page.get("notes")) == norm(page.get("claim")):
            raise ValueError(f"slide {index}: notes missing or merely repeat claim")
        slide = prs.slides.add_slide(select_layout(prs, page))
        if slide.shapes.title is not None: replace_all_text(slide.shapes.title, page.get("title") or page.get("claim"))
        fill = page.get("fill")
        if fill:
            for key, text in fill.items():
                shape = next(s for s in slide.shapes if str(s.shape_id) == str(key).lstrip("#")) if str(key).startswith("#") else slide.placeholders[int(key)]
                replace_all_text(shape, text)
        else:
            candidates = [s for s in slide.placeholders if s != slide.shapes.title]
            if candidates: replace_all_text(candidates[0], "\n".join([page.get("claim", "")] + list(page.get("bullets") or [])))
        for image in page.get("images") or []:
            op = dict(image, op="insert_image"); picture, image_hash = add_image(slide, op, plan)
            operations.append({"slide": index, "op": "insert_image", "shape_id": picture.shape_id,
                               "evidence_ref": image["evidence_ref"], "image_sha256": image_hash})
        refs = page.get("evidence") or page.get("evidence_refs") or []
        if isinstance(refs, str): refs = [refs]
        slide.notes_slide.notes_text_frame.text = page["notes"] + "\nEvidence: " + ", ".join(refs)
        operations.append({"slide": index, "op": "add_slide", "role": page.get("role"), "evidence_ref": refs})
    if not plan.get("keep_baseline_slides", False):
        for el in original_ids:
            prs.part.drop_rel(el.rId); prs.slides._sldIdLst.remove(el)
    if plan.get("count") is not None and len(prs.slides) != int(plan["count"]):
        raise ValueError("built slide count differs from required count")
    required = [str(r).lower() for r in plan.get("required_roles") or []]
    roles = [str(p.get("role") or "").lower() for p in pages]
    missing = [r for r in required if r not in roles]
    if missing: raise ValueError(f"missing required narrative roles: {missing}")
    claims = [norm(p.get("claim") or p.get("title")) for p in pages]
    if any(not c for c in claims) or len(set(claims)) != len(claims): raise ValueError("slide claims must be nonempty and unique")
    if plan.get("budget_seconds") and sum(int(p.get("seconds", 0)) for p in pages) > int(plan["budget_seconds"]):
        raise ValueError("presentation time exceeds budget")
    return operations


def render_pdf(deck, outdir):
    executable = shutil.which("libreoffice") or shutil.which("soffice")
    if not executable: return None, "unverified: LibreOffice/soffice unavailable"
    outdir = Path(outdir); outdir.mkdir(parents=True, exist_ok=True)
    profile = outdir / "lo-profile"; profile.mkdir(exist_ok=True)
    subprocess.run([executable, "-env:UserInstallation=" + profile.resolve().as_uri(), "--headless",
                    "--convert-to", "pdf", "--outdir", str(outdir), str(deck)], check=True, timeout=120, capture_output=True)
    return outdir / (Path(deck).stem + ".pdf"), "verified"


def page_images(pdf, prefix):
    Path(prefix).parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["pdftoppm", "-r", "96", "-png", str(pdf), str(prefix)], check=True, timeout=120, capture_output=True)
    paths = list(Path(prefix).parent.glob(Path(prefix).name + "-*.png"))
    return sorted(paths, key=lambda p: int(re.search(r"-(\d+)\.png$", p.name).group(1)))


def visual_diff(before_pdf, after_pdf, outdir, targets, tolerance=0.001):
    from PIL import Image, ImageChops
    work = Path(outdir) / "rendered"; work.mkdir(exist_ok=True)
    before_pages = page_images(before_pdf, work / "before"); after_pages = page_images(after_pdf, work / "after")
    if len(before_pages) != len(after_pages): raise ValueError("rendered page count changed")
    rows = []
    for i, (b, a) in enumerate(zip(before_pages, after_pages), 1):
        im0, im1 = Image.open(b).convert("RGB"), Image.open(a).convert("RGB")
        if im0.size != im1.size: raise ValueError(f"page {i} rendered dimensions changed")
        diff = ImageChops.difference(im0, im1).convert("L"); hist = diff.histogram(); changed = sum(hist[13:])
        ratio = changed / (im0.width * im0.height)
        rows.append({"slide": i, "changed_pixel_ratio": ratio, "changed_pixels": changed,
                     "diff_bbox": list(diff.getbbox()) if diff.getbbox() else None, "target": i in targets,
                     "before": str(b.relative_to(outdir)), "after": str(a.relative_to(outdir)),
                     "before_sha256": sha256(b), "after_sha256": sha256(a), "pass": i in targets or ratio <= tolerance})
    return rows


def core_parts(path):
    result = {}
    with zipfile.ZipFile(path) as z:
        for name in z.namelist():
            if re.match(r"ppt/(slideMasters|slideLayouts|theme)/", name): result[name] = sha256_bytes(z.read(name))
    return result


def sha256_bytes(data): return hashlib.sha256(data).hexdigest()


def allocate_version(out):
    versions = out / "versions"; versions.mkdir(exist_ok=True)
    indices = [int(re.search(r"v(\d+)\.pptx$", p.name).group(1)) for p in versions.glob("v*.pptx") if re.search(r"v(\d+)\.pptx$", p.name)]
    return versions / f"v{(max(indices) + 1 if indices else 0):03d}.pptx"


def prepare_output(plan, out):
    baseline_source = Path(plan.get("rollback_to") or plan["baseline"]).resolve()
    if not baseline_source.is_file(): raise ValueError("baseline/rollback source does not exist")
    baseline_hash = sha256(baseline_source)
    version = allocate_version(out)
    if not list((out / "versions").glob("v*.pptx")):
        baseline_copy = out / "versions" / "v000.pptx"; shutil.copyfile(baseline_source, baseline_copy)
        shutil.copyfile(baseline_source, out / "v0.pptx"); version = allocate_version(out)
    output = out / (plan.get("output") or "edited.pptx")
    return baseline_source, baseline_hash, version, output


def visible_text(slide):
    parts = []
    for shape in shapes_recursive(slide.shapes):
        if getattr(shape, "has_table", False):
            parts.extend(cell.text for row in shape.table.rows for cell in row.cells)
        elif hasattr(shape, "text"):
            parts.append(shape.text)
    return "\n".join(parts)


def finalize_artifacts(plan, out, baseline_source, baseline_hash, version, output, operations, targets, mode):
    check = Presentation(output)
    pages = plan.get("pages") or []
    if mode == "build" and len(check.slides) != len(pages): raise ValueError("output page count differs from build plan")
    for index, page in enumerate(pages, 1):
        slide_no = int(page.get("slide") or index)
        validate_page_evidence(plan, page, slide_no)
        visible = visible_text(check.slides[slide_no - 1])
        for value in page.get("expected_values") or page.get("values") or []:
            if norm(value_text(value)) not in norm(visible): raise ValueError(f"slide {slide_no}: expected value absent: {value_text(value)}")
        if page.get("notes") and page["notes"] not in check.slides[slide_no - 1].notes_slide.notes_text_frame.text:
            raise ValueError(f"slide {slide_no}: notes readback failed")
    before_stats, _ = pptx_stats(baseline_source); after_stats, _ = pptx_stats(output)
    semantic_rows = []
    if mode == "edit":
        if len(before_stats) != len(after_stats): raise ValueError("slide count changed during local editing")
        semantic_rows = [{"slide": i, "target": i in targets, "unchanged": b["semantic"] == a["semantic"]}
                         for i, (b, a) in enumerate(zip(before_stats, after_stats), 1)]
        bad = [r["slide"] for r in semantic_rows if not r["target"] and not r["unchanged"]]
        if bad: raise ValueError(f"non-target semantic changes: {bad}")
    else:
        semantic_rows = [{"slide": i, "target": True, "unchanged": None} for i in range(1, len(after_stats) + 1)]
    missing_core = [name for name, digest in core_parts(baseline_source).items() if core_parts(output).get(name) != digest]
    if missing_core: raise ValueError(f"template core parts not preserved: {missing_core[:5]}")
    if sha256(baseline_source) != baseline_hash: raise ValueError("input baseline changed during execution")
    before_pdf, _ = render_pdf(baseline_source, out / "baseline_render") if mode == "edit" else (None, "not_applicable")
    after_pdf, after_status = render_pdf(output, out)
    if after_pdf is None:
        visual = {"status": "unverified", "reason": "real renderer unavailable", "pages": []}; technical = False
    elif mode == "edit":
        if before_pdf is None: raise ValueError("baseline renderer unavailable but output renderer succeeded")
        rows = visual_diff(before_pdf, after_pdf, out, targets)
        visual = {"status": "verified" if all(r["pass"] for r in rows) else "failed", "pages": rows,
                  "tolerance": 0.001, "engine": "LibreOffice/soffice + pdftoppm", "comparison": "baseline_vs_output"}
        technical = visual["status"] == "verified"
    else:
        previews = page_images(after_pdf, out / "rendered" / "after")
        visual = {"status": "verified", "comparison": "render_only", "engine": "LibreOffice/soffice + pdftoppm",
                  "pages": [{"slide": i, "target": True, "after": str(p.relative_to(out)), "after_sha256": sha256(p),
                             "changed_pixel_ratio": None, "pass": True} for i, p in enumerate(previews, 1)]}
        technical = len(previews) == len(after_stats)
    write_json(out / "semantic_diff.json", semantic_rows); write_json(out / "visual_diff.json", visual)
    write_json(out / "edit_log.json", {"operations": operations, "mode": mode})
    history_path = out / "history.json"; history = json.loads(history_path.read_text()) if history_path.exists() else {"revisions": []}
    revision = {"version": version.name, "path": str(version.relative_to(out)), "sha256": sha256(version),
                "baseline": str(baseline_source), "baseline_sha256": baseline_hash, "output_alias": output.name,
                "output_sha256": sha256(output), "operations": len(operations), "rollback_to": plan.get("rollback_to"),
                "utc": datetime.datetime.now(datetime.timezone.utc).isoformat()}
    history["revisions"].append(revision); write_json(history_path, history)
    write_json(out / "rollback_manifest.json", {"baseline": str(baseline_source), "baseline_sha256": baseline_hash,
               "output": output.name, "output_sha256": sha256(output), "current_version": revision["path"],
               "versions": history["revisions"], "rollback": "create a new revision with rollback_to set to an immutable version; never edit input or prior versions"})
    write_json(out / "edit_plan.json", plan)
    result = {"case_id": plan.get("case_id"), "case_status": "partial", "technical_status": "passed" if technical else "failed",
              "mode": mode, "pptx": output.name, "baseline": str(baseline_source), "current_version": revision["path"],
              "edit_plan": "edit_plan.json", "edit_log": "edit_log.json", "semantic_diff": "semantic_diff.json",
              "visual_diff": "visual_diff.json", "rollback_manifest": "rollback_manifest.json", "history": "history.json",
              "export": after_pdf.name if after_pdf else None, "pages": pages,
              "visual_review": {"status": "pending", "reason": "inspect actual rendered target pages and non-target samples"}}
    write_json(out / "result.json", result)
    print(json.dumps({"pptx": output.name, "operations": len(operations), "technical_status": result["technical_status"],
                      "case_status": "partial", "visual_diff": visual["status"], "version": revision["path"]}, ensure_ascii=False, indent=2))
    return 0 if technical else 2


def run_plan(plan, outdir):
    out = Path(outdir); out.mkdir(parents=True, exist_ok=True); validate_evidence(plan)
    mode = str(plan.get("mode") or "edit").lower()
    if mode not in ("edit", "build"): raise ValueError("mode must be edit or build")
    baseline_source, baseline_hash, version, output = prepare_output(plan, out)
    prs = Presentation(baseline_source); targets = {int(x) for x in plan.get("target_slides") or []}
    if mode == "build":
        operations = build_deck(prs, plan); targets = set(range(1, len(plan.get("pages") or []) + 1))
    else:
        if not targets and not plan.get("rollback_to"): raise ValueError("target_slides must be explicit")
        operations = []
        for op in plan.get("operations") or []:
            slide_no = int(op.get("slide") or op.get("slide_index"))
            if slide_no not in targets: raise ValueError(f"operation on non-target slide {slide_no} is forbidden")
            operations.append(apply_operation(prs, op, plan))
    prs.save(version)
    if output.exists() and output.resolve() != version.resolve():
        # The alias may advance, but immutable version files are never overwritten.
        pass
    shutil.copyfile(version, output)
    return finalize_artifacts(plan, out, baseline_source, baseline_hash, version, output, operations, targets, mode)


def self_test():
    root = Path(tempfile.mkdtemp(prefix="ppt-edit-v5-")); baseline = root / "source.pptx"
    source = root / "paper.txt"; source.write_text("Table 1 reports yield 79% under condition X.\fFigure 2 is the experimental result.", encoding="utf-8")
    from PIL import Image, ImageDraw
    figure = root / "figure2.png"; image = Image.new("RGB", (240, 140), "white"); draw = ImageDraw.Draw(image)
    draw.rectangle((20, 20, 220, 120), outline="#0072B2", width=3); draw.text((70, 60), "Figure 2", fill="black"); image.save(figure)
    evidence = {"yield79": {"src": "paper", "page": 1, "loc": "Table 1", "quote": "yield 79% under condition X", "values": ["79%"]},
                "fig2": {"src": "paper", "page": 2, "loc": "Figure 2", "quote": "Figure 2 is the experimental result", "asset_sha256": sha256(figure)}}
    prs = Presentation()
    for i, text in enumerate(("Background A", "Yield 82%", "Conclusion C"), 1):
        slide = prs.slides.add_slide(prs.slide_layouts[1]); slide.shapes.title.text = f"Page {i}"
        slide.placeholders[1].text = text; slide.notes_slide.notes_text_frame.text = f"Speaker notes {i}"
    # Split the target number across runs to test formatting-safe replacement.
    p = prs.slides[1].placeholders[1].text_frame.paragraphs[0]; p.runs[0].text = "Yield 8"; p.runs[0].font.bold = True
    p.add_run().text = "2%"
    prs.save(baseline)
    pages = [{"slide": i, "title": f"Page {i}", "evidence": ["yield79"]} for i in (1, 2, 3)]; pages[1]["expected_values"] = ["79%"]
    plan = {"case_id": "synthetic", "mode": "edit", "baseline": str(baseline), "target_slides": [2], "pages": pages,
            "sources": {"paper": str(source)}, "evidence": evidence,
            "operations": [{"op": "replace_substring", "slide": 2, "placeholder_idx": 1, "old_text": "82%", "new_text": "79%",
                            "allow_fact_change": True, "evidence_ref": "yield79", "reason": "correct reported yield"}]}
    out = root / "output"; assert run_plan(plan, out) == 0
    visual = json.loads((out / "visual_diff.json").read_text()); assert visual["status"] == "verified"
    assert all(r["changed_pixel_ratio"] <= .001 for r in visual["pages"] if not r["target"])
    edited = Presentation(out / "edited.pptx"); runs = edited.slides[1].placeholders[1].text_frame.paragraphs[0].runs
    assert runs[0].font.bold is True and "79" in runs[0].text
    results = {"target_edit_real_pixel_diff_and_cross_run_format": "PASS"}
    checker = Path(__file__).with_name("ppt_check.py")
    result_path = out / "result.json"; result = json.loads(result_path.read_text())
    checked = subprocess.run([sys.executable, str(checker), "--result", str(result_path), "--outdir", str(out)], capture_output=True, text=True)
    assert checked.returncode != 0 and "视觉" in checked.stdout
    results["complete_gated_on_visual_review"] = "PASS"
    # Independent tamper probes: geometry, notes and formatting on a non-target page.
    for name, mutate in (
        ("geometry", lambda d: setattr(d.slides[0].shapes.title, "left", Inches(1.2))),
        ("notes", lambda d: setattr(d.slides[0].notes_slide.notes_text_frame, "text", "tampered notes")),
        ("format", lambda d: setattr(d.slides[0].placeholders[1].text_frame.paragraphs[0].runs[0].font, "bold", True))):
        tampered = Presentation(out / "edited.pptx"); mutate(tampered); tampered.save(out / "edited.pptx")
        rejected = subprocess.run([sys.executable, str(checker), "--result", str(result_path), "--outdir", str(out)], capture_output=True, text=True)
        assert rejected.returncode != 0 and "非目标页" in rejected.stdout, (name, rejected.stdout)
        results[f"tampered_nontarget_{name}_rejected"] = "PASS"
        shutil.copyfile(out / "edited.pptx", root / f"tampered_{name}.pptx")
        shutil.copyfile(out / "versions" / "v001.pptx", out / "edited.pptx")
    bad = copy.deepcopy(plan); bad["operations"][0]["evidence_ref"] = "missing"
    try: run_plan(bad, root / "badref"); raise AssertionError("unresolved evidence accepted")
    except ValueError as exc: assert "unresolved" in str(exc)
    results["unresolved_evidence_rejected"] = "PASS"
    bad = copy.deepcopy(plan); bad["evidence"]["yield79"]["quote"] = "fabricated quote"
    try: run_plan(bad, root / "badquote"); raise AssertionError("fabricated quote accepted")
    except ValueError as exc: assert "quote absent" in str(exc)
    results["fabricated_source_quote_rejected"] = "PASS"
    bad = copy.deepcopy(plan); bad["operations"][0].pop("allow_fact_change")
    try: run_plan(bad, root / "unevidenced"); raise AssertionError("unauthorized fact edit accepted")
    except ValueError as exc: assert "allow_fact_change" in str(exc)
    results["unauthorized_fact_change_rejected"] = "PASS"
    # Native table edit with evidence.
    table_base = root / "table.pptx"; deck = Presentation(); slide = deck.slides.add_slide(deck.slide_layouts[6])
    shape = slide.shapes.add_table(1, 1, Inches(1), Inches(1), Inches(3), Inches(1)); shape.table.cell(0, 0).text = "82%"
    deck.save(table_base)
    table_plan = {"mode": "edit", "baseline": str(table_base), "target_slides": [1], "sources": plan["sources"], "evidence": evidence,
                  "pages": [{"slide": 1, "title": "Table", "evidence": ["yield79"], "expected_values": ["79%"]}],
                  "operations": [{"op": "replace_table_cell", "slide": 1, "shape_id": shape.shape_id, "row": 0, "column": 0,
                                  "new_text": "79%", "allow_fact_change": True, "evidence_ref": "yield79"}]}
    assert run_plan(table_plan, root / "tableout") == 0
    results["native_table_cell_edit"] = "PASS"
    # Template-based build with narrative roles.
    build_plan = {"case_id": "build", "mode": "build", "baseline": str(root / "empty.pptx"), "sources": plan["sources"], "evidence": evidence,
                  "count": 2, "required_roles": ["method", "result"], "pages": [
                      {"slide": 1, "title": "Method", "claim": "Condition X was measured", "role": "method", "layout": 1,
                       "notes": "Explain the measurement and transition.", "evidence": ["yield79"]},
                      {"slide": 2, "title": "Result", "claim": "Yield was 79%", "role": "result", "layout": 1,
                       "bullets": ["Yield 79% under condition X"], "expected_values": ["79%"],
                       "images": [{"image_path": str(figure), "box_inches": [6.3, 2.0, 3.0, 2.0], "evidence_ref": "fig2", "alt": "Figure 2"}],
                       "notes": "Read the result and state its condition.", "evidence": ["yield79"]}]}
    Presentation().save(root / "empty.pptx")
    assert run_plan(build_plan, root / "buildout") == 0
    assert len(Presentation(root / "buildout" / "edited.pptx").slides) == 2
    results["template_build_and_required_roles"] = "PASS"
    bad = copy.deepcopy(build_plan); bad["evidence"]["fig2"]["asset_sha256"] = "0" * 64
    try: run_plan(bad, root / "badimage"); raise AssertionError("wrong image hash accepted")
    except ValueError as exc: assert "image hash" in str(exc)
    results["tampered_image_hash_rejected"] = "PASS"
    bad = copy.deepcopy(build_plan); bad["required_roles"] = ["method", "result", "conclusion"]
    try: run_plan(bad, root / "badroles"); raise AssertionError("missing narrative role accepted")
    except ValueError as exc: assert "conclusion" in str(exc)
    results["missing_required_role_rejected"] = "PASS"
    # Rollback creates a new immutable revision and leaves v001 unchanged.
    first_hash = sha256(out / "versions" / "v001.pptx")
    rollback = copy.deepcopy(plan); rollback["rollback_to"] = str(out / "versions" / "v001.pptx"); rollback["operations"] = []
    assert run_plan(rollback, out) == 0
    history = json.loads((out / "history.json").read_text()); assert len(history["revisions"]) >= 2
    assert sha256(out / "versions" / "v001.pptx") == first_hash
    results["immutable_multiround_rollback"] = "PASS"
    print(json.dumps({"self_test": results, "workspace": str(root)}, ensure_ascii=False, indent=2)); return 0


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--plan"); ap.add_argument("--outdir", default="/app/output"); ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    if args.self_test: return self_test()
    if not args.plan: ap.error("--plan is required")
    return run_plan(json.loads(Path(args.plan).read_text(encoding="utf-8")), args.outdir)


if __name__ == "__main__": sys.exit(main())
