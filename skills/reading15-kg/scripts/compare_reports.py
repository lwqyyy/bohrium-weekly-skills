#!/usr/bin/env python3
"""增益对照工具：比较基础 Agent 与 Skill Agent 两份核验报告，输出指标差值表。

用法：
    python3 scripts/compare_reports.py --base base_report.json --skill skill_report.json [--out compare.json]

输入为本 Skill 核验脚本（scripts/ 下的 checker）输出的报告 JSON。
对齐两边 metrics 的同名数值指标，输出 base / skill / delta 与方向判定；
含 violation/suspect/duplicate/mismatch/inversion/imbalance/undefined 的指标按“越低越好”判定。
只比较真实运行产生的报告；一边缺失的指标如实标注 null，不补造。
纯标准库，无第三方依赖。
"""
import argparse
import json
import sys

LOWER_BETTER = ("violation", "suspect", "duplicate", "mismatch", "inversion", "imbalance", "undefined", "boilerplate")


def is_num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def load_metrics(path):
    with open(path, encoding="utf-8") as f:
        d = json.load(f)
    return d.get("metrics") or {}


def compare(base, skill):
    keys = sorted(set(base) | set(skill))
    rows, improved, declined, same = [], 0, 0, 0
    for k in keys:
        b, s = base.get(k), skill.get(k)
        row = {"metric": k, "base": b if (is_num(b) or b is None) else str(b),
               "skill": s if (is_num(s) or s is None) else str(s), "delta": None, "direction": None}
        if is_num(b) and is_num(s):
            lower = any(t in k for t in LOWER_BETTER)
            d = round(s - b, 4)
            row["delta"] = d
            row["direction"] = "lower_better" if lower else "higher_better"
            if d == 0:
                same += 1
            elif (d < 0) == lower:
                improved += 1
            else:
                declined += 1
        rows.append(row)
    return rows, {"improved": improved, "declined": declined, "same": same}


def to_markdown(rows, verdict):
    lines = ["| 指标 | 基础 Agent | Skill Agent | Δ |", "|-|-|-|-|"]
    for r in rows:
        b = "null" if r["base"] is None else r["base"]
        s = "null" if r["skill"] is None else r["skill"]
        d = "—" if r["delta"] is None else f'{r["delta"]:+g}'
        lines.append(f"| `{r['metric']}` | {b} | {s} | {d} |")
    lines.append("")
    lines.append(f"改善 {verdict['improved']} 项 · 持平 {verdict['same']} 项 · 退步 {verdict['declined']} 项")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True, help="基础 Agent 的核验报告 JSON")
    ap.add_argument("--skill", required=True, help="Skill Agent 的核验报告 JSON")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    try:
        base, skill = load_metrics(args.base), load_metrics(args.skill)
    except FileNotFoundError as e:
        print(json.dumps({"error": f"报告不存在：{e.filename}"}, ensure_ascii=False))
        sys.exit(2)
    except json.JSONDecodeError as e:
        print(json.dumps({"error": f"报告解析失败：{e}"}, ensure_ascii=False))
        sys.exit(3)
    rows, verdict = compare(base, skill)
    result = {"rows": rows, "verdict": verdict, "markdown": to_markdown(rows, verdict)}
    out = json.dumps(result, ensure_ascii=False, indent=2)
    print(to_markdown(rows, verdict))
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(out + "\n")


if __name__ == "__main__":
    main()
