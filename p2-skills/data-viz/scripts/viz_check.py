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


def svg_actual_text(path):
    import xml.etree.ElementTree as ET
    root = ET.fromstring(open(path, encoding="utf-8").read())
    parts = []
    for el in root.iter():
        if el.tag.endswith("text") or el.tag.endswith("tspan"):
            parts.append("".join(el.itertext()))
    return " ".join(parts)


def recompute_p(sig, rows, gc, vc):
    import numpy as np
    from scipy import stats as sps
    order = [str(x) for x in sig.get("groups", [])]
    vals = []
    for name in order:
        xs = []
        for row in rows:
            if str(row.get(gc)) == name:
                try:
                    x = float(row.get(vc))
                    if math.isfinite(x):
                        xs.append(x)
                except (TypeError, ValueError):
                    pass
        vals.append(np.array(xs, dtype=float))
    method = str(sig.get("method") or "").lower().replace("-", "_").replace(" ", "_")
    alternative = sig.get("alternative", "two-sided")
    if "welch" in method and len(vals) == 2:
        return float(sps.ttest_ind(vals[0], vals[1], equal_var=False).pvalue)
    if ("student" in method or method in ("t", "t_test")) and len(vals) == 2:
        return float(sps.ttest_ind(vals[0], vals[1], equal_var=True).pvalue)
    if "mann" in method and len(vals) == 2:
        return float(sps.mannwhitneyu(vals[0], vals[1], alternative=alternative).pvalue)
    if "anova" in method and len(vals) >= 3:
        return float(sps.f_oneway(*vals).pvalue)
    if "kruskal" in method and len(vals) >= 3:
        return float(sps.kruskal(*vals).pvalue)
    raise ValueError(f"不支持的显著性方法或组数：{method}, {order}")


def check_significance_ranges(f, rows, gc, vc, fid):
    import numpy as np
    v = []
    for sig in f.get("significance") or []:
        try:
            actual_p = recompute_p(sig, rows, gc, vc)
            reported_p = sig.get("p") if "p" in sig else sig.get("p_value")
            if reported_p is not None and not close(reported_p, actual_p):
                v.append(f"{fid} 显著性 p={reported_p} 与复算 {actual_p:.8g} 不符")
            mark = sig.get("mark", sig.get("stars"))
            alpha = float(sig.get("alpha", f.get("alpha", 0.05)))
            if mark not in (None, "", "ns", "none", False) and actual_p >= alpha:
                v.append(f"{fid} p={actual_p:.6g} 未达 alpha={alpha} 却标显著性 {mark}")
        except Exception as e:
            v.append(f"{fid} 显著性复算失败：{e}")
    for rg in f.get("ranges") or []:
        vals = []
        if rg.get("source") == "group_means":
            for name in sorted({str(row.get(gc)) for row in rows}):
                xs = []
                for row in rows:
                    if str(row.get(gc)) == name:
                        try:
                            xs.append(float(row.get(vc)))
                        except (TypeError, ValueError):
                            pass
                if xs:
                    vals.append(statistics.mean(xs))
        else:
            for row in rows:
                try:
                    vals.append(float(row.get(vc)))
                except (TypeError, ValueError):
                    pass
        vals = [x for x in vals if math.isfinite(x)]
        if not vals:
            v.append(f"{fid} 范围复算无数值"); continue
        if rg.get("transform") == "log10":
            if any(x <= 0 for x in vals):
                v.append(f"{fid} 对数范围含非正值"); continue
            vals = [math.log10(x) for x in vals]
        actual = [min(vals), max(vals)]
        for key, a in (("min", actual[0]), ("max", actual[1])):
            if key in rg and not close(rg[key], a):
                v.append(f"{fid} {rg.get('kind', 'range')} {key}={rg[key]} 与源数据 {a:.8g} 不符")
    return v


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
            if key == "svg":
                if b"<text" not in data:
                    v.append(f"{fid} SVG 未保留可编辑文本")
                else:
                    actual_text = svg_actual_text(resolve(fp))
                    required_text = list(f.get("required_text") or []) + list(spec.get("required_text") or [])
                    for text in required_text:
                        if str(text) not in actual_text:
                            v.append(f"{fid} 实际 SVG 缺必需文本：{text}")
        data_path = f.get("data") or spec.get("data")
        groups = f.get("groups") or []
        gc, vc = f.get("group_column") or spec.get("group_column"), f.get("value_column") or spec.get("value_column")
        needs_data = bool(groups or f.get("significance") or f.get("ranges"))
        if needs_data and not (data_path and gc and vc):
            v.append(f"{fid} 需复算但缺 data/group_column/value_column"); continue
        if not needs_data:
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
        v.extend(check_significance_ranges(f, rows, gc, vc, fid))
    if not (r.get("visual_check") or r.get("visual_checks") or artifacts.get("visual_check")):
        v.append("缺最终尺寸视觉检查记录")
    m["violation_count"] = len(v)
    print(json.dumps({"metrics": m, "info": info, "violations": v[:20]}, ensure_ascii=False, indent=2))
    sys.exit(0 if not v else 1)


if __name__ == "__main__":
    main()
