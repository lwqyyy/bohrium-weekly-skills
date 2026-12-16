#!/usr/bin/env python3
"""Executable scientific visualization with source-bound figure maps.

python visualize.py --spec /app/work/figure_spec.json --outdir /app/output
python visualize.py --self-test

Core types: scatter, line, histogram, box, grouped_bar, correlation_heatmap.
Dependencies: numpy/scipy/matplotlib. Technical success leaves visual review pending;
case_status=complete requires an actual human/agent preview inspection afterward.
"""
import argparse, csv, datetime, hashlib, json, math, os, shutil, subprocess, sys, tempfile
from pathlib import Path
import numpy as np
from scipy import stats as sps
import matplotlib
from matplotlib import font_manager, ticker
_installed_fonts = {f.name for f in font_manager.fontManager.ttflist}
_cjk_font = next((name for name in ("Noto Sans CJK SC", "Noto Sans CJK JP", "Droid Sans Fallback") if name in _installed_fonts), None)
_font_chain = ([_cjk_font] if _cjk_font else []) + ["DejaVu Sans", "Arial Unicode MS", "SimHei"]
matplotlib.use("Agg")
matplotlib.rcParams.update({"svg.fonttype": "none", "pdf.fonttype": 42, "ps.fonttype": 42,
                            "font.family": "sans-serif", "font.sans-serif": _font_chain,
                            "axes.unicode_minus": False})
import matplotlib.pyplot as plt

PALETTE = ["#0072B2", "#D55E00", "#009E73", "#CC79A7", "#E69F00", "#56B4E9", "#F0E442", "#000000"]
MARKERS = ["o", "s", "^", "D", "v", "P", "X"]
LINESTYLES = ["-", "--", "-.", ":"]


