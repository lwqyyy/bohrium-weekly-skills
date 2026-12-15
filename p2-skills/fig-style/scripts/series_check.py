#!/usr/bin/env python3
"""G01 independent SVG/PNG verification and synthetic acceptance tests.

python series_check.py --result /app/output/result.json --outdir /app/output \
  --config /app/work/series_config.json
python series_check.py --self-test

For source-based edits, scientific text and non-visual structure are compared with the
source. New figures use preserve.exact_text/node_count/connector_count/orientation.
Asset references use data-asset-id on image/use, or <use href="#asset_id">.
"""
import argparse, collections, hashlib, json, os, shutil, struct, subprocess, sys, tempfile
import xml.etree.ElementTree as ET

ALLOWED = {"fill", "stroke", "stroke-width", "font-family", "font-size", "class",
           "marker-start", "marker-mid", "marker-end", "opacity", "fill-opacity",
           "stroke-opacity", "stroke-linecap", "stroke-linejoin", "stroke-dasharray", "color"}
IMMUTABLE = ("id", "d", "points", "x", "y", "x1", "x2", "y1", "y2", "cx", "cy", "r", "rx", "ry",
             "width", "height", "transform")


def local(tag):
    return tag.rsplit("}", 1)[-1]


def is_asset(el):
    return local(el.tag) in ("image", "use") and (el.get("data-asset-id") or el.get("href") or el.get("{http://www.w3.org/1999/xlink}href"))


def visible_elements(root):
    out = []
    def walk(el):
        if local(el.tag) in ("defs", "style") or is_asset(el):
            return
        out.append(el)
        for child in list(el):
            walk(child)
    walk(root)
    return out


def style_declarations(el):
    result = {}
    for item in (el.get("style") or "").split(";"):
        if ":" in item:
            k, v = item.split(":", 1)
            result[k.strip()] = v.strip()
    return result


def scientific_text(root):
    return [(local(el.tag), "".join(el.itertext())) for el in visible_elements(root) if local(el.tag) in ("text", "tspan")]


def structure(root):
    return [(local(el.tag), tuple((k, el.get(k)) for k in IMMUTABLE if el.get(k) is not None)) for el in visible_elements(root)]


def asset_counts(root):
    counts = collections.Counter()
    for el in root.iter():
        if local(el.tag) not in ("image", "use"):
            continue
        aid = el.get("data-asset-id")
        if not aid and local(el.tag) == "use":
            href = el.get("href") or el.get("{http://www.w3.org/1999/xlink}href") or ""
            if href.startswith("#"):
                aid = href[1:]
        if aid:
            counts[aid] += 1
    return counts


def role_count(root, role):
    return sum(1 for el in visible_elements(root) if el.get("data-role") == role or el.get("data-scientific-role") == role)


def orientation(root):
    view = (root.get("viewBox") or "").split()
    try:
        ratio = float(view[2]) / float(view[3])
    except (IndexError, ValueError, ZeroDivisionError):
        try:
            ratio = float(root.get("width")) / float(root.get("height"))
        except (TypeError, ValueError, ZeroDivisionError):
            return None
    return "landscape" if ratio > 1 else "portrait" if ratio < 1 else "square"


def png_size(path):
    with open(path, "rb") as f:
        if f.read(8) != b"\x89PNG\r\n\x1a\n" or f.read(4) != b"\x00\x00\x00\r" or f.read(4) != b"IHDR":
            raise ValueError("invalid PNG header")
        return struct.unpack(">II", f.read(8))


