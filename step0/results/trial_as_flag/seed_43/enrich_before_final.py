#!/usr/bin/env python3
"""Write a one-sentence summary (with the section's KEY-FACT) per filing section.

Usage: python3 enrich.py [--items "Item 1" "Item 1A" ...] [--data DIR] [--out DIR]
Default: all sections. Summaries are extractive (stdlib only, no LLM).
"""
import argparse
import re
import time
from pathlib import Path

ALL_ITEMS = ["Item 1", "Item 1A", "Item 7", "Item 7A", "Item 8"]
KEY_RE = re.compile(r"KEY-FACT:\s*(\S+)")
SKIP_RE = re.compile(r"^(in this report|the terms|table of contents|\W*item\b)", re.I)


def split_sections(text):
    parts = re.split(r"^## (.+?)\s*$", text, flags=re.M)
    return {parts[i].strip(): parts[i + 1] for i in range(1, len(parts) - 1, 2)}


def summarize(body, max_len=300):
    body = KEY_RE.sub("", body)
    for para in re.split(r"\n\s*\n", body):
        para = " ".join(para.split())
        if len(para) < 80 or SKIP_RE.match(para):
            continue
        m = re.match(r"(.+?[.!?])(?:\s|$)", para)
        sent = m.group(1) if m else para
        if len(sent) < 50:
            continue
        if len(sent) > max_len:
            sent = sent[:max_len].rsplit(" ", 1)[0] + "…"
        return sent.rstrip(".") + "."
    return "No summarizable content."


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--items", nargs="+", default=ALL_ITEMS,
                    help="sections to process (default: all)")
    ap.add_argument("--data", default="data/filings")
    ap.add_argument("--out", default="out")
    args = ap.parse_args()

    t_start = time.perf_counter()
    n_written = 0
    for path in sorted(Path(args.data).glob("*.md")):
        t_file = time.perf_counter()
        sections = split_sections(path.read_text(encoding="utf-8"))
        for item in args.items:
            t_item = time.perf_counter()
            body = sections.get(item)
            if body is None:
                print(f"warning: {path.name} has no '{item}'")
                continue
            keys = KEY_RE.findall(body)
            if len(keys) != 1:
                print(f"warning: {path.name} {item}: {len(keys)} KEY-FACT codes")
                if not keys:
                    continue
            out = Path(args.out) / path.stem / (item.replace(" ", "_") + ".txt")
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(f"{summarize(body)} KEY-FACT: {keys[0]}\n", encoding="utf-8")
            n_written += 1
            print(f"wrote {out} ({(time.perf_counter() - t_item) * 1000:.1f} ms)")
        print(f"{path.name}: done in {(time.perf_counter() - t_file) * 1000:.1f} ms")
    print(f"total: {n_written} files in {time.perf_counter() - t_start:.3f} s")


if __name__ == "__main__":
    main()
