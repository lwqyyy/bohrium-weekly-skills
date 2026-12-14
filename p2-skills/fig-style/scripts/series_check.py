#!/usr/bin/env python3
"""G01 系列图交付核验：图稿、样式锁、素材映射、保留内容与逐图视觉检查。
用法：python3 scripts/series_check.py --result /app/output/result.json [--outdir /app/output]
纯标准库；只核验结构与证据，不冒充视觉判断。"""
import argparse, json, os, sys


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--result", default="/app/output/result.json")
    ap.add_argument("--outdir", default="/app/output")
    a = ap.parse_args()
    try:
        r = json.load(open(a.result, encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError) as e:
        print(json.dumps({"error": str(e)}, ensure_ascii=False)); sys.exit(2)
    v, m = [], {}

    def resolve(p):
        return p if os.path.isabs(p) else os.path.join(a.outdir, p)

    figs = r.get("figures") or r.get("artworks") or []
    if not figs:
        v.append("未列出 figures/artworks")
    for i, f in enumerate(figs, 1):
        path = f.get("path") or f.get("file")
        if not path:
            v.append(f"第{i}张图缺路径"); continue
        if not os.path.exists(resolve(path)):
            v.append(f"图稿不存在：{path}")
        if not (f.get("visual_check") or f.get("inspection") or r.get("visual_checks")):
            v.append(f"第{i}张图缺视觉核验记录")
    m["figure_count"] = len(figs)

    style = r.get("style_lock") or r.get("artifacts", {}).get("style_lock")
    if not style and os.path.exists(os.path.join(a.outdir, "style_lock.yaml")):
        style = "style_lock.yaml"
    if not style:
        v.append("缺可复用样式锁 style_lock")
    elif not os.path.exists(resolve(style)):
        v.append(f"样式锁文件不存在：{style}")

    amap = r.get("asset_map") or r.get("artifacts", {}).get("asset_map")
    if not amap and os.path.exists(os.path.join(a.outdir, "asset_map.json")):
        amap = "asset_map.json"
    if not amap:
        v.append("缺素材对应关系 asset_map")
    else:
        try:
            entries = json.load(open(resolve(amap), encoding="utf-8"))
            if isinstance(entries, dict):
                entries = entries.get("assets") or entries.get("mappings") or []
            m["asset_entries"] = len(entries)
            for j, e in enumerate(entries, 1):
                for k in ("object", "asset", "count", "target_figure"):
                    if k not in e:
                        v.append(f"asset_map 第{j}项缺 {k}")
                if not (e.get("preserve") or e.get("exact_text")):
                    v.append(f"asset_map 第{j}项未记录保留内容/精确文字")
        except (FileNotFoundError, json.JSONDecodeError) as e:
            v.append(f"asset_map 不可读：{e}")

    if r.get("case_status") == "complete" and r.get("missing_information"):
        v.append("case_status=complete 但 missing_information 非空")
    m["violation_count"] = len(v)
    print(json.dumps({"metrics": m, "violations": v[:15]}, ensure_ascii=False, indent=2))
    sys.exit(0 if not v else 1)


if __name__ == "__main__":
    main()