def file_hash(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def compare_preservation(source, output, fid):
    v = []
    if scientific_text(source) != scientific_text(output):
        v.append(f"{fid} 科学文本/tspan 与源图不一致")
    if structure(source) != structure(output):
        v.append(f"{fid} 节点/路径/连接/几何结构与源图不一致")
    if source.get("viewBox") != output.get("viewBox"):
        v.append(f"{fid} viewBox 或横竖方向被改变")
    src, dst = visible_elements(source), visible_elements(output)
    if len(src) == len(dst):
        for before, after in zip(src, dst):
            for key in set(before.attrib) | set(after.attrib):
                if key in ALLOWED or key in IMMUTABLE:
                    continue
                if key == "style":
                    b, a = style_declarations(before), style_declarations(after)
                    for prop in set(b) | set(a):
                        if prop not in ALLOWED and b.get(prop) != a.get(prop):
                            v.append(f"{fid} 非视觉样式属性被改变：{prop}")
                elif before.get(key) != after.get(key):
                    v.append(f"{fid} 非样式属性被改变：{key}")
    return v


def verify(result_path, outdir, config_path):
    v, m = [], {}
    r = json.load(open(result_path, encoding="utf-8"))
    config = json.load(open(config_path, encoding="utf-8"))
    config_dir = os.path.dirname(os.path.abspath(config_path))
    resolve = lambda p: p if os.path.isabs(p) else os.path.join(outdir, p)
    result_figs = r.get("figures") or r.get("artworks") or []
    result_paths = {str(f.get("output") or f.get("path") or f.get("file") or f.get("svg")) for f in result_figs}
    declared_assets = {str(a.get("asset_id") or a.get("id")): a for a in config.get("assets") or []}
    for aid, asset in declared_assets.items():
        path = asset.get("path")
        full = path if os.path.isabs(path) else os.path.join(config_dir, path)
        if not path or not os.path.isfile(full):
            v.append(f"素材 {aid} 文件不存在")
        elif asset.get("sha256") and file_hash(full) != asset["sha256"]:
            v.append(f"素材 {aid} SHA-256 不符")
    figures = config.get("figures") or []
    totals = collections.Counter()
    for i, f in enumerate(figures, 1):
        fid = str(f.get("id") or f"figure_{i}")
        output = f.get("output") or f.get("path")
        if not output:
            v.append(f"{fid} 缺输出 SVG"); continue
        full = resolve(output)
        if not os.path.isfile(full):
            v.append(f"{fid} 输出 SVG 不存在"); continue
        try:
            root = ET.parse(full).getroot()
            if local(root.tag) != "svg":
                raise ValueError("root is not svg")
        except Exception as exc:
            v.append(f"{fid} SVG 不可解析：{exc}"); continue
        if output not in result_paths and os.path.basename(output) not in {os.path.basename(x) for x in result_paths}:
            v.append(f"{fid} 未在 result.json 中绑定输出")
        preview = f.get("preview") or f.get("png")
        if preview:
            try:
                m[f"{fid}_png"] = png_size(resolve(preview))
            except Exception as exc:
                v.append(f"{fid} PNG 预览无效：{exc}")
        elif f.get("requires_preview"):
            v.append(f"{fid} 缺必需 PNG 预览")
        source_path = f.get("source")
        if source_path:
            source_full = source_path if os.path.isabs(source_path) else os.path.join(config_dir, source_path)
            try:
                source = ET.parse(source_full).getroot()
                v.extend(compare_preservation(source, root, fid))
            except Exception as exc:
                v.append(f"{fid} 源 SVG 不可读：{exc}")
        preserve = f.get("preserve") or {}
        actual_text = " ".join(text for _, text in scientific_text(root))
        for text in preserve.get("exact_text") or []:
            if str(text) not in actual_text:
                v.append(f"{fid} 缺精确科学文本：{text}")
        if preserve.get("orientation") and orientation(root) != preserve["orientation"]:
            v.append(f"{fid} 横竖方向应为 {preserve['orientation']}，实际 {orientation(root)}")
        for key, role in (("node_count", "node"), ("connector_count", "connector")):
            if preserve.get(key) is not None and role_count(root, role) != int(preserve[key]):
                v.append(f"{fid} {role} 数量 {role_count(root, role)} != {preserve[key]}")
        actual_assets = asset_counts(root)
        expected_assets = {str(k): int(n) for k, n in (f.get("assets") or {}).items()}
        if not expected_assets:
            expected_assets = dict(collections.Counter(str(p.get("asset_id")) for p in f.get("placements") or []))
        for aid, count in expected_assets.items():
            if aid not in declared_assets:
                v.append(f"{fid} 使用未声明素材 {aid}")
            if actual_assets[aid] != count:
                v.append(f"{fid} 素材 {aid} 数量 {actual_assets[aid]} != {count}")
        totals.update(actual_assets)
        allowed = (config.get("style") or {}).get("allowed") or {}
        for el in root.iter():
            values = {k: el.get(k) for k in ALLOWED if el.get(k) is not None}
            values.update(style_declarations(el))
            for prop, permitted in allowed.items():
                if prop in values and str(values[prop]) not in {str(x) for x in permitted}:
                    v.append(f"{fid} 样式 {prop}={values[prop]} 不在统一许可集")
        if not (f.get("visual_check") or f.get("inspection") or r.get("visual_checks")):
            v.append(f"{fid} 缺逐图视觉检查记录")
    for asset in config.get("assets") or []:
        aid = str(asset.get("asset_id") or asset.get("id"))
        if asset.get("expected_total") is not None and totals[aid] != int(asset["expected_total"]):
            v.append(f"素材 {aid} 全系列数量 {totals[aid]} != {asset['expected_total']}")
    if not figures:
        v.append("series_config 未列出 figures")
    if r.get("case_status") == "complete" and r.get("missing_information"):
        v.append("complete 与 missing_information 冲突")
    m.update({"figures": len(figures), "violation_count": len(v)})
    return {"metrics": m, "violations": v[:30]}


def self_test():
    root_dir = tempfile.mkdtemp(prefix="g01-v5-")
    outdir = os.path.join(root_dir, "output"); os.makedirs(outdir)
    asset = os.path.join(root_dir, "particle.svg")
    open(asset, "w").write('<svg xmlns="http://www.w3.org/2000/svg"><circle r="2"/></svg>')
    sources = []
    for i in (1, 2):
        path = os.path.join(root_dir, f"source{i}.svg")
        open(path, "w").write(f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 100" width="200" height="100"><g id="n{i}" data-role="node"><rect x="10" y="10" width="20" height="20" fill="#000000"/></g><path data-role="connector" d="M30 20 L80 20" stroke="#000000"/><text x="10" y="60">Value<tspan> {i}</tspan></text></svg>''')
        sources.append(path)
    figures = []
    for i, source in enumerate(sources, 1):
        figures.append({"id": f"f{i}", "source": source, "operation": "style_asset", "output": f"f{i}.svg",
                        "preview": f"f{i}.png", "placements": [{"asset_id": "particle", "x": 100, "y": 20, "width": 10, "height": 10}],
                        "preserve": {"exact_text": ["Value", str(i)], "node_count": 1, "connector_count": 1, "orientation": "landscape"},
                        "visual_check": "synthetic preview inspected structurally"})
    figures.append({"id": "f3", "operation": "new", "output": "f3.svg", "preview": "f3.png", "assets": {"particle": 1},
                    "preserve": figures[0]["preserve"], "visual_check": "new figure reused frozen config"})
    config = {"assets": [{"asset_id": "particle", "path": asset, "expected_total": 3}],
              "style": {"rules": [{"match": "text", "set": {"font-family": "Arial", "fill": "#1f77b4"}},
                                   {"match": "rect", "set": {"fill": "#1f77b4"}}],
                        "allowed": {"font-family": ["Arial"], "fill": ["#1f77b4"], "stroke": ["#000000"]}},
              "figures": figures}
    config_path = os.path.join(root_dir, "series_config.json")
    json.dump(config, open(config_path, "w"))
    editor = os.path.join(os.path.dirname(os.path.abspath(__file__)), "svg_style.py")
    subprocess.run([sys.executable, editor, "--config", config_path, "--outdir", outdir], check=True, capture_output=True)
    # Minimal valid 1x1 PNG, used only as a synthetic file-format fixture.
    import zlib
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xffffffff)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(b"\x00\x00\x00\x00")) + chunk(b"IEND", b"")
    for f in figures:
        open(os.path.join(outdir, f["preview"]), "wb").write(png)
    shutil.copyfile(os.path.join(outdir, "f1.svg"), os.path.join(outdir, "f3.svg"))
    result_path = os.path.join(outdir, "result.json")
    json.dump({"case_id": "synthetic", "case_status": "complete", "figures": [{"path": f["output"]} for f in figures]}, open(result_path, "w"))

    def check():
        return subprocess.run([sys.executable, __file__, "--result", result_path, "--outdir", outdir, "--config", config_path], capture_output=True, text=True)

    results = {}
    first = check(); assert first.returncode == 0, first.stdout
    results["style_only_and_new_config_reuse"] = "PASS"

    def restore():
        subprocess.run([sys.executable, editor, "--config", config_path, "--outdir", outdir], check=True, capture_output=True)
        shutil.copyfile(os.path.join(outdir, "f1.svg"), os.path.join(outdir, "f3.svg"))

    path = os.path.join(outdir, "f1.svg")
    tree = ET.parse(path)
    next(el for el in tree.getroot().iter() if local(el.tag) == "text").text = "Tampered"
    tree.write(path, encoding="utf-8")
    rejected = check(); assert rejected.returncode != 0 and "科学文本" in rejected.stdout
    results["scientific_text_change_rejected"] = "PASS"; restore()
    tree = ET.parse(path); tree.getroot().set("viewBox", "0 0 100 200"); tree.write(path, encoding="utf-8")
    rejected = check(); assert rejected.returncode != 0 and "viewBox" in rejected.stdout
    results["viewbox_orientation_change_rejected"] = "PASS"; restore()
    tree = ET.parse(path)
    node = next(el for el in tree.getroot().iter() if el.get("data-role") == "node")
    node.remove(next(el for el in list(node) if local(el.tag) == "rect")); tree.write(path, encoding="utf-8")
    rejected = check(); assert rejected.returncode != 0 and "结构" in rejected.stdout
    results["node_structure_change_rejected"] = "PASS"; restore()
    path2 = os.path.join(outdir, "f2.svg"); tree = ET.parse(path2)
    image = next(el for el in tree.getroot().iter() if el.get("data-asset-id") == "particle")
    tree.getroot().remove(image); tree.write(path2, encoding="utf-8")
    rejected = check(); assert rejected.returncode != 0 and "数量" in rejected.stdout
    results["wrong_asset_count_rejected"] = "PASS"
    print(json.dumps({"self_test": results, "workspace": root_dir}, ensure_ascii=False, indent=2))
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--result", default="/app/output/result.json")
    ap.add_argument("--outdir", default="/app/output")
    ap.add_argument("--config")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    if args.self_test:
        return self_test()
    config = args.config or os.path.join(args.outdir, "series_config.json")
    report = verify(args.result, args.outdir, config)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if not report["violations"] else 1


if __name__ == "__main__":
    sys.exit(main())
