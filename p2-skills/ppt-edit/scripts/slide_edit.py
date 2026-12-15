#!/usr/bin/env python3
"""Declarative surgical PowerPoint edits with evidence gates and rendered diffs.

python slide_edit.py --plan /app/work/edit_plan.json --outdir /app/output
python slide_edit.py --self-test

Requires python-pptx. Real visual diffs additionally use LibreOffice/soffice, pdftoppm and Pillow.
"""
import argparse, copy, hashlib, json, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path
from pptx import Presentation
from pptx.util import Inches
from pptx.enum.text import MSO_AUTO_SIZE
from ppt_check import pptx_stats

TOKEN = re.compile(r"\d+(?:\.\d+)?%?|(?:Fig(?:ure)?|Table|Eq\.?)\s*[A-Za-z0-9.\-]+", re.I)


def write_json(path, obj):
    Path(path).write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def shapes_recursive(shapes):
    for shape in shapes:
        yield shape
        if hasattr(shape, "shapes"):
            yield from shapes_recursive(shape.shapes)


def fact_tokens(text):
    return sorted(TOKEN.findall(str(text or "")))


def guard_fact_change(before, after, op):
    if fact_tokens(before) == fact_tokens(after):
        return
    if not op.get("allow_fact_change") or not op.get("evidence_ref"):
        raise ValueError("number/citation change requires allow_fact_change=true and evidence_ref")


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
    if len(matched) != 1:
        raise ValueError(f"object targeting must be unique; matched {len(matched)}")
    return matched[0]


def replace_substring(shape, old, new):
    tf = shape.text_frame
    for paragraph in tf.paragraphs:
        for run in paragraph.runs:
            if old in run.text:
                run.text = run.text.replace(old, new)
                return
        if old in paragraph.text:
            before = paragraph.text
            if not paragraph.runs:
                paragraph.add_run()
            paragraph.runs[0].text = before.replace(old, new)
            for run in paragraph.runs[1:]:
                run.text = ""
            return
    raise ValueError(f"old_text not found: {old}")


def replace_all_text(shape, new_text):
    tf = shape.text_frame
    tf.clear(); tf.word_wrap = True; tf.auto_size = MSO_AUTO_SIZE.NONE
    for i, line in enumerate(str(new_text).split("\n")):
        paragraph = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        paragraph.add_run().text = line


def apply_operation(prs, op):
    kind = op.get("op")
    slide_no = int(op.get("slide") or op.get("slide_index"))
    slide = prs.slides[slide_no - 1]
    if kind == "update_notes":
        before = slide.notes_slide.notes_text_frame.text
        after = op.get("new_text") or ""
        guard_fact_change(before, after, op)
        slide.notes_slide.notes_text_frame.text = after
        return {"slide": slide_no, "op": kind, "before_sha256": hashlib.sha256(before.encode()).hexdigest()}
    shape = locate_shape(slide, op)
    before = getattr(shape, "text", "")
    if kind == "replace_substring":
        after = before.replace(op.get("old_text") or "", op.get("new_text") or "")
        guard_fact_change(before, after, op)
        replace_substring(shape, op["old_text"], op.get("new_text") or "")
    elif kind == "replace_shape_text":
        after = op.get("new_text") or ""
        guard_fact_change(before, after, op)
        replace_all_text(shape, after)
    elif kind == "move_resize_shape":
        for key, attr in (("left_in", "left"), ("top_in", "top"), ("width_in", "width"), ("height_in", "height")):
            if op.get(key) is not None:
                setattr(shape, attr, Inches(float(op[key])))
        for key, attr in (("dx_in", "left"), ("dy_in", "top"), ("dw_in", "width"), ("dh_in", "height")):
            if op.get(key) is not None:
                setattr(shape, attr, int(getattr(shape, attr) + Inches(float(op[key]))))
    elif kind == "replace_image":
        if not op.get("evidence_ref"):
            raise ValueError("replace_image requires evidence_ref for figure provenance")
        image_part, rid = slide.part.get_or_add_image_part(op["image_path"])
        shape._element.blipFill.blip.rEmbed = rid
    elif kind == "insert_image":
        if not op.get("evidence_ref"):
            raise ValueError("insert_image requires evidence_ref for figure provenance")
        x, y, w, h = [Inches(float(v)) for v in op["box_inches"]]
        picture = slide.shapes.add_picture(op["image_path"], x, y, width=w)
        if picture.height > h:
            picture.width = int(picture.width * h / picture.height); picture.height = h
        picture.left = x + (w - picture.width) // 2; picture.top = y + (h - picture.height) // 2
        shape = picture
    else:
        raise ValueError(f"unsupported operation: {kind}")
    return {"slide": slide_no, "op": kind, "shape_id": shape.shape_id,
            "before": before, "after": getattr(shape, "text", ""),
            "evidence_ref": op.get("evidence_ref"), "reason": op.get("reason")}


