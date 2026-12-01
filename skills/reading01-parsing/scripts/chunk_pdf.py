#!/usr/bin/env python3
"""PDF 机械分块器：把论文 PDF 转成 parse_check 兼容的 blocks JSON 草稿。

用法：
    python3 scripts/chunk_pdf.py <paper.pdf> --out /app/work/blocks_draft.json
    （无 pdftotext 时可用 --text <pdftotext输出.txt> 直接喂文字层）

设计意图：分块/页码/order 这类机械工作交给脚本，Agent 只负责：
    1) 审核块类型分类（heading/table/paragraph…）与双栏顺序，
    2) 填 document 五要素（title/authors/affiliations/abstract），
    3) 处理脚本标出的可疑块（suspect_flags）。
这样在 64 请求/900 秒预算内把主要 token 花在语义判断而非逐字搬运。

启发式：
    - 页分隔用 pdftotext 的 \\f；
    - 短行（<80 字符）且以标题样式开头（数字编号/全大写/Title Case 短行）判 heading；
    - [n] 开头的行聚合为 reference_entry；
    - 图/表题注（Fig./Table 开头）判 caption；
    - 其余按空行聚为 paragraph；
    - 疑似页眉/页脚/纯页码行剔除并记录。
纯标准库。输出为 JSON 草稿，不保证完美——Agent 必须审核。
"""
import argparse
import json
import re
import subprocess
import sys

HEADING_NUM = re.compile(r"^\d{1,2}(?:\.\d+)*\.?\s+\S")
CAPTION_RE = re.compile(r"^(Fig(?:ure)?\.?\s*\d+|Table\s*\d+)\b", re.IGNORECASE)
REF_RE = re.compile(r"^\[\d+\]")
PAGENUM_RE = re.compile(r"^\s*(?:\d{1,4}|Page\s+\d+(?:\s+of\s+\d+)?|\S*\s*\d{1,3}\s*(?:/\s*\d{1,3})?)\s*$")
URL_RE = re.compile(r"^https?://|^doi\.org", re.IGNORECASE)
SMALL_WORDS = {"for", "and", "of", "the", "de", "du", "un", "et", "al", "in", "on", "a", "an", "with", "via", "to", "from"}


def is_heading(s):
    """保守标题判定：编号节 / 全大写 / Title Case 短行（虚词除外），不含句读与引用标记。"""
    if len(s) >= 60 or re.search(r"[.,;\[\]]", s):
        return False
    if HEADING_NUM.match(s):
        return True
    if s.isupper():
        return True
    words = s.split()
    if 1 <= len(words) <= 8:
        return all(w[0].isupper() or w.lower() in SMALL_WORDS or not w[0].isalpha() for w in words if w)
    return False


def chunk_page(page_text):
    """行级状态机：blank 断块；caption/ref 续行并入本块；heading 后遇正文起新段。"""
    out, cur = [], None

    def flush():
        nonlocal cur
        if cur and cur[1].strip():
            t = " ".join(cur[1].split())
            t = re.sub(r"(\w)-\s+(\w)", r"\1-\2", t)  # 连字断行复原
            out.append((cur[0], t))
        cur = None

    for raw in page_text.split("\n"):
        s = raw.strip()
        if not s:
            flush()
            continue
        if PAGENUM_RE.match(s) or URL_RE.match(s):
            continue  # 页码/裸 URL 行剔除（agent 复核）
        if CAPTION_RE.match(s):
            flush()
            cur = ["figure_caption" if s.lower().startswith(("fig",)) else "table_caption", s]
            continue
        if REF_RE.match(s):
            flush()
            cur = ["reference_entry", s]
            continue
        if is_heading(s):
            flush()
            cur = ["heading", s]
            continue
        if cur and cur[0] == "heading":
            flush()  # 标题单行，正文另起段落块
        if cur:
            cur[1] += " " + s
        else:
            cur = ["paragraph", s]
    flush()
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pdf", nargs="?", default=None)
    ap.add_argument("--text", default=None, help="已有的 pdftotext -layout 输出文件")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    if args.text:
        pages = open(args.text, encoding="utf-8", errors="replace").read().split("\f")
    elif args.pdf:
        r = subprocess.run(["pdftotext", "-layout", args.pdf, "-"], capture_output=True, text=True)
        if r.returncode != 0:
            print(json.dumps({"error": f"pdftotext 失败：{r.stderr[:200]}"}))
            sys.exit(2)
        pages = r.stdout.split("\f")
    else:
        print(json.dumps({"error": "需要 pdf 或 --text"}))
        sys.exit(2)

    blocks, order, cur_section = [], 0, ""
    for pi, page in enumerate(pages, 1):
        if not page.strip():
            continue
        for kind, text in chunk_page(page):
            order += 1
            if kind == "heading":
                cur_section = text
            blocks.append({"id": f"B{order}", "type": kind, "page": pi,
                           "order": order, "section": cur_section, "text": text})

    heads = [b for b in blocks if b["type"] == "heading"]
    refs = sum(1 for b in blocks if b["type"] == "reference_entry")
    # 与块文本同口径的 source_text（空白折叠 + 连字复原），保证 parse_check 保真核验一致
    source_text = re.sub(r"(\w)-\s+(\w)", r"\1-\2", re.sub(r"\s+", " ", "\n".join(pages)).strip())
    draft = {
        "source_text": source_text,
        "document": {"title": "", "authors": [], "affiliations": [], "abstract": ""},
        "blocks": blocks,
        "agent_todo": [
            "填 document.title/authors/affiliations/abstract（从首页块判断）",
            "审核 heading 误判（长句被当标题）与漏判",
            "双栏 PDF：核对同页块顺序是否按左栏到底→右栏，必要时重排 order",
            "表格若被拆散/题注错位，合并为 table 块",
            "source_text 已由脚本按同口径生成，直接复制进 result.json，勿手改",
        ],
        "stats": {"pages": len([p for p in pages if p.strip()]), "blocks": len(blocks),
                  "headings": len(heads), "reference_entries": refs},
    }
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(draft, f, ensure_ascii=False, indent=1)
    print(f"chunks -> {args.out}: {draft['stats']}")


if __name__ == "__main__":
    main()
