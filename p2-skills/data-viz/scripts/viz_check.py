#!/usr/bin/env python3
"""Independent verification of real figures and source-bound figure_map entries.

python viz_check.py --result /app/output/result.json --outdir /app/output
Does not import visualize.py. Technical checks may pass with visual review pending;
complete status requires an explicit passed final-size visual review.
"""
import argparse, csv, hashlib, json, math, os, struct, sys
import xml.etree.ElementTree as ET
from pathlib import Path
import numpy as np
from scipy import stats as sps


def close(a, b):
    try: return math.isclose(float(a), float(b), rel_tol=2e-3, abs_tol=1e-8)
    except (TypeError, ValueError): return False


def sha256(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def finite(raw):
    if raw is None or str(raw).strip() == "": return None
    try:
        x = float(raw); return x if math.isfinite(x) else None
    except (TypeError, ValueError): return None


def read_rows(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f, delimiter="\t" if Path(path).suffix.lower() in (".tsv", ".tab") else ","))
    for i, row in enumerate(rows, 1): row["_source_row"] = i
    return rows


def row_key(row): return json.dumps({k: v for k, v in row.items() if k != "_source_row"}, sort_keys=True, ensure_ascii=False)


def clean_duplicates(rows, policy):
    seen, kept, duplicates = set(), [], 0
    for row in rows:
        k = row_key(row)
        if k in seen:
            duplicates += 1
            if policy == "fail": raise ValueError("duplicate encountered under fail policy")
            if policy == "exclude_exact": continue
        seen.add(k); kept.append(row)
    return kept, duplicates


def numeric_fields(figure):
    if figure["type"] == "correlation_heatmap": return list(figure.get("fields") or [])
    return [figure.get(k) for k in ("x", "y", "value", "value_column", "color") if figure.get(k)]


def prepare(rows, figure, spec):
    numeric = numeric_fields(figure)
    categorical = [figure.get(k) for k in ("group", "group_column", "facet", "facet_column") if figure.get(k)]
    policy = (spec.get("data_policy") or {}).get("missing", "exclude"); kept = []
    for row in rows:
        missing = any(finite(row.get(f)) is None for f in numeric) or any(not str(row.get(f) or "").strip() for f in categorical)
        if missing:
            if policy == "fail": raise ValueError("missing value under fail policy")
            continue
        item = dict(row)
        for field in numeric: item[field] = finite(row[field])
        kept.append(item)
    return kept


def stats_for(values, alpha=0.05):
    x = np.array(values, dtype=float); n = len(x)
    mean = float(np.mean(x)); sd = float(np.std(x, ddof=1)) if n > 1 else 0.0; sem = sd / math.sqrt(n)
    out = {"n": n, "mean": mean, "sd": sd, "sem": sem, "median": float(np.median(x))}
    if n > 1:
        crit = float(sps.t.ppf(1 - alpha / 2, n - 1)); out["ci95"] = [mean - crit * sem, mean + crit * sem]
    return out


def p_value(method, x, y, alternative="two-sided"):
    method = method.lower().replace("-", "_").replace(" ", "_")
    if method in ("welch", "welch_t"): return float(sps.ttest_ind(x, y, equal_var=False).pvalue)
    if method in ("student", "student_t", "t", "t_test"): return float(sps.ttest_ind(x, y, equal_var=True).pvalue)
    if method in ("mann", "mann_whitney", "mannwhitneyu"): return float(sps.mannwhitneyu(x, y, alternative=alternative).pvalue)
    raise ValueError("unsupported significance method")


def star_mark(p): return "***" if p < .001 else "**" if p < .01 else "*" if p < .05 else "ns"


def png_info(path):
    with open(path, "rb") as f:
        if f.read(8) != b"\x89PNG\r\n\x1a\n": raise ValueError("invalid PNG signature")
        f.read(4)
        if f.read(4) != b"IHDR": raise ValueError("invalid PNG IHDR")
        w, h = struct.unpack(">II", f.read(8)); dpi = None; f.seek(8)
        while True:
            b = f.read(8)
            if len(b) < 8: break
            length, kind = struct.unpack(">I4s", b)
            if kind == b"pHYs":
                data = f.read(length)
                if len(data) >= 9:
                    x, _, unit = struct.unpack(">IIB", data[:9])
                    if unit == 1: dpi = round(x * .0254)
                break
            f.seek(length + 4, 1)
            if kind == b"IEND": break
        return w, h, dpi