def render_pdf(deck, outdir):
    executable = shutil.which("libreoffice") or shutil.which("soffice")
    if not executable:
        return None, "unverified: LibreOffice/soffice unavailable"
    outdir = Path(outdir); outdir.mkdir(parents=True, exist_ok=True)
    profile = outdir / "lo-profile"; profile.mkdir(exist_ok=True)
    subprocess.run([executable, "-env:UserInstallation=" + profile.resolve().as_uri(), "--headless",
                    "--convert-to", "pdf", "--outdir", str(outdir), str(deck)], check=True, timeout=120,
                   capture_output=True)
    return outdir / (Path(deck).stem + ".pdf"), "verified"


def page_images(pdf, prefix):
    subprocess.run(["pdftoppm", "-r", "96", "-png", str(pdf), str(prefix)], check=True, timeout=120,
                   capture_output=True)
    paths = list(Path(prefix).parent.glob(Path(prefix).name + "-*.png"))
    return sorted(paths, key=lambda p: int(re.search(r"-(\d+)\.png$", p.name).group(1)))


def visual_diff(before_pdf, after_pdf, outdir, targets, tolerance=0.001):
    from PIL import Image, ImageChops
    work = Path(outdir) / "rendered"; work.mkdir(exist_ok=True)
    before_pages = page_images(before_pdf, work / "before")
    after_pages = page_images(after_pdf, work / "after")
    if len(before_pages) != len(after_pages):
        raise ValueError("rendered page count changed")
    rows = []
    for i, (b, a) in enumerate(zip(before_pages, after_pages), 1):
        im0, im1 = Image.open(b).convert("RGB"), Image.open(a).convert("RGB")
        if im0.size != im1.size:
            raise ValueError(f"page {i} rendered dimensions changed")
        diff = ImageChops.difference(im0, im1).convert("L")
        hist = diff.histogram()
        changed = sum(hist[13:])
        ratio = changed / (im0.width * im0.height)
        rows.append({"slide": i, "changed_pixel_ratio": ratio, "target": i in targets,
                     "pass": i in targets or ratio <= tolerance})
    return rows


def run_edit(plan, outdir):
    out = Path(outdir); out.mkdir(parents=True, exist_ok=True)
    baseline_source = Path(plan["baseline"]).resolve()
    baseline = out / "v0.pptx"
    if baseline_source != baseline.resolve():
        shutil.copyfile(baseline_source, baseline)
    output = out / (plan.get("output") or "edited.pptx")
    prs = Presentation(baseline)
    targets = {int(x) for x in plan.get("target_slides") or []}
    if not targets:
        raise ValueError("target_slides must be explicit")
    operations = []
    for op in plan.get("operations") or []:
        slide_no = int(op.get("slide") or op.get("slide_index"))
        if slide_no not in targets:
            raise ValueError(f"operation on non-target slide {slide_no} is forbidden")
        operations.append(apply_operation(prs, op))
    prs.save(output)
    check = Presentation(output)
    for page in plan.get("pages") or []:
        slide_no = int(page.get("slide"))
        visible = "\n".join(getattr(s, "text", "") for s in check.slides[slide_no - 1].shapes)
        for value in page.get("expected_values") or page.get("values") or []:
            if str(value) not in visible:
                raise ValueError(f"slide {slide_no}: expected value absent: {value}")
    before_stats, _ = pptx_stats(baseline); after_stats, _ = pptx_stats(output)
    if len(before_stats) != len(after_stats):
        raise ValueError("slide count changed during local editing")
    semantic_rows = [{"slide": i, "target": i in targets, "unchanged": b["semantic"] == a["semantic"]}
                     for i, (b, a) in enumerate(zip(before_stats, after_stats), 1)]
    bad_semantic = [r["slide"] for r in semantic_rows if not r["target"] and not r["unchanged"]]
    if bad_semantic:
        raise ValueError(f"non-target semantic changes: {bad_semantic}")
    before_pdf, before_status = render_pdf(baseline, out / "baseline_render")
    after_pdf, after_status = render_pdf(output, out)
    if before_pdf is None or after_pdf is None:
        visual = {"status": "unverified", "reason": "real renderer unavailable", "pages": []}
        complete = False
    else:
        rows = visual_diff(before_pdf, after_pdf, out, targets)
        visual = {"status": "verified" if all(r["pass"] for r in rows) else "failed", "pages": rows,
                  "tolerance": 0.001, "engine": "LibreOffice/soffice + pdftoppm"}
        complete = visual["status"] == "verified"
    write_json(out / "semantic_diff.json", semantic_rows)
    write_json(out / "visual_diff.json", visual)
    write_json(out / "edit_log.json", {"operations": operations})
    write_json(out / "rollback_manifest.json", {"baseline": "v0.pptx", "baseline_sha256": sha256(baseline),
                                                "output": output.name, "output_sha256": sha256(output),
                                                "rollback": "replace output with v0.pptx; never edit the input deck"})
    write_json(out / "edit_plan.json", plan)
    result = {"case_id": plan.get("case_id"), "case_status": "complete" if complete else "partial",
              "mode": "edit", "pptx": output.name, "baseline": baseline.name,
              "edit_plan": "edit_plan.json", "edit_log": "edit_log.json",
              "semantic_diff": "semantic_diff.json", "visual_diff": "visual_diff.json",
              "rollback_manifest": "rollback_manifest.json", "export": after_pdf.name if after_pdf else None,
              "pages": plan.get("pages") or []}
    write_json(out / "result.json", result)
    print(json.dumps({"pptx": output.name, "operations": len(operations), "case_status": result["case_status"],
                      "visual_diff": visual["status"]}, ensure_ascii=False, indent=2))
    return 0 if complete else 2


