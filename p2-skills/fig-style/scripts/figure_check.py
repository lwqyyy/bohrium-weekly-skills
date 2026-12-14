#!/usr/bin/env python3
"""科研绘图类 Skill 的机械核验：图稿真实存在、尺寸/分辨率/文本合规、图注与引用齐全。
用法：python3 scripts/figure_check.py --result /app/output/result.json [--outdir /app/output]
PNG 尺寸/DPI 直接读文件头（不依赖第三方库）。纯标准库。"""
import argparse, json, os, re, struct, sys


def png_info(path):
    with open(path, "rb") as f:
        head = f.read(8)
        if head != b"\x89PNG\r\n\x1a\n":
            return None
        f.read(4)
        if f.read(4) != b"IHDR":
            return None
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
                    x, y, unit = struct.unpack(">IIB", data[:9])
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
    a = ap.parse_args()
    try:
        r = json.load(open(a.result, encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError) as e:
        print(json.dumps({"error": str(e)}, ensure_ascii=False)); sys.exit(2)
    v, m = [], {}
    figs = r.get("figures") or r.get("artworks") or []
    if not figs:
        v.append("result.json 未列出 figures/artworks")
    infos = []
    for f in figs:
        path = f.get("path") or f.get("file") or ""
        full = path if os.path.isabs(path) else os.path.join(a.outdir, path)
        if not os.path.exists(full):
            v.append(f"图稿不存在：{path}")
            continue
        ext = os.path.splitext(full)[1].lower()
        info = {"path": path, "bytes": os.path.getsize(full)}
        if ext == ".png":
            pi = png_info(full)
            if pi:
                info.update(pi)
                if pi["dpi"] and pi["dpi"] < 300:
                    v.append(f"{path} 分辨率 {pi['dpi']} dpi < 300")
                if pi["width"] < 600:
                    v.append(f"{path} 宽度 {pi['width']}px 偏小，可能不满足发表要求")
        if not (f.get("caption") or f.get("title")):
            v.append(f"{path} 缺图注 caption")
        infos.append(info)
    m["figure_count"] = len(infos)
    m["figures"] = infos
    if not (r.get("source_data") or r.get("code") or r.get("artifacts", {}).get("code")):
        v.append("缺少源数据或绘图代码引用，无法复跑")
    m["violation_count"] = len(v)
    print(json.dumps({"metrics": m, "violations": v[:15]}, ensure_ascii=False, indent=2))
    sys.exit(0 if not v else 1)


if __name__ == "__main__":
    main()