def write_json(path, obj):
    Path(path).write_text(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")


def sha256(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read_rows(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f, delimiter="\t" if Path(path).suffix.lower() in (".tsv", ".tab") else ","))
    for i, row in enumerate(rows, 1): row["_source_row"] = i
    return rows


def row_key(row): return json.dumps({k: v for k, v in row.items() if k != "_source_row"}, sort_keys=True, ensure_ascii=False)


def apply_duplicates(rows, policy):
    if policy not in ("keep", "fail", "exclude_exact"): raise ValueError("invalid duplicate policy")
    seen, kept, duplicates = set(), [], 0
    for row in rows:
        key = row_key(row)
        if key in seen:
            duplicates += 1
            if policy == "fail": raise ValueError("exact duplicate encountered with duplicates=fail")
            if policy == "exclude_exact": continue
        seen.add(key); kept.append(row)
    return kept, duplicates


def finite(raw):
    if raw is None or str(raw).strip() == "": return None
    try:
        value = float(raw)
        return value if math.isfinite(value) else None
    except (TypeError, ValueError): return None


def numeric_fields(figure):
    typ = figure["type"]
    if typ == "correlation_heatmap": return list(figure.get("fields") or [])
    fields = [figure.get(k) for k in ("x", "y", "value", "value_column", "color") if figure.get(k)]
    return fields


def prepare(rows, figure, spec):
    fields = numeric_fields(figure)
    categorical = [figure.get(k) for k in ("group", "group_column", "facet", "facet_column") if figure.get(k)]
    policy = (spec.get("data_policy") or {}).get("missing", "exclude")
    kept, excluded = [], 0
    for row in rows:
        missing = any(finite(row.get(field)) is None for field in fields) or any(not str(row.get(field) or "").strip() for field in categorical)
        if missing:
            excluded += 1
            if policy == "fail": raise ValueError(f"missing/invalid value at source row {row['_source_row']}")
            continue
        item = dict(row)
        for field in fields: item[field] = finite(row[field])
        kept.append(item)
    if policy not in ("exclude", "fail"): raise ValueError("missing policy must be exclude or fail")
    return kept, excluded


def stats_for(values, alpha=0.05):
    x = np.array(values, dtype=float); n = len(x)
    if not n: return {"n": 0}
    mean = float(np.mean(x)); sd = float(np.std(x, ddof=1)) if n > 1 else 0.0; sem = sd / math.sqrt(n)
    out = {"n": n, "mean": mean, "sd": sd, "sem": sem, "median": float(np.median(x))}
    if n > 1:
        crit = float(sps.t.ppf(1 - alpha / 2, n - 1)); out["ci95"] = [mean - crit * sem, mean + crit * sem]
    else: out["ci95"] = [None, None]
    return out


def p_value(method, x, y, alternative="two-sided"):
    method = method.lower().replace("-", "_").replace(" ", "_")
    if method in ("welch", "welch_t"): return float(sps.ttest_ind(x, y, equal_var=False).pvalue)
    if method in ("student", "student_t", "t", "t_test"): return float(sps.ttest_ind(x, y, equal_var=True).pvalue)
    if method in ("mann", "mann_whitney", "mannwhitneyu"): return float(sps.mannwhitneyu(x, y, alternative=alternative).pvalue)
    raise ValueError(f"unsupported significance method: {method}")


def star_mark(p):
    if p < 0.001: return "***"
    if p < 0.01: return "**"
    if p < 0.05: return "*"
    return "ns"


def group_order(rows, field, declared):
    return [str(x) for x in declared] if declared else sorted({str(row.get(field)) for row in rows})


def axis_map(ax, panel=None):
    return {"xlabel": ax.get_xlabel(), "ylabel": ax.get_ylabel(), "title": ax.get_title(),
            "xscale": ax.get_xscale(), "yscale": ax.get_yscale(),
            "xlim": list(ax.get_xlim()), "ylim": list(ax.get_ylim()),
            "panel_label": panel}


def base_map(figure, rows, excluded):
    return {"id": figure["id"], "type": figure["type"], "source_rows": [r["_source_row"] for r in rows],
            "excluded_missing_or_invalid": excluded, "panels": [], "required_text": figure.get("required_text") or []}


def draw_figure(figure, source_rows, spec, outdir):
    typ = figure["type"]
    if figure.get("wide_value_columns"):
        if typ not in ("grouped_bar", "box"): raise ValueError("wide_value_columns supports grouped_bar/box only")
        wide_rows = []
        for source_row in source_rows:
            for name, column in figure["wide_value_columns"].items():
                wide_rows.append({"_source_row": source_row["_source_row"], "__wide_group": str(name), "__wide_value": source_row.get(column)})
        source_rows = wide_rows
        figure = dict(figure, group_column="__wide_group", value_column="__wide_value", groups=list(figure["wide_value_columns"]))
    facet_field = figure.get("facet") or figure.get("facet_column")
    if facet_field and typ not in ("scatter", "line"):
        raise ValueError(f"{figure['id']}: facets are currently supported for scatter/line only")
    rows, excluded = prepare(source_rows, figure, spec)
    if not rows and typ != "correlation_heatmap": raise ValueError(f"{figure['id']}: no usable rows")
    facets = group_order(rows, facet_field, figure.get("facets")) if facet_field else [None]
    export = figure.get("export") or spec.get("export") or {}
    width = float(export.get("width_mm", 90 * max(1, len(facets)))) / 25.4
    height = float(export.get("height_mm", 70)) / 25.4
    share = bool(figure.get("share_scales", bool(facet_field)))
    fig, axes = plt.subplots(1, len(facets), figsize=(width, height), squeeze=False, sharex=share, sharey=share)
    fmap = base_map(figure, rows, excluded); captions = []
    gc = figure.get("group") or figure.get("group_column") or spec.get("group_column")
    vc = figure.get("value") or figure.get("value_column") or spec.get("value_column")
    alpha = float(figure.get("alpha", spec.get("alpha", 0.05)))
    global_color_values = [r[figure["color"]] for r in rows] if figure.get("color") else []
    global_color_range = (figure.get("color_range") or ([min(global_color_values), max(global_color_values)] if global_color_values else [None, None]))
    for panel_index, (ax, facet) in enumerate(zip(axes[0], facets)):
        panel_rows = [r for r in rows if facet_field is None or str(r.get(facet_field)) == facet]
        panel_label = (figure.get("panel_labels") or {}).get(str(facet), str(facet)) if facet is not None else None
        if panel_label: ax.set_title(panel_label)
        if typ in ("scatter", "line"):
            xf, yf = figure.get("x"), figure.get("y")
            if not xf or not yf: raise ValueError(f"{figure['id']}: scatter/line requires x and y")
            if figure.get("xscale") == "log" and any(r[xf] <= 0 for r in panel_rows): raise ValueError("log x contains non-positive values")
            if figure.get("yscale") == "log" and any(r[yf] <= 0 for r in panel_rows): raise ValueError("log y contains non-positive values")
            if figure.get("xscale"): ax.set_xscale(figure["xscale"])
            if figure.get("yscale"): ax.set_yscale(figure["yscale"])
            series_names = group_order(panel_rows, gc, figure.get("groups")) if gc else [None]
            series_maps = []
            for si, name in enumerate(series_names):
                subset = [r for r in panel_rows if gc is None or str(r.get(gc)) == name]
                subset.sort(key=lambda r: r[xf])
                color_values = [r[figure["color"]] for r in subset] if figure.get("color") else None
                if typ == "scatter":
                    kwargs = {"marker": MARKERS[si % len(MARKERS)], "label": name or figure.get("series_label", "Data"),
                              "s": 28, "edgecolors": "black", "linewidths": 0.3}
                    if color_values is not None:
                        artist = ax.scatter([r[xf] for r in subset], [r[yf] for r in subset], c=color_values,
                                            cmap=figure.get("cmap", "viridis"), vmin=global_color_range[0],
                                            vmax=global_color_range[1], **kwargs)
                    else:
                        artist = ax.scatter([r[xf] for r in subset], [r[yf] for r in subset], color=PALETTE[si % len(PALETTE)], **kwargs)
                else:
                    artist = ax.plot([r[xf] for r in subset], [r[yf] for r in subset], marker=MARKERS[si % len(MARKERS)],
                                     linestyle=LINESTYLES[si % len(LINESTYLES)], color=PALETTE[si % len(PALETTE)],
                                     label=name or figure.get("series_label", "Data"))[0]
                series_maps.append({"name": name, "points": [{"source_row": r["_source_row"], "x": r[xf], "y": r[yf],
                                                              **({"color": r[figure["color"]]} if figure.get("color") else {})} for r in subset]})
            fmap.setdefault("series", []).extend(series_maps)
            if figure.get("color"):
                values = [p["color"] for s in series_maps for p in s["points"]]
                cb = fig.colorbar(artist, ax=ax); cb.set_label(figure.get("color_label", figure["color"]))
                fmap["color_scale"] = {"field": figure["color"], "label": cb.ax.get_ylabel(),
                                       "data_min": min(global_color_values), "data_max": max(global_color_values),
                                       "vmin": global_color_range[0], "vmax": global_color_range[1], "cmap": figure.get("cmap", "viridis")}
            if gc or figure.get("series_label"): ax.legend()
            ax.set_xlabel(figure.get("xlabel", xf)); ax.set_ylabel(figure.get("ylabel", yf))
            ax.xaxis.set_major_locator(ticker.MaxNLocator(nbins=4))
            ax.xaxis.set_major_formatter(ticker.StrMethodFormatter("{x:g}"))
            ax.yaxis.set_major_formatter(ticker.StrMethodFormatter("{x:g}"))
            if facet_field: ax.tick_params(axis="x", labelrotation=30)
        elif typ == "histogram":
            values = np.array([r[vc] for r in panel_rows]); bins = figure.get("bins", 10)
            counts, edges, _ = ax.hist(values, bins=bins, color=PALETTE[0], edgecolor="black", linewidth=0.4)
            fmap["histogram"] = {"counts": counts.astype(int).tolist(), "bin_edges": edges.tolist(),
                                 "values": values.tolist(), "source_rows": [r["_source_row"] for r in panel_rows]}
            ax.set_xlabel(figure.get("xlabel", vc)); ax.set_ylabel(figure.get("ylabel", "Count"))
        elif typ == "box":
            names = group_order(panel_rows, gc, figure.get("groups"))
            arrays = [[r[vc] for r in panel_rows if str(r.get(gc)) == name] for name in names]
            ax.boxplot(arrays, tick_labels=names, showmeans=True)
            fmap["groups"] = [dict(stats_for(arr, alpha), name=name,
                                   values=arr, source_rows=[r["_source_row"] for r in panel_rows if str(r.get(gc)) == name])
                              for name, arr in zip(names, arrays)]
            ax.set_xlabel(figure.get("xlabel", gc)); ax.set_ylabel(figure.get("ylabel", vc))
        elif typ == "grouped_bar":
            names = group_order(panel_rows, gc, figure.get("groups")); error = figure.get("error", "ci95")
            arrays = [[r[vc] for r in panel_rows if str(r.get(gc)) == name] for name in names]
            group_stats = [stats_for(arr, alpha) for arr in arrays]
            if len(names) > int(figure.get("max_categories", 30)): raise ValueError("too many categories; filter or aggregate explicitly")
            if error == "ci95" and any(g["n"] < 2 for g in group_stats): raise ValueError("ci95 error bars require n>=2 per group")
            means = [g["mean"] for g in group_stats]
            if error == "ci95": errors = [[g["mean"] - g["ci95"][0] for g in group_stats], [g["ci95"][1] - g["mean"] for g in group_stats]]
            elif error in ("sd", "sem"): errors = [g[error] for g in group_stats]
            elif error in (None, "none"): errors = None
            else: raise ValueError(f"unsupported error definition: {error}")
            bars = ax.bar(np.arange(len(names)), means, yerr=errors, capsize=3 if errors is not None else 0,
                          color=PALETTE[0], edgecolor="black", linewidth=0.5)
            ax.set_xticks(np.arange(len(names)), names); ax.set_xlabel(figure.get("xlabel", gc)); ax.set_ylabel(figure.get("ylabel", vc))
            fmap["groups"] = [dict(g, name=name) for g, name in zip(group_stats, names)]
            fmap["bars"] = [{"group": name, "x": float(bar.get_x() + bar.get_width() / 2), "height": float(bar.get_height()),
                             "error": error, "error_low": None if errors is None else (g["mean"] - g["ci95"][0] if error == "ci95" else g[error]),
                             "error_high": None if errors is None else (g["ci95"][1] - g["mean"] if error == "ci95" else g[error])}
                            for bar, g, name in zip(bars, group_stats, names)]
            significance = []
            for sig in figure.get("significance") or []:
                pair = [str(x) for x in sig["groups"]]
                if pair[0] not in names or pair[1] not in names: raise ValueError("significance group absent")
                p = p_value(sig.get("method", "welch"), arrays[names.index(pair[0])], arrays[names.index(pair[1])], sig.get("alternative", "two-sided"))
                mark = star_mark(p) if sig.get("mark", "auto") == "auto" else sig["mark"]
                if mark != "ns" and p >= float(sig.get("alpha", alpha)): raise ValueError("significant mark without significant p")
                x1, x2 = names.index(pair[0]), names.index(pair[1]); y = max(means) + max([g["sem"] for g in group_stats] + [0.01]) * 2
                ax.plot([x1, x2], [y, y], color="black", linewidth=0.6); ax.text((x1 + x2) / 2, y, mark, ha="center", va="bottom")
                significance.append({"groups": pair, "method": sig.get("method", "welch"), "p": p, "mark": mark,
                                     "alpha": float(sig.get("alpha", alpha)), "text": mark})
            fmap["significance"] = significance
            fmap["error_definition"] = error
        elif typ == "correlation_heatmap":
            fields = figure.get("fields") or []
            if len(fields) < 2: raise ValueError("correlation_heatmap requires at least two fields")
            matrix = np.array([[r[field] for field in fields] for r in panel_rows], dtype=float)
            corr = np.corrcoef(matrix, rowvar=False)
            image = ax.imshow(corr, cmap=figure.get("cmap", "coolwarm"), vmin=figure.get("vmin", -1), vmax=figure.get("vmax", 1))
            ax.set_xticks(range(len(fields)), fields, rotation=45, ha="right"); ax.set_yticks(range(len(fields)), fields)
            cb = fig.colorbar(image, ax=ax); cb.set_label(figure.get("color_label", "Correlation"))
            fmap["correlation"] = {"fields": fields, "matrix": corr.tolist(), "n": len(panel_rows),
                                   "color_scale": {"vmin": image.get_clim()[0], "vmax": image.get_clim()[1], "label": cb.ax.get_ylabel()}}
        else:
            raise ValueError(f"unsupported figure type: {typ}")
    if figure.get("title"): fig.suptitle(figure["title"])
    fig.tight_layout()
    fmap["panels"] = [axis_map(ax, (figure.get("panel_labels") or {}).get(str(facet), str(facet)) if facet is not None else None)
                      for ax, facet in zip(axes[0], facets)]
    stem = figure.get("path") or f"{figure['id']}.png"
    png = outdir / stem; svg = outdir / (figure.get("svg") or f"{figure['id']}.svg"); pdf = outdir / (figure.get("pdf") or f"{figure['id']}.pdf")
    for path in (png, svg, pdf): path.parent.mkdir(parents=True, exist_ok=True)
    dpi = int(export.get("dpi", 300)); fig.savefig(png, dpi=dpi); fig.savefig(svg); fig.savefig(pdf)
    plt.close(fig)
    fmap["files"] = {"png": {"path": str(png.name), "sha256": sha256(png), "dpi": dpi},
                     "svg": {"path": str(svg.name), "sha256": sha256(svg)}, "pdf": {"path": str(pdf.name), "sha256": sha256(pdf)}}
    caption = figure.get("caption") or (f"{figure.get('title', figure['id'])}. n={len(rows)}; excluded missing/invalid={excluded}."
                                        + (f" Error bars: {fmap.get('error_definition')}." if typ == "grouped_bar" else "")
                                        + (" Significance: " + "; ".join(f"{s['groups'][0]} vs {s['groups'][1]}, {s['method']}, p={s['p']:.6g}, {s['mark']}" for s in fmap.get("significance", [])) if fmap.get("significance") else ""))
    fmap["caption"] = caption
    return fmap


def execute(spec_path, outdir):
    out = Path(outdir); out.mkdir(parents=True, exist_ok=True)
    spec = json.loads(Path(spec_path).read_text(encoding="utf-8"))
    rows = read_rows(spec["data"]); policy = (spec.get("data_policy") or {}).get("duplicates", "keep")
    kept, duplicates = apply_duplicates(rows, policy)
    maps = [draw_figure(figure, kept, spec, out) for figure in spec.get("figures") or []]
    write_json(out / "figure_map.json", {"figures": maps})
    write_json(out / "figure_spec.json", spec)
    for fmap in maps:
        (out / f"{fmap['id']}_caption.md").write_text(fmap["caption"] + "\n", encoding="utf-8")
    run = {"source": spec["data"], "source_sha256": sha256(spec["data"]),
           "spec_sha256": hashlib.sha256(json.dumps(spec, sort_keys=True).encode()).hexdigest(),
           "rows_input": len(rows), "rows_after_duplicate_policy": len(kept), "exact_duplicate_extra_rows": duplicates,
           "duplicate_policy": policy, "python": sys.version, "matplotlib": matplotlib.__version__,
           "numpy": np.__version__, "scipy": __import__("scipy").__version__, "seed": spec.get("seed"),
           "status": "generated_pending_visual_review", "utc": datetime.datetime.now(datetime.timezone.utc).isoformat()}
    write_json(out / "run.json", run)
    result = {"case_id": spec.get("case_id", "visualization"), "case_status": "partial", "status": "partial",
              "figure_spec": "figure_spec.json", "figure_map": "figure_map.json", "run": "run.json",
              "figures": [{"id": f["id"], "path": f["files"]["png"]["path"], "svg": f["files"]["svg"]["path"],
                           "pdf": f["files"]["pdf"]["path"], "caption_file": f"{f['id']}_caption.md"} for f in maps],
              "visual_check": {"status": "pending", "reason": "final-size PNG previews require actual inspection"},
              "sources": [spec["data"]], "uncertainty": "visual review pending",
              "change_log": ["Generated real SVG/PDF/PNG figures and source-bound figure maps"]}
    write_json(out / "result.json", result)
    print(json.dumps({"status": "generated_pending_visual_review", "figures": len(maps), "outdir": str(out)}, ensure_ascii=False))
    return 0


def self_test():
    root = Path(tempfile.mkdtemp(prefix="viz-v5-")); checker = Path(__file__).with_name("viz_check.py")
    source = root / "source.csv"
    rows = []
    for group, values in (("A", [1, 2, 3, 4]), ("B", [2, 4, 6, 8])):
        for i, value in enumerate(values):
            rows.append({"group": group, "value": value, "x": i + 1, "y": value * 2, "color": value / 2, "facet": "F1" if i < 2 else "F2", "z": value + i})
    messy = rows + [rows[0], {"group": "A", "value": "", "x": 9, "y": 1, "color": 1, "facet": "F1", "z": 1}]
    with open(source, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(messy[0])); writer.writeheader(); writer.writerows(messy)
    figures = [
        {"id": "bars", "type": "grouped_bar", "group_column": "group", "value_column": "value", "ylabel": "数值 (a.u.)",
         "required_text": ["数值 (a.u.)"], "significance": [{"method": "welch", "groups": ["A", "B"], "mark": "auto"}]},
        {"id": "scatter", "type": "scatter", "x": "x", "y": "y", "color": "color", "facet": "facet", "share_scales": True,
         "panel_labels": {"F1": "(a)", "F2": "(b)"}, "required_text": ["(a)", "(b)"]},
        {"id": "hist", "type": "histogram", "value_column": "value", "bins": 4},
        {"id": "box", "type": "box", "group_column": "group", "value_column": "value"},
        {"id": "line", "type": "line", "x": "x", "y": "y", "group_column": "group"},
        {"id": "corr", "type": "correlation_heatmap", "fields": ["value", "y", "z"]},
        {"id": "widebars", "type": "grouped_bar", "wide_value_columns": {"A": "value", "B": "y"}, "error": "sem"},
    ]
    spec = {"case_id": "synthetic", "data": str(source), "data_policy": {"missing": "exclude", "duplicates": "exclude_exact"},
            "export": {"dpi": 300, "width_mm": 100, "height_mm": 75}, "figures": figures}
    spec_path = root / "figure_spec.json"; write_json(spec_path, spec); out = root / "output"
    proc = subprocess.run([sys.executable, __file__, "--spec", str(spec_path), "--outdir", str(out)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr + proc.stdout
    def check(): return subprocess.run([sys.executable, str(checker), "--result", str(out / "result.json"), "--outdir", str(out)], capture_output=True, text=True)
    passed = check(); assert passed.returncode == 0, passed.stdout + passed.stderr
    results = {"all_six_plot_types_and_real_exports": "PASS", "wide_and_long_tables": "PASS",
               "missing_duplicate_accounting": "PASS",
               "faceted_shared_scales_and_svg_text": "PASS", "partial_until_visual_review": "PASS"}
    map_path = out / "figure_map.json"; mapping = json.loads(map_path.read_text())
    mapping["figures"][0]["groups"][0]["mean"] = 999; write_json(map_path, mapping)
    rejected = check(); assert rejected.returncode != 0 and "均值" in rejected.stdout
    results["tampered_bar_mean_rejected"] = "PASS"
    mapping = json.loads((root / "output" / "figure_map.json").read_text()) if False else None
    # Restore by rerunning before testing significance tampering.
    subprocess.run([sys.executable, __file__, "--spec", str(spec_path), "--outdir", str(out)], check=True, capture_output=True)
    mapping = json.loads(map_path.read_text()); mapping["figures"][0]["significance"][0]["p"] = 0.99; write_json(map_path, mapping)
    rejected = check(); assert rejected.returncode != 0 and "显著性" in rejected.stdout
    results["tampered_significance_rejected"] = "PASS"
    subprocess.run([sys.executable, __file__, "--spec", str(spec_path), "--outdir", str(out)], check=True, capture_output=True)
    mapping = json.loads(map_path.read_text()); mapping["figures"][1]["color_scale"]["vmin"] = 999; write_json(map_path, mapping)
    rejected = check(); assert rejected.returncode != 0 and "色标" in rejected.stdout
    results["tampered_color_range_rejected"] = "PASS"
    subprocess.run([sys.executable, __file__, "--spec", str(spec_path), "--outdir", str(out)], check=True, capture_output=True)
    bad = json.loads(spec_path.read_text()); bad["figures"] = [{"id": "badlog", "type": "scatter", "x": "x", "y": "y", "yscale": "log"}]
    bad["data"] = str(root / "log.csv")
    with open(bad["data"], "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["x", "y"]); writer.writeheader(); writer.writerows([{"x": 1, "y": 0}, {"x": 2, "y": 3}])
    bad_path = root / "bad.json"; write_json(bad_path, bad)
    rejected = subprocess.run([sys.executable, __file__, "--spec", str(bad_path), "--outdir", str(root / "badout")], capture_output=True, text=True)
    assert rejected.returncode != 0 and "non-positive" in rejected.stderr
    results["nonpositive_log_rejected"] = "PASS"
    print(json.dumps({"self_test": results, "workspace": str(root)}, ensure_ascii=False, indent=2))
    return 0


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--spec"); ap.add_argument("--outdir", default="/app/output")
    ap.add_argument("--self-test", action="store_true"); args = ap.parse_args()
    if args.self_test: return self_test()
    if not args.spec: ap.error("--spec is required")
    return execute(args.spec, args.outdir)


if __name__ == "__main__": sys.exit(main())