def self_test():
    root = Path(tempfile.mkdtemp(prefix="ppt-edit-v4-")); baseline = root / "source.pptx"
    prs = Presentation()
    for i, text in enumerate(("Background A", "Yield 82%", "Conclusion C"), 1):
        slide = prs.slides.add_slide(prs.slide_layouts[1]); slide.shapes.title.text = f"Page {i}"
        slide.placeholders[1].text = text; slide.notes_slide.notes_text_frame.text = f"Speaker notes {i}"
    prs.save(baseline)
    pages = [{"slide": i, "title": f"Page {i}", "evidence": "synthetic source"} for i in (1, 2, 3)]
    pages[1]["expected_values"] = ["79%"]
    plan = {"case_id": "synthetic", "mode": "edit", "baseline": str(baseline), "target_slides": [2], "pages": pages,
            "operations": [{"op": "replace_substring", "slide": 2, "placeholder_idx": 1,
                            "old_text": "82%", "new_text": "79%", "allow_fact_change": True,
                            "evidence_ref": "synthetic Table 1", "reason": "correct reported yield"}]}
    out = root / "output"
    assert run_edit(plan, out) == 0
    visual = json.loads((out / "visual_diff.json").read_text())
    assert visual["status"] == "verified" and all(r["changed_pixel_ratio"] <= 0.001 for r in visual["pages"] if not r["target"])
    results = {"target_edit_and_real_nontarget_pixel_diff": "PASS"}
    checker = Path(__file__).with_name("ppt_check.py")
    checked = subprocess.run([sys.executable, str(checker), "--result", str(out / "result.json"), "--outdir", str(out)], capture_output=True, text=True)
    assert checked.returncode == 0, checked.stdout
    results["independent_edit_check"] = "PASS"
    bad = copy.deepcopy(plan); bad["operations"][0].pop("allow_fact_change"); bad["operations"][0].pop("evidence_ref")
    try:
        run_edit(bad, root / "unevidenced"); raise AssertionError("unevidenced numeric edit accepted")
    except ValueError as exc:
        assert "evidence_ref" in str(exc)
    results["unevidenced_fact_change_rejected"] = "PASS"
    ambiguous = Presentation(baseline)
    ambiguous.slides[1].shapes.add_textbox(Inches(1), Inches(4), Inches(3), Inches(1)).text = "Also 82%"
    ambiguous_base = root / "ambiguous.pptx"; ambiguous.save(ambiguous_base)
    bad = copy.deepcopy(plan); bad["baseline"] = str(ambiguous_base); bad["operations"][0].pop("placeholder_idx")
    try:
        run_edit(bad, root / "ambiguous"); raise AssertionError("ambiguous target accepted")
    except ValueError as exc:
        assert "unique" in str(exc)
    results["ambiguous_object_target_rejected"] = "PASS"
    tampered = Presentation(out / "edited.pptx"); tampered.slides[0].placeholders[1].text = "Background CHANGED"
    tampered.save(out / "edited.pptx")
    rejected = subprocess.run([sys.executable, str(checker), "--result", str(out / "result.json"), "--outdir", str(out)], capture_output=True, text=True)
    assert rejected.returncode != 0 and "非目标页" in rejected.stdout, rejected.stdout
    results["manual_nontarget_change_rejected"] = "PASS"
    print(json.dumps({"self_test": results, "workspace": str(root)}, ensure_ascii=False, indent=2))
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan")
    ap.add_argument("--outdir", default="/app/output")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    if args.self_test:
        return self_test()
    if not args.plan:
        ap.error("--plan is required")
    return run_edit(json.loads(Path(args.plan).read_text(encoding="utf-8")), args.outdir)


if __name__ == "__main__":
    sys.exit(main())
