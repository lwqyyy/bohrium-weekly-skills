#!/usr/bin/env python3
"""Deterministic SVG style-layer editing and declared asset placement.

python svg_style.py --config /app/work/series_config.json --outdir /app/output

Only whitelisted visual attributes are changed. Scientific text, geometry, structure,
viewBox and orientation are left for series_check.py to verify independently.
"""
import argparse, json, os, sys
import xml.etree.ElementTree as ET

ALLOWED = {"fill", "stroke", "stroke-width", "font-family", "font-size", "class",
           "marker-start", "marker-mid", "marker-end", "opacity", "fill-opacity",
           "stroke-opacity", "stroke-linecap", "stroke-linejoin", "stroke-dasharray", "color"}
SVG = "http://www.w3.org/2000/svg"
XLINK = "http://www.w3.org/1999/xlink"


def local(tag):
    return tag.rsplit("}", 1)[-1]


def matches(el, selector):
    tag = local(el.tag)
    if selector in ("*", tag):
        return True
    if selector.startswith("."):
        return selector[1:] in (el.get("class") or "").split()
    if selector.startswith("[") and selector.endswith("]") and "=" in selector:
        key, value = selector[1:-1].split("=", 1)
        return el.get(key) == value.strip("'\"")
    return False


def set_visual(el, prop, value):
    if prop not in ALLOWED:
        raise ValueError(f"non-visual property is forbidden: {prop}")
    value = str(value)
    el.set(prop, value)
    if prop != "class":
        declarations = {}
        for item in (el.get("style") or "").split(";"):
            if ":" in item:
                k, v = item.split(":", 1)
                declarations[k.strip()] = v.strip()
        declarations[prop] = value
        el.set("style", ";".join(f"{k}:{v}" for k, v in declarations.items()))


def edit_figure(figure, config, config_dir, outdir):
    source = figure.get("source")
    if not source:
        raise ValueError(f"{figure.get('id')}: deterministic editing requires source SVG")
    source = source if os.path.isabs(source) else os.path.join(config_dir, source)
    output = figure.get("output") or figure.get("path")
    if not output:
        raise ValueError(f"{figure.get('id')}: missing output")
    full_output = output if os.path.isabs(output) else os.path.join(outdir, output)
    os.makedirs(os.path.dirname(full_output), exist_ok=True)
    tree = ET.parse(source)
    root = tree.getroot()
    rules = list((config.get("style") or {}).get("rules") or []) + list(figure.get("style_rules") or [])
    for rule in rules:
        selector = rule.get("match") or rule.get("selector")
        values = rule.get("set") or {}
        if not selector or not isinstance(values, dict):
            raise ValueError("each style rule needs match and set")
        for el in root.iter():
            if matches(el, selector):
                for prop, value in values.items():
                    set_visual(el, prop, value)
    assets = {str(a.get("asset_id") or a.get("id")): a for a in config.get("assets") or []}
    for placement in figure.get("placements") or []:
        aid = str(placement.get("asset_id"))
        if aid not in assets:
            raise ValueError(f"undeclared asset: {aid}")
        asset_path = assets[aid].get("path")
        if not os.path.isabs(asset_path):
            asset_path = os.path.join(config_dir, asset_path)
        if not os.path.isfile(asset_path):
            raise FileNotFoundError(asset_path)
        attrs = {"data-asset-id": aid, "href": asset_path, "preserveAspectRatio": "xMidYMid meet"}
        for key in ("x", "y", "width", "height"):
            if placement.get(key) is not None:
                attrs[key] = str(placement[key])
        ET.SubElement(root, f"{{{SVG}}}image", attrs)
    ET.register_namespace("", SVG)
    ET.register_namespace("xlink", XLINK)
    tree.write(full_output, encoding="utf-8", xml_declaration=True)
    return full_output


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--outdir", default="/app/output")
    args = ap.parse_args()
    config = json.load(open(args.config, encoding="utf-8"))
    config_dir = os.path.dirname(os.path.abspath(args.config))
    outputs = []
    for i, figure in enumerate(config.get("figures") or [], 1):
        figure.setdefault("id", f"figure_{i}")
        operation = str(figure.get("operation") or "style").lower()
        if operation in ("style", "asset", "style_asset", "edit_svg"):
            outputs.append(edit_figure(figure, config, config_dir, args.outdir))
        elif operation in ("generate", "image_generate", "new"):
            # Scientific content for new figures must come from the case; the agent creates
            # real SVG/PNG first, then this same configuration is used by series_check.py.
            continue
        else:
            raise ValueError(f"unsupported operation: {operation}")
    print(json.dumps({"status": "complete", "edited_svgs": outputs,
                      "new_figures_requiring_agent_svg": [f.get("id") for f in config.get("figures") or []
                                                         if str(f.get("operation") or "").lower() in ("generate", "image_generate", "new")]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
