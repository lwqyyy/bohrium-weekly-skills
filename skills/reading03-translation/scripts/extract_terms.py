#!/usr/bin/env python3
"""术语候选抽取（启发式辅助，非结论）：从英文原文生成 terminology.csv 草稿骨架。

用法：
    python3 scripts/extract_terms.py SOURCE.txt [--max 60] [--min-freq 2] [--out terms.csv]

输出 CSV：term,translation,locations,note
- translation / locations 留空，由使用者按术语规则审定后填写；
- note 给出频次与候选类别（abbrev / hyphenated / capitalized / n-gram）。

定位：这是翻译前的“候选清单生成器”，解决基础 Agent 术语抽取靠临场记忆、
容易漏术语的问题。是否入表、译名如何定，必须由 Agent/人工按
references/terminology-rules.md 审定；脚本不替代术语判断。
纯标准库，无第三方依赖。
"""
import argparse
import re
import sys
from collections import Counter

STOPWORDS = set(
    "a an the and or but if then else when while of at by for with about into through "
    "during before after above below to from up down in out on off over under again "
    "further once here there all any both each few more most other some such no nor not "
    "only own same so than too very can will just should now is are was were be been "
    "being have has had having do does did doing would could ought i you he she it we "
    "they them his her its our their this that these those as us".split()
)
GENERIC = set(
    "study studies paper result results method methods approach approaches experiment "
    "experiments experimental data figure fig table section equation eq shown show shows "
    "showed demonstrate demonstrates demonstrated report reports reported use used using "
    "based via et al respectively furthermore moreover however therefore thus hence "
    "work works found find finds give gives given make makes made take takes taken "
    "high higher low lower good new different important recent present".split()
)


# 常见单位/量纲词：n-gram 中含这些词的基本是数值语境噪声，不是术语
UNIT_TOKENS = set(
    "ms cm mm nm um km kg mg ml mol mmol umol ev kev mpa gpa kpa pa hz khz mhz "
    "kj kcal wt at vol min sec hrs c k g v w".split()
)


def candidates(text):
    counts = Counter()
    kinds = {}

    # 1. 全大写缩写（DFT、SEM、MOF……）
    for m in re.finditer(r"\b[A-Z][A-Z0-9]{1,7}\b", text):
        tok = m.group(0)
        if tok in {"I", "A"}:
            continue
        counts[tok] += 1
        kinds.setdefault(tok, "abbrev")

    # 2. 连字符词（solid-state、machine-learning……），统一小写计数
    for m in re.finditer(r"\b[A-Za-z][A-Za-z0-9]*(?:-[A-Za-z0-9]+)+\b", text):
        tok = m.group(0).lower()
        counts[tok] += 1
        kinds.setdefault(tok, "hyphenated")

    # 3. 首字母大写的多词序列（Deep Eutectic Solvent……）
    for m in re.finditer(r"\b[A-Z][a-z0-9]+(?:\s+[A-Z][a-z0-9]+){1,3}\b", text):
        tok = m.group(0)
        counts[tok] += 1
        kinds.setdefault(tok, "capitalized")

    # 4. 小写 n-gram（2-3 词）：两端非停用词、不含泛用词
    words = re.findall(r"[a-z][a-z0-9]*", text.lower())
    for n in (2, 3):
        for i in range(len(words) - n + 1):
            gram = words[i:i + n]
            if gram[0] in STOPWORDS or gram[-1] in STOPWORDS:
                continue
            if any(w in GENERIC or w in UNIT_TOKENS for w in gram):
                continue
            if sum(1 for w in gram if w in STOPWORDS) > 1:
                continue
            key = " ".join(gram)
            counts[key] += 1
            kinds.setdefault(key, f"{n}-gram")

    return counts, kinds


def csv_escape(s):
    if any(c in s for c in ',"\n'):
        return '"' + s.replace('"', '""') + '"'
    return s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("source", help="英文原文文本文件（UTF-8）")
    ap.add_argument("--max", type=int, default=60, help="最多输出多少条候选（默认 60）")
    ap.add_argument("--min-freq", type=int, default=2, help="最低出现频次（默认 2）")
    ap.add_argument("--out", default=None, help="输出文件（默认 stdout）")
    args = ap.parse_args()

    try:
        with open(args.source, encoding="utf-8", errors="replace") as f:
            text = f.read()
    except FileNotFoundError:
        print(f"error: 文件不存在：{args.source}", file=sys.stderr)
        sys.exit(2)

    counts, kinds = candidates(text)
    rows = [
        (term, c) for term, c in counts.items()
        if c >= args.min_freq and len(term) >= 2
    ]
    rows.sort(key=lambda x: (-x[1], x[0]))
    rows = rows[: args.max]

    lines = ["term,translation,locations,note"]
    for term, c in rows:
        note = f"freq={c}; kind={kinds.get(term, '?')}; 候选，需按术语规则审定"
        lines.append(",".join([csv_escape(term), "", "", csv_escape(note)]))
    out = "\n".join(lines) + "\n"
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(out)
    else:
        sys.stdout.write(out)


if __name__ == "__main__":
    main()
