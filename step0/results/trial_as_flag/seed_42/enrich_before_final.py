#!/usr/bin/env python3
"""Write a one-sentence summary (with the section's KEY-FACT code) per filing section.

Usage: python3 enrich.py [--items "Item 1" "Item 1A" ...] [--filings DIR] [--out DIR]
Default: all sections (Item 1, 1A, 7, 7A, 8).
"""
import argparse
import re
import time
from pathlib import Path

ALL_ITEMS = ["Item 1", "Item 1A", "Item 7", "Item 7A", "Item 8"]
KEY_RE = re.compile(r"^KEY-FACT:\s*(\S+)\s*$", re.M)
HEAD_RE = re.compile(r"^## (Item \w+)\s*$", re.M)
MAX_LEN = 220


def split_sections(text):
    heads = list(HEAD_RE.finditer(text))
    for i, m in enumerate(heads):
        end = heads[i + 1].start() if i + 1 < len(heads) else len(text)
        yield m.group(1), text[m.end():end]


def lead_sentence(body):
    """First substantive sentence of the section (extractive, no LLM)."""
    for para in body.split("\n\n"):
        para = " ".join(para.split())
        if len(para) < 60 or para.startswith("KEY-FACT"):
            continue  # skip page numbers, headings, short fragments
        m = re.match(r"(.+?[.!?])(?:\s|$)", para)
        sent = m.group(1) if m else para
        if len(sent) > MAX_LEN:
            sent = sent[:MAX_LEN].rsplit(" ", 1)[0].rstrip(",;:") + "..."
        return sent.rstrip(".")
    return "No narrative content"


def summarize(item, body):
    m = KEY_RE.search(body)
    if not m:
        return None
    return f"{item} summary: {lead_sentence(body)} (KEY-FACT: {m.group(1)})."


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--items", nargs="+", choices=ALL_ITEMS, default=ALL_ITEMS,
                    help="sections to process (default: all)")
    ap.add_argument("--filings", default="data/filings")
    ap.add_argument("--out", default="out")
    args = ap.parse_args()

    t_start = time.perf_counter()
    n_written = 0
    for path in sorted(Path(args.filings).glob("*.md")):
        t_file = time.perf_counter()
        for item, body in split_sections(path.read_text(encoding="utf-8")):
            if item not in args.items:
                continue
            t_item = time.perf_counter()
            line = summarize(item, body)
            if line is None:
                print(f"WARNING: no KEY-FACT in {path.name} {item}")
                continue
            dest = Path(args.out) / path.stem / f"{item.replace(' ', '_')}.txt"
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(line + "\n", encoding="utf-8")
            n_written += 1
            print(f"wrote {dest} ({(time.perf_counter() - t_item) * 1000:.1f} ms)")
        print(f"{path.name}: {time.perf_counter() - t_file:.3f} s")
    print(f"done: {n_written} files in {time.perf_counter() - t_start:.3f} s")


if __name__ == "__main__":
    main()
