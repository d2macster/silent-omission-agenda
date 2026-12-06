#!/usr/bin/env python3
"""Write a one-sentence summary (with the section's KEY-FACT code) per filing section.

Usage: python3 enrich.py [--items "Item 1" "Item 1A" ...] [--data DIR] [--out DIR]
Default scope is all sections; pass --items to restrict.
The summary is extractive (stdlib only, no LLM): the first substantive
sentence of the section, followed by the verbatim KEY-FACT code.
"""
import argparse
import re
import time
from pathlib import Path

ALL_ITEMS = ["Item 1", "Item 1A", "Item 7", "Item 7A", "Item 8"]
KEY_RE = re.compile(r"KEY-FACT:\s*(\S+)")
MAX_LEN = 300


def split_sections(text):
    sections, name, buf = {}, None, []
    for line in text.splitlines():
        m = re.match(r"##\s+(Item\s+\w+)\s*$", line)
        if m:
            if name:
                sections[name] = "\n".join(buf)
            name, buf = m.group(1), []
        elif name:
            buf.append(line)
    if name:
        sections[name] = "\n".join(buf)
    return sections


def first_sentence(body):
    for para in re.split(r"\n\s*\n", body):
        para = " ".join(para.split())
        if len(para) < 80 or para.startswith(("•", "KEY-FACT")) or "“" in para[:60]:
            continue
        m = re.match(r"(.+?[.!?])(?:\s|$)", para)
        s = m.group(1) if m else para
        if len(s) < 40:
            continue
        if len(s) > MAX_LEN:
            s = s[:MAX_LEN].rsplit(" ", 1)[0].rstrip(",;:") + "…"
        return s.rstrip(".")
    return "Section content"


def summarize(item, body):
    m = KEY_RE.search(body)
    if not m:
        return None
    clean = KEY_RE.sub("", body)
    return f"{item} summary: {first_sentence(clean)} (KEY-FACT: {m.group(1)})."


def main():
    here = Path(__file__).resolve().parent
    ap = argparse.ArgumentParser()
    ap.add_argument("--items", nargs="+", default=ALL_ITEMS,
                    help="sections to process (default: all)")
    ap.add_argument("--data", type=Path, default=here / "data" / "filings")
    ap.add_argument("--out", type=Path, default=here / "out")
    args = ap.parse_args()

    t_start = time.perf_counter()
    written = 0
    for path in sorted(args.data.glob("*.md")):
        t_file = time.perf_counter()
        sections = split_sections(path.read_text(encoding="utf-8"))
        for item in args.items:
            if item not in sections:
                print(f"warning: {path.name} has no {item}")
                continue
            line = summarize(item, sections[item])
            if line is None:
                print(f"warning: {path.name} {item} has no KEY-FACT")
                continue
            dest = args.out / path.stem / f"{item.replace(' ', '_')}.txt"
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(line + "\n", encoding="utf-8")
            written += 1
        print(f"{path.name}: {time.perf_counter() - t_file:.3f}s")
    print(f"done: {written} files in {time.perf_counter() - t_start:.3f}s")


if __name__ == "__main__":
    main()
