#!/usr/bin/env python3
"""科研可视化 v3 核验：真实导出 + 从源数据重算聚合值/误差 + 最终交付结构。
用法：python3 scripts/viz_check.py --result /app/output/result.json [--outdir /app/output]
figure_spec.json 需声明 data 和 figures；每组可含 name/n/mean/sd/sem/ci95。
纯标准库 + 可选 scipy（CI 复算不可用时明确跳过）。"""
import argparse, csv, json, math, os, statistics, struct, sys


def close(a, b):
    try:
        return math.isclose(float(a), float(b), rel_tol=2e-3, abs_tol=1e-8)
    except (TypeError, ValueError):
        return False


def png_info(path):
    with open(path, "rb") as f:
        if f.read(8) != b"\x89PNG\r\n\x1a\n":
            return {}
        f.read(4)
        if f.read(4) != b"IHDR":
            return {}
        w, h = struct.unpack(">II", f.read(8))
        dpi = None
        f.seek(8)
        while True:
            b = f.read(8)
            if len(b) < 8:
                break
            ln, typ = struct.unpack(">I4s", b)
            if typ == b"pHYs":
                data = f.read(ln)
                if len(data) >= 9:
                    x, _, unit = struct.unpack(">IIB", data[:9])
                    if unit == 1:
                        dpi = round(x * 0.0254)
                break
            f.seek(ln + 4, 1)
            if typ == b"IEND":
                break
        return {"width": w, "height": h, "dpi": dpi}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--result", default="/app/output/result.json")
    ap.add_argument("--outdir", default="/app/output")
    ap.add_argument("--spec", default=None)
    a = ap.parse_args()
    try:
        r = json.load(open(a.result, encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError) as e:
        print(json.dumps({"error": str(e)}, ensure_ascii=False)); sys.exit(2)
    v, m, info = [], {}, []
    resolve = lambda p: p if os.path.isabs(p) else os.path.join(a.outdir, p)
    artifacts = r.get("artifacts", {})
    sp = a.spec or r.get("figure_spec") or artifacts.get("figure_spec")
    if not sp and os.path.exists(os.path.join(a.outdir, "figure_spec.json")):
        sp = "figure_spec.json"
    if not sp:
        v.append("缺 figure_spec.json")
        print(json.dumps({"violations": v}, ensure_ascii=False, indent=2)); sys.exit(1)
    try:
        spec = json.load(open(resolve(sp), encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError) as e:
        v.append(f"figure_spec 不可读：{e}")
        print(json.dumps({"violations": v}, ensure_ascii=False, indent=2)); sys.exit(1)
    try:
        from scipy.stats import t as student_t
    except ImportError:
        student_t = None
        info.append("scipy 不可用：跳过 CI 数值复算")
    figs = spec.get("figures") or []
    if not figs:
        v.append("figure_spec 未列出 figures")
    m["figure_count"] = len(figs)
    for i, f in enumerate(figs, 1):
        fid = f.get("id") or f"figure_{i}"
        path = f.get("path") or f.get("file")
        if not path:
            v.append(f"{fid} 缺图稿路径"); continue
        full = resolve(path)
        if not os.path.exists(full):
            v.append(f"{fid} 图稿不存在：{path}"); continue
        if not (f.get("caption") or f.get("caption_file")):
            v.append(f"{fid} 缺图注")
        if path.lower().endswith(".png"):
            pi = png_info(full)
            required_dpi = (f.get("export") or {}).get("dpi", 300)
            if pi.get("dpi") and pi["dpi"] < required_dpi:
                v.append(f"{fid} PNG {pi['dpi']} dpi < {required_dpi}")
        for key in ("svg", "pdf"):
            fp = f.get(key)
            if not fp:
                continue
            if not os.path.exists(resolve(fp)):
                v.append(f"{fid} {key.upper()} 不存在：{fp}"); continue
            data = open(resolve(fp), "rb").read()
            if key == "pdf" and not data.startswith(b"%PDF"):
                v.append(f"{fid} PDF 文件头无效")
            if key == "pdf" and (f.get("export") or {}).get("embed_fonts") and b"/FontFile" not in data:
                v.append(f"{fid} PDF 未检测到嵌入字体")
            if key == "svg" and b"<text" not in data:
                v.append(f"{fid} SVG 未保留可编辑文本")
        data_path = f.get("data") or spec.get("data")
        groups = f.get("groups") or []
        gc, vc = f.get("group_column") or spec.get("group_column"), f.get("value_column") or spec.get("value_column")
        if groups and not (data_path and gc and vc):
            v.append(f"{fid} 有组级数字但缺 data/group_column/value_column"); continue
        if not groups:
            continue
        try:
            with open(resolve(data_path), newline="", encoding="utf-8") as fh:
                rows = list(csv.DictReader(fh))
        except FileNotFoundError:
            v.append(f"{fid} 源数据不存在：{data_path}"); continue
        for g in groups:
            name = str(g.get("name"))
            vals = []
            for row in rows:
                if str(row.get(gc)) != name:
                    continue
                try:
                    vals.append(float(row.get(vc)))
                except (TypeError, ValueError):
                    pass
            n = len(vals)
            if not n:
                v.append(f"{fid}/{name} 源数据无可用数值"); continue
            mean = statistics.mean(vals)
            sd = statistics.stdev(vals) if n > 1 else 0.0
            sem = sd / math.sqrt(n)
            for key, actual in (("n", n), ("mean", mean), ("sd", sd), ("sem", sem)):
                if key in g and not close(g[key], actual):
                    v.append(f"{fid}/{name} {key}={g[key]} 与重算 {actual:.8g} 不符")
            ci = g.get("ci95") or g.get("ci")
            if ci and len(ci) == 2 and student_t is not None and n > 1:
                crit = student_t.ppf(0.975, n - 1)
                expected = [mean - crit * sem, mean + crit * sem]
                if not (close(ci[0], expected[0]) and close(ci[1], expected[1])):
                    v.append(f"{fid}/{name} CI 与重算 {expected} 不符")
    if not (r.get("visual_check") or r.get("visual_checks") or artifacts.get("visual_check")):
        v.append("缺最终尺寸视觉检查记录")
    m["violation_count"] = len(v)
    print(json.dumps({"metrics": m, "info": info, "violations": v[:20]}, ensure_ascii=False, indent=2))
    sys.exit(0 if not v else 1)


if __name__ == "__main__":
    main()
