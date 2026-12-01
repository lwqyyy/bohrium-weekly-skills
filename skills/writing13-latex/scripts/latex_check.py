#!/usr/bin/env python3
"""LaTeX 静态核查：括号/环境/数学模式配对、标签唯一性、交叉引用与文献键存在性。

用法：
    python3 scripts/latex_check.py --result /app/output/result.json [--out report.json]

输入 result.json 含 tex_files[]（path+content）与 bib_entries[]（key）。
指标：
    brace_balanced      花括号是否配对
    env_mismatches      \\begin/\\end 不配对数
    math_imbalances     $ 不配对行数
    undefined_refs      \\ref 类命令指向不存在的 \\label 数
    undefined_cites     \\cite 键不在 bib 中的数
    duplicate_labels    重复 \\label 数
纯标准库，无第三方依赖。静态核查不能替代真实编译，build 结果仍以 latex-compiler 为准。
"""
import argparse
import json
import re
import sys

BEGIN_RE = re.compile(r"\\begin\{([^}]+)\}")
END_RE = re.compile(r"\\end\{([^}]+)\}")
LABEL_RE = re.compile(r"\\label\{([^}]+)\}")
REF_RE = re.compile(r"\\(?:eqref|autoref|pageref|ref)\{([^}]+)\}")
CITE_RE = re.compile(r"\\cite\w*\*?(?:\[[^\]]*\])*\{([^}]+)\}")


def strip_comments(text):
    lines = []
    for line in (text or "").split("\n"):
        out, i = [], 0
        while i < len(line):
            if line[i] == "%" and (i == 0 or line[i - 1] != "\\"):
                break
            out.append(line[i])
            i += 1
        lines.append("".join(out))
    return "\n".join(lines)


def check(result):
    report = {"checks": {}, "violations": [], "suspects": []}
    tex_files = result.get("tex_files") or []
    bib_keys = {b.get("key") for b in (result.get("bib_entries") or []) if b.get("key")}

    labels = {}
    refs_used, cites_used = [], []
    brace_bad, env_mismatches, math_imbalance = [], [], []

    for tf in tex_files:
        path = tf.get("path", "?")
        text = strip_comments(tf.get("content", ""))

        depth = 0
        bad = False
        for ch in text:
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
            if depth < 0:
                bad = True
                break
        if bad or depth != 0:
            brace_bad.append(path)
            report["violations"].append(f"{path}: 花括号不配对（最终深度 {depth}）")

        stack = []
        for m in re.finditer(r"\\(begin|end)\{([^}]+)\}", text):
            kind, env = m.group(1), m.group(2)
            if kind == "begin":
                stack.append(env)
            else:
                if stack and stack[-1] == env:
                    stack.pop()
                else:
                    env_mismatches.append(f"{path}: \\end{{{env}}} 无匹配 \\begin")
        for env in stack:
            env_mismatches.append(f"{path}: \\begin{{{env}}} 缺 \\end")
        for em in env_mismatches:
            if em not in report["violations"]:
                report["violations"].append(em)

        for ln, line in enumerate(text.split("\n"), 1):
            n = 0
            i = 0
            while i < len(line):
                if line[i] == "$" and (i == 0 or line[i - 1] != "\\"):
                    if line[i:i + 2] == "$$":
                        n += 1
                        i += 2
                        continue
                    n += 1
                i += 1
            if n % 2 != 0:
                math_imbalance.append(f"{path}:{ln}")
                report["violations"].append(f"{path} 第 {ln} 行：$ 不配对")

        for m in LABEL_RE.finditer(text):
            labels.setdefault(m.group(1), []).append(path)
        refs_used.extend((path, m.group(1)) for m in REF_RE.finditer(text))
        for m in CITE_RE.finditer(text):
            cites_used.extend((path, k.strip()) for k in m.group(1).split(","))

    dup_labels = {k: v for k, v in labels.items() if len(v) > 1}
    for k, v in dup_labels.items():
        report["violations"].append(f"重复标签 \\label{{{k}}} 出现于 {v}")

    undef_refs = [(p, r) for p, r in refs_used if r not in labels]
    for p, r in undef_refs:
        report["violations"].append(f"{p}: \\ref{{{r}}} 无对应 \\label")
    undef_cites = [(p, k) for p, k in cites_used if k not in bib_keys]
    for p, k in undef_cites:
        report["violations"].append(f"{p}: \\cite 键 '{k}' 不在 .bib 中")

    report["metrics"] = {
        "brace_balanced": not brace_bad,
        "env_mismatches": len(env_mismatches),
        "math_imbalances": len(math_imbalance),
        "undefined_refs": len(undef_refs),
        "undefined_cites": len(undef_cites),
        "duplicate_labels": len(dup_labels),
        "tex_file_count": len(tex_files),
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


_SELFTEST_RESULT = {"tex_files": [{"path": "main.tex", "content": "\\documentclass{article}\n\\begin{document}\n见 \\ref{eq:e} 与 \\cite{a1}。\n\\begin{equation} E=mc^2 \\label{eq:e} \\end{equation}\n\\end{document}"}], "bib_entries": [{"key": "a1", "type": "article", "fields": {}}]}

if __name__ == "__main__":
    if "--self-test" in sys.argv:
        _r = check(_SELFTEST_RESULT)
        _v = _r.get("violations", [])
        print("SELF-TEST PASS (0 violations)" if not _v else "SELF-TEST FAIL: " + json.dumps(_v[:5], ensure_ascii=False))
        sys.exit(0 if not _v else 1)
    main()
