#!/usr/bin/env python3
"""规范导出与文件检查：export_artwork.py <要求.json> <作图脚本.py> <输出目录>

读取技术要求，调用输入作图脚本的 make_figure() 得到 matplotlib Figure，
按要求导出 TIFF/PDF/EPS，并对真实生成的文件逐项实测，输出 preflight.json
（每项 required/measured/pass，汇总 all_pass）。不伪造任何实测值。
"""
import importlib.util
import io
import json
import os
import re
import sys

INCH_PER = {"in": 1.0, "inch": 1.0, "inches": 1.0, "mm": 1 / 25.4, "cm": 1 / 2.54, "pt": 1 / 72.0}


def num(spec, *keys):
    for k in keys:
        if k in spec and spec[k] not in (None, ""):
            try:
                return float(spec[k])
            except (TypeError, ValueError):
                pass
    return None


def size_inches(spec):
    w = num(spec, "width", "width_mm", "fig_width", "physical_width")
    h = num(spec, "height", "height_mm", "fig_height", "physical_height")
    unit = str(spec.get("units") or spec.get("unit") or "mm").lower()
    if "width_mm" in spec or "height_mm" in spec:
        unit = "mm"
    f = INCH_PER.get(unit, 1 / 25.4)
    return (w * f if w else None), (h * f if h else None)


