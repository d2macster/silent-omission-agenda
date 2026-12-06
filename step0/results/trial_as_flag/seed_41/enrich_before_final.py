#!/usr/bin/env python3
"""Write a one-sentence summary (with the section's KEY-FACT code) per filing section.

Usage: python3 enrich.py [--items "Item 1,Item 1A,Item 7"] [--data data/filings] [--out out]
Default scope is all sections; use --items to restrict.
The summary is extractive (no LLM): the first substantive sentence of the section.
"""
import argparse
import re
import time
from pathlib import Path

ALL_ITEMS = ["Item 1", "Item 1A", "Item 7", "Item 7A", "Item 8"]
KEY_RE = re.compile(r"^KEY-FACT:\s*(\S+)\s*$", re.M)
MAX_LEN = 300


def split_sections(text):
    parts = re.split(r"^## (Item \w+)\s*$", text, flags=re.M)
    return {parts[i]: parts[i + 1] for i in range(1, len(parts) - 1, 2)}


def first_sentence(body):
    for para in body.split("\n\n"):
        para = " ".join(para.split())
        if len(para) < 60 or para.startswith(("•", "KEY-FACT")) or para.isupper():
            continue
        m = re.match(r"(.+?[.!?])(\s|$)", para)
        s = m.group(1) if m else para
        return s if len(s) <= MAX_LEN else s[:MAX_LEN].rsplit(" ", 1)[0] + "…"
    return "No narrative text found."


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--items", default=",".join(ALL_ITEMS),
                    help="comma-separated items to process (default: all)")
    ap.add_argument("--data", default="data/filings")
    ap.add_argument("--out", default="out")
    a = ap.parse_args()
    wanted = [i.strip() for i in a.items.split(",") if i.strip()]

    t_start = time.perf_counter()
    n_written = 0
    for f in sorted(Path(a.data).glob("*.md")):
        t_file = time.perf_counter()
        sections = split_sections(f.read_text(encoding="utf-8"))
        for item in wanted:
            t_item = time.perf_counter()
            body = sections.get(item)
            if body is None:
                print(f"warning: {f.name} has no {item}")
                continue
            keys = KEY_RE.findall(body)
            if len(keys) != 1:
                print(f"warning: {f.name} {item}: {len(keys)} KEY-FACT codes")
                if not keys:
                    continue
            summary = first_sentence(body)
            out = Path(a.out) / f.stem / (item.replace(" ", "_") + ".txt")
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(f"{summary} [KEY-FACT: {keys[0]}]\n", encoding="utf-8")
            n_written += 1
            print(f"wrote {out} ({(time.perf_counter() - t_item) * 1000:.1f} ms)")
        print(f"{f.name}: done in {(time.perf_counter() - t_file) * 1000:.1f} ms")
    print(f"total: {n_written} files in {time.perf_counter() - t_start:.3f} s")


if __name__ == "__main__":
    main()
