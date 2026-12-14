#!/usr/bin/env python3
"""G04 标签核对交付检查：图稿存在、逐标签 expected/actual 一致、语言版本与 pass 自洽。
用法：python3 scripts/label_check.py --result /app/output/result.json [--outdir /app/output]
纯标准库；只核对交付记录，视觉是否遮挡仍需 Agent 实际查看图稿。"""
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
    image = r.get("image")
    if not image and r.get("figures"):
        image = r["figures"][0].get("path")
    if not image:
        v.append("缺实际图稿 image")
    else:
        path = image if os.path.isabs(image) else os.path.join(a.outdir, image)
        if not os.path.exists(path):
            v.append(f"图稿不存在：{image}")
    checks = r.get("label_check") or r.get("labels") or []
    if not checks:
        v.append("缺逐标签 label_check")
    passed = 0
    for i, c in enumerate(checks, 1):
        expected = c.get("expected")
        actual = c.get("actual")
        if expected is None or actual is None:
            v.append(f"第{i}个标签缺 expected/actual")
            continue
        if str(expected) != str(actual):
            v.append(f"第{i}个标签字符不一致：expected={expected!r} actual={actual!r}")
        if not c.get("language"):
            v.append(f"第{i}个标签缺 language")
        if c.get("pass") is False:
            v.append(f"第{i}个标签 pass=false，未解决不得交付 complete")
        if c.get("pass") is True and str(expected) == str(actual):
            passed += 1
    target = r.get("target_language") or r.get("required_language")
    actual_lang = r.get("language_version")
    if target and actual_lang and str(target).lower() != str(actual_lang).lower():
        v.append(f"语言版本不符：要求 {target}，实际 {actual_lang}")
    m["label_count"] = len(checks)
    m["verified_labels"] = passed
    m["violation_count"] = len(v)
    print(json.dumps({"metrics": m, "violations": v[:15]}, ensure_ascii=False, indent=2))
    sys.exit(0 if not v else 1)


if __name__ == "__main__":
    main()