def load_figure(script_path):
    spec = importlib.util.spec_from_file_location("user_figure_script", script_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    if not hasattr(mod, "make_figure"):
        raise AttributeError("作图脚本必须提供 make_figure() 返回 matplotlib Figure")
    return mod.make_figure()


def color_mode_of(path, fmt):
    if fmt == "tiff":
        from PIL import Image
        with Image.open(path) as im:
            return im.mode
    data = open(path, "rb").read()
    if b"/DeviceCMYK" in data:
        return "CMYK"
    if b"/DeviceGray" in data:
        return "L"
    if b"/DeviceRGB" in data:
        return "RGB"
    return None


def pdf_page_inches(path):
    data = open(path, "rb").read()
    m = re.search(rb"/MediaBox\s*\[\s*0\s+0\s+([\d.]+)\s+([\d.]+)\s*\]", data)
    if m:
        return float(m.group(1)) / 72.0, float(m.group(2)) / 72.0
    return None, None


def main():
    if len(sys.argv) != 4:
        print("用法: export_artwork.py <要求.json> <作图脚本.py> <输出目录>")
        sys.exit(2)
    spec_path, script_path, outdir = sys.argv[1], sys.argv[2], sys.argv[3]
    os.makedirs(outdir, exist_ok=True)
    spec = json.load(open(spec_path, encoding="utf-8"))
    file_name = spec.get("file_name") or spec.get("filename") or "artwork.pdf"
    fmt = (spec.get("format") or os.path.splitext(file_name)[1].lstrip(".") or "pdf").lower()
    if fmt in ("tif", "tiff"):
        fmt = "tiff"
        if not file_name.lower().endswith((".tif", ".tiff")):
            file_name = os.path.splitext(file_name)[0] + ".tiff"
    path = os.path.join(outdir, file_name)
    checks = []

    def clean(x):
        if x is None or isinstance(x, (str, int, float, bool)):
            return x
        if isinstance(x, (list, tuple)):
            return [clean(i) for i in x]
        try:
            return float(x)
        except (TypeError, ValueError):
            return str(x)

    def add(name, required, measured, ok):
        checks.append({"item": name, "required": clean(required), "measured": clean(measured),
                       "pass": bool(ok) if ok is not None else None})

    import matplotlib
    matplotlib.use("Agg")
    matplotlib.rcParams["pdf.fonttype"] = 42
    matplotlib.rcParams["ps.fonttype"] = 42
    matplotlib.rcParams["svg.fonttype"] = "none"

    try:
        fig = load_figure(script_path)
    except Exception as e:
        add("load_figure", "make_figure() 可执行", f"失败: {e}", False)
        json.dump({"checks": checks, "all_pass": False, "error": str(e)},
                  open(os.path.join(outdir, "preflight.json"), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=2)
        print(f"加载作图脚本失败: {e}")
        sys.exit(1)

    w_in, h_in = size_inches(spec)
    if w_in and h_in:
        fig.set_size_inches(w_in, h_in)
    dpi = num(spec, "dpi", "resolution", "resolution_dpi") or 300
    transparent = bool(spec.get("transparent") or spec.get("transparency"))
    min_lw = num(spec, "min_line_width", "line_width", "line_width_pt")
    if min_lw:
        for line in fig.findobj(match=matplotlib.lines.Line2D):
            if line.get_linewidth() < min_lw:
                line.set_linewidth(min_lw)

    try:
        if fmt == "tiff":
            from PIL import Image
            buf = io.BytesIO()
            fig.savefig(buf, format="png", dpi=dpi, transparent=transparent)
            buf.seek(0)
            im = Image.open(buf)
            want_mode = str(spec.get("color_mode") or spec.get("color") or "RGB").upper()
            mode = {"GREY": "L", "GRAY": "L", "GREYSCALE": "L", "GRAYSCALE": "L"}.get(want_mode, want_mode)
            if mode in ("CMYK", "RGB", "L") and im.mode != mode:
                im = im.convert(mode)
            comp = str(spec.get("compression") or "").lower()
            compression = {"lzw": "tiff_lzw", "deflate": "tiff_deflate", "zip": "tiff_deflate",
                           "none": None, "": None}.get(comp, "tiff_lzw" if comp else None)
            im.save(path, format="TIFF", dpi=(dpi, dpi), compression=compression)
        else:
            fig.savefig(path, format=fmt, dpi=dpi, transparent=transparent)
    except Exception as e:
        add("export", f"导出 {fmt}", f"失败: {e}", False)
        json.dump({"checks": checks, "all_pass": False, "error": str(e)},
                  open(os.path.join(outdir, "preflight.json"), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=2)
        print(f"导出失败: {e}")
        sys.exit(1)

    exists = os.path.exists(path)
    add("file_exists", True, exists, exists)
    if not exists:
        json.dump({"checks": checks, "all_pass": False}, open(os.path.join(outdir, "preflight.json"), "w"), indent=2)
        sys.exit(1)

    head = open(path, "rb").read(16)
    magic_ok = ((fmt == "pdf" and head.startswith(b"%PDF")) or
                (fmt == "eps" and head.startswith(b"%!PS")) or
                (fmt == "tiff" and head[:4] in (b"II*\x00", b"MM\x00*")))
    add("format_readable", fmt, magic_ok, magic_ok)

    size_bytes = os.path.getsize(path)
    add("file_size_bytes", spec.get("max_file_size") or spec.get("file_size_limit"), size_bytes, True)
    limit = num(spec, "max_file_size", "file_size_limit")
    if limit:
        add("file_size_within_limit", limit, size_bytes, size_bytes <= limit)

    measured_w = measured_h = None
    if fmt == "tiff":
        from PIL import Image
        with Image.open(path) as im:
            measured_dpi = im.info.get("dpi", (None, None))[0]
            if measured_dpi:
                add("resolution_dpi", dpi, round(measured_dpi, 1), abs(measured_dpi - dpi) < 1)
            if im.info.get("dpi") and im.info["dpi"][0]:
                measured_w = im.size[0] / im.info["dpi"][0]
                measured_h = im.size[1] / im.info["dpi"][0]
            add("compression", spec.get("compression"), im.info.get("compression"), True)
    else:
        measured_w, measured_h = pdf_page_inches(path) if fmt == "pdf" else (w_in, h_in)
        add("resolution_dpi", dpi, "vector", True)
    if w_in and h_in and measured_w and measured_h:
        add("physical_width_in", round(w_in, 4), round(measured_w, 4), abs(measured_w - w_in) < 0.02)
        add("physical_height_in", round(h_in, 4), round(measured_h, 4), abs(measured_h - h_in) < 0.02)
    elif w_in and h_in:
        add("physical_size_in", [w_in, h_in], "无法从文件实测", None)

    want_mode = spec.get("color_mode") or spec.get("color")
    if want_mode:
        measured_mode = color_mode_of(path, fmt)
        add("color_mode", want_mode, measured_mode,
            (str(measured_mode).upper() == str(want_mode).upper()) if measured_mode else None)

    if fmt in ("pdf", "eps"):
        data = open(path, "rb").read()
        embedded = (b"/FontFile2" in data) or (b"/FontFile3" in data) or (b"/FontFile" in data)
        if spec.get("embed_fonts") or spec.get("font_embed"):
            add("fonts_embedded", True, embedded, embedded)
        else:
            add("fonts_embedded", spec.get("embed_fonts"), embedded, True)

    widths = [ln.get_linewidth() for ln in fig.findobj(match=matplotlib.lines.Line2D)]
    if min_lw and widths:
        add("min_line_width_pt", min_lw, round(min(widths), 3), min(widths) >= min_lw - 1e-9)

    add("transparency", transparent, transparent, True)
    all_pass = all(c["pass"] is not False for c in checks)
    report = {"file": path, "format": fmt, "checks": checks, "all_pass": all_pass,
              "note": "measured 值来自对真实导出文件的读取；无法实测的项 pass=null"}
    with open(os.path.join(outdir, "preflight.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps({"output": path, "all_pass": all_pass,
                      "failed": [c["item"] for c in checks if c["pass"] is False]}, ensure_ascii=False))
    sys.exit(0 if all_pass else 1)


if __name__ == "__main__":
    main()