def svg_text(path):
    root = ET.parse(path).getroot()
    return " ".join("".join(el.itertext()) for el in root.iter() if el.tag.endswith("text") or el.tag.endswith("tspan"))


def compare_group_stats(fmap, rows, figure, spec):
    v = []; gc = figure.get("group") or figure.get("group_column") or spec.get("group_column")
    vc = figure.get("value") or figure.get("value_column") or spec.get("value_column")
    alpha = float(figure.get("alpha", spec.get("alpha", .05)))
    names = [str(x) for x in figure.get("groups") or sorted({str(r.get(gc)) for r in rows})]
    expected = []
    for name in names:
        subset = [r for r in rows if str(r.get(gc)) == name]; vals = [r[vc] for r in subset]
        stat = stats_for(vals, alpha); expected.append((name, vals, subset, stat))
        match = next((g for g in fmap.get("groups", []) if str(g.get("name")) == name), None)
        if not match: v.append(f"{figure['id']} 缺组 {name} 的实际映射"); continue
        for field in ("n", "mean", "sd", "sem", "median"):
            if field in stat and not close(match.get(field), stat[field]):
                label = "均值" if field == "mean" else field
                v.append(f"{figure['id']}/{name} {label} 与源数据复算不符")
        if "ci95" in stat and not all(close(a, b) for a, b in zip(match.get("ci95") or [], stat["ci95"])):
            v.append(f"{figure['id']}/{name} CI 与复算不符")
        if figure["type"] == "box":
            if match.get("values") != vals or match.get("source_rows") != [r["_source_row"] for r in subset]:
                v.append(f"{figure['id']}/{name} 箱线图原始值或行号不符")
    if figure["type"] == "grouped_bar":
        error = figure.get("error", "ci95")
        if fmap.get("error_definition") != error: v.append(f"{figure['id']} 误差定义不一致")
        for bar, (name, vals, subset, stat) in zip(fmap.get("bars", []), expected):
            if bar.get("group") != name or not close(bar.get("height"), stat["mean"]): v.append(f"{figure['id']} 柱高均值与源数据不符")
            if error == "ci95":
                if not close(bar.get("error_low"), stat["mean"] - stat["ci95"][0]) or not close(bar.get("error_high"), stat["ci95"][1] - stat["mean"]):
                    v.append(f"{figure['id']}/{name} 误差线与 CI 不符")
            elif error in ("sd", "sem") and (not close(bar.get("error_low"), stat[error]) or not close(bar.get("error_high"), stat[error])):
                v.append(f"{figure['id']}/{name} 误差线与 {error} 不符")
        by_name = {name: vals for name, vals, _, _ in expected}
        for actual, declared in zip(fmap.get("significance", []), figure.get("significance") or []):
            pair = [str(x) for x in declared["groups"]]; p = p_value(declared.get("method", "welch"), by_name[pair[0]], by_name[pair[1]], declared.get("alternative", "two-sided"))
            if actual.get("groups") != pair or not close(actual.get("p"), p): v.append(f"{figure['id']} 显著性 p 值与复算不符")
            mark = star_mark(p) if declared.get("mark", "auto") == "auto" else declared["mark"]
            if actual.get("mark") != mark or actual.get("text") != mark: v.append(f"{figure['id']} 显著性标记与 p 值不符")
            if mark != "ns" and p >= float(declared.get("alpha", alpha)): v.append(f"{figure['id']} 未达显著性却标星")
    return v


