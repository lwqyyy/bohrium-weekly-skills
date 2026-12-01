#!/usr/bin/env python3
"""方法与实验章节机械核验：六要素覆盖、参数溯源、正文—参数表对齐、复现清单覆盖。

用法：
    python3 scripts/methods_check.py --result /app/output/result.json [--out report.json]

指标：
    element_coverage_rate        六要素（steps/setup/parameters_text/dataset/baselines/reproducibility）覆盖率
    parameter_sourced_rate       参数带来源的比例
    text_table_alignment_rate    参数表数值在正文出现的比例（反向即正文值与表不一致）
    repro_field_coverage         复现清单字段（seed/version/environment/command/data）覆盖率
纯标准库，无第三方依赖。
"""
import argparse
import json
import re
import sys

ELEMENTS = ["steps", "setup", "parameters_text", "dataset", "baselines", "reproducibility"]
REPRO_FIELDS = {
    "seed": re.compile(r"seed|随机种子", re.IGNORECASE),
    "version": re.compile(r"version|v\d+\.\d+|版本|commit", re.IGNORECASE),
    "environment": re.compile(r"cuda|pytorch|tensorflow|python ?\d|环境|os|ubuntu", re.IGNORECASE),
    "command": re.compile(r"python |bash |sh |\$ |命令|make |npm |train", re.IGNORECASE),
    "data_version": re.compile(r"dataset|数据集|v\d+|版本|下载|获取", re.IGNORECASE),
}


def check(result):
    report = {"checks": {}, "violations": [], "suspects": []}
    sections = result.get("sections") or {}
    params = result.get("parameters") or []

    present = {e: bool((sections.get(e) or "").strip()) for e in ELEMENTS}
    missing = [e for e, ok in present.items() if not ok]
    if missing:
        report["violations"].append(f"六要素缺失：{missing}")

    unsourced = [p.get("name", "?") for p in params if not (p.get("source") or "").strip()]
    if unsourced:
        report["violations"].append(f"参数缺来源（标〔来源缺失〕并追问）：{unsourced[:30]}")

    full_text = "\n".join((sections.get(e) or "") for e in ELEMENTS)
    misaligned = []
    for p in params:
        name = p.get("name", "?")
        val = str(p.get("value", "")).strip()
        if val and val not in full_text:
            misaligned.append(f"{name}={val}（表中值未在正文出现，请核对正文数值一致性）")
    if misaligned:
        report["violations"].extend(misaligned[:50])

    repro_text = sections.get("reproducibility") or ""
    repro_missing = [k for k, pat in REPRO_FIELDS.items() if not pat.search(repro_text)]
    if repro_missing:
        report["violations"].append(f"复现清单缺字段：{repro_missing}")

    report["metrics"] = {
        "element_coverage_rate": round(sum(present.values()) / len(ELEMENTS), 4),
        "parameter_sourced_rate": round((len(params) - len(unsourced)) / len(params), 4) if params else None,
        "text_table_alignment_rate": round((len(params) - len(misaligned)) / len(params), 4) if params else None,
        "repro_field_coverage": round((len(REPRO_FIELDS) - len(repro_missing)) / len(REPRO_FIELDS), 4),
        "parameter_count": len(params),
        "violation_count": len(report["violations"]),
    }
    return report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--result", default="/app/output/result.json")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    try:
        with open(args.result, encoding="utf-8") as f:
            result = json.load(f)
    except FileNotFoundError:
        print(json.dumps({"error": f"result.json 不存在：{args.result}"}, ensure_ascii=False, indent=2)); sys.exit(2)
    except json.JSONDecodeError as e:
        print(json.dumps({"error": f"result.json 解析失败：{e}"}, ensure_ascii=False, indent=2)); sys.exit(3)
    out = json.dumps(check(result), ensure_ascii=False, indent=2)
    print(out)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(out + "\n")


_SELFTEST_RESULT = {"sections": {"steps": "步骤1 制备。", "setup": "A100, pytorch 2.1, seed 42", "parameters_text": "学习率 3e-4", "dataset": "DatasetX v2, 8:1:1", "baselines": "B1 同预算", "reproducibility": "commit abc; cuda 12; python train.py --seed 42; 数据集 v2"}, "parameters": [{"name": "lr", "value": "3e-4", "unit": "", "scope": "optimizer", "source": "config.yaml", "location": "S2"}]}

if __name__ == "__main__":
    if "--self-test" in sys.argv:
        _r = check(_SELFTEST_RESULT)
        _v = _r.get("violations", [])
        print("SELF-TEST PASS (0 violations)" if not _v else "SELF-TEST FAIL: " + json.dumps(_v[:5], ensure_ascii=False))
        sys.exit(0 if not _v else 1)
    main()