def verify_figure(figure, fmap, rows, spec, outdir):
    v = []; fid = figure["id"]
    if figure.get("wide_value_columns"):
        wide_rows = []
        for source_row in rows:
            for name, column in figure["wide_value_columns"].items():
                wide_rows.append({"_source_row": source_row["_source_row"], "__wide_group": str(name), "__wide_value": source_row.get(column)})
        rows = wide_rows
        figure = dict(figure, group_column="__wide_group", value_column="__wide_value", groups=list(figure["wide_value_columns"]))
    prepared = prepare(rows, figure, spec)
    if fmap.get("source_rows") != [r["_source_row"] for r in prepared]: v.append(f"{fid} 实际绘图源行号与缺失/重复策略不符")
    if fmap.get("type") != figure["type"]: v.append(f"{fid} 图型映射不符")
    files = fmap.get("files") or {}
    for kind in ("png", "svg", "pdf"):
        record = files.get(kind) or {}; path = record.get("path")
        if not path or not os.path.isfile(os.path.join(outdir, path)):
            v.append(f"{fid} 缺真实 {kind.upper()}"); continue
        full = os.path.join(outdir, path)
        if record.get("sha256") != sha256(full): v.append(f"{fid} {kind.upper()} 哈希与 figure_map 不符")
        if kind == "png":
            try:
                w, h, dpi = png_info(full); required = int((figure.get("export") or spec.get("export") or {}).get("dpi", 300))
                if not dpi or dpi < required: v.append(f"{fid} PNG DPI {dpi} < {required}")
                if w < 100 or h < 100: v.append(f"{fid} PNG 像素尺寸异常")
            except Exception as exc: v.append(f"{fid} PNG 不可解码：{exc}")
        elif kind == "svg":
            text = svg_text(full)
            if not text.strip(): v.append(f"{fid} SVG 未保留可编辑文本")
            for required in figure.get("required_text") or []:
                if str(required) not in text: v.append(f"{fid} SVG 缺必需文本：{required}")
            for panel in fmap.get("panels") or []:
                for field in ("xlabel", "ylabel", "panel_label"):
                    value = panel.get(field)
                    if value and str(value) not in text: v.append(f"{fid} SVG 缺实际轴/面板文本：{value}")
        elif not open(full, "rb").read(4) == b"%PDF": v.append(f"{fid} PDF 文件头无效")
    typ = figure["type"]
    if typ in ("grouped_bar", "box"): v.extend(compare_group_stats(fmap, prepared, figure, spec))
    if typ in ("scatter", "line"):
        xf, yf = figure.get("x"), figure.get("y")
        expected = {r["_source_row"]: r for r in prepared}
        points = [p for series in fmap.get("series", []) for p in series.get("points", [])]
        if {p.get("source_row") for p in points} != set(expected): v.append(f"{fid} 点集与源数据行不一致")
        for point in points:
            source = expected.get(point.get("source_row"))
            if not source: continue
            for field, key in ((xf, "x"), (yf, "y")):
                if not close(point.get(key), source[field]): v.append(f"{fid} 点坐标与源数据不符")
            if figure.get("color") and not close(point.get("color"), source[figure["color"]]): v.append(f"{fid} 点色值与源数据不符")
        if figure.get("xscale") == "log" and any(r[xf] <= 0 for r in prepared): v.append(f"{fid} 对数 x 含非正值")
        if figure.get("yscale") == "log" and any(r[yf] <= 0 for r in prepared): v.append(f"{fid} 对数 y 含非正值")
        if figure.get("color"):
            vals = [r[figure["color"]] for r in prepared]; scale = fmap.get("color_scale") or {}
            declared = figure.get("color_range") or [min(vals), max(vals)]
            if not close(scale.get("data_min"), min(vals)) or not close(scale.get("data_max"), max(vals)): v.append(f"{fid} 色标数据范围与源数据不符")
            if not close(scale.get("vmin"), declared[0]) or not close(scale.get("vmax"), declared[1]): v.append(f"{fid} 色标范围与声明不符")
    if typ == "histogram":
        vc = figure.get("value") or figure.get("value_column") or spec.get("value_column")
        vals = [r[vc] for r in prepared]; counts, edges = np.histogram(vals, bins=figure.get("bins", 10)); actual = fmap.get("histogram") or {}
        if actual.get("counts") != counts.astype(int).tolist() or not np.allclose(actual.get("bin_edges") or [], edges): v.append(f"{fid} 直方图计数/边界与源数据不符")
        if actual.get("values") != vals: v.append(f"{fid} 直方图原始值不一致")
    if typ == "correlation_heatmap":
        fields = figure.get("fields") or []; matrix = np.array([[r[f] for f in fields] for r in prepared]); corr = np.corrcoef(matrix, rowvar=False)
        actual = fmap.get("correlation") or {}
        if actual.get("fields") != fields or not np.allclose(actual.get("matrix") or [], corr): v.append(f"{fid} 相关矩阵与源数据不符")
        scale = actual.get("color_scale") or {}; declared = [figure.get("vmin", -1), figure.get("vmax", 1)]
        if not close(scale.get("vmin"), declared[0]) or not close(scale.get("vmax"), declared[1]): v.append(f"{fid} 热图色标范围不符")
    panels = fmap.get("panels") or []
    if figure.get("share_scales") and len(panels) > 1:
        if len({tuple(p.get("xlim") or []) for p in panels}) != 1 or len({tuple(p.get("ylim") or []) for p in panels}) != 1:
            v.append(f"{fid} 多面板声明共享尺度但实际范围不同")
    for panel in panels:
        if figure.get("xlim") and not np.allclose(panel.get("xlim") or [], figure["xlim"]): v.append(f"{fid} x 轴范围与声明不符")
        if figure.get("ylim") and not np.allclose(panel.get("ylim") or [], figure["ylim"]): v.append(f"{fid} y 轴范围与声明不符")
    return v


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--result", default="/app/output/result.json"); ap.add_argument("--outdir", default="/app/output")
    args = ap.parse_args(); v, m, info = [], {}, []; resolve = lambda p: p if os.path.isabs(p) else os.path.join(args.outdir, p)
    try:
        result = json.load(open(resolve(args.result), encoding="utf-8"))
        spec = json.load(open(resolve(result.get("figure_spec") or "figure_spec.json"), encoding="utf-8"))
        mapping = json.load(open(resolve(result.get("figure_map") or "figure_map.json"), encoding="utf-8"))
        run = json.load(open(resolve(result.get("run") or "run.json"), encoding="utf-8"))
        rows = read_rows(spec["data"]); policy = (spec.get("data_policy") or {}).get("duplicates", "keep")
        kept, duplicates = clean_duplicates(rows, policy)
        if run.get("source_sha256") != sha256(spec["data"]): v.append("源数据哈希与 run.json 不符")
        if run.get("spec_sha256") != hashlib.sha256(json.dumps(spec, sort_keys=True).encode()).hexdigest(): v.append("规格哈希与 run.json 不符")
        if run.get("rows_input") != len(rows) or run.get("exact_duplicate_extra_rows") != duplicates or run.get("rows_after_duplicate_policy") != len(kept): v.append("重复记录账与源数据不符")
        maps = {f.get("id"): f for f in mapping.get("figures") or []}
        for figure in spec.get("figures") or []:
            fmap = maps.get(figure.get("id"))
            if not fmap: v.append(f"figure_map 缺 {figure.get('id')}"); continue
            v.extend(verify_figure(figure, fmap, kept, spec, args.outdir))
            caption = Path(args.outdir) / f"{figure['id']}_caption.md"
            if not caption.is_file() or not caption.read_text(encoding="utf-8").strip(): v.append(f"{figure['id']} 缺真实图注")
        visual = result.get("visual_check") or {}
        passed_visual = (isinstance(visual, dict) and visual.get("status") == "passed") or visual is True
        if result.get("case_status") == "complete" and not passed_visual: v.append("complete 但最终尺寸视觉检查未通过")
        if not passed_visual: info.append("技术检查通过不代表视觉检查完成；当前应为 partial")
        m.update({"figures": len(maps), "visual_review_passed": passed_visual, "violation_count": len(v)})
    except Exception as exc:
        v.append(f"核验输入或复算失败：{exc}"); m["violation_count"] = len(v)
    print(json.dumps({"metrics": m, "info": info, "violations": v[:30]}, ensure_ascii=False, indent=2))
    return 0 if not v else 1


if __name__ == "__main__": sys.exit(main())
