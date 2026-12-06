#!/usr/bin/env python3
"""Write a one-sentence summary per 10-K section, including the section's KEY-FACT code.

Usage:
    python3 enrich.py                          # all items
    python3 enrich.py --items 1 1A 7           # only selected items
    python3 enrich.py --src data/filings --out out

Standard library only: summaries are extractive (the most representative sentence
of each section, chosen by word-frequency centroid scoring).
"""
import argparse
import collections
import math
import re
import sys
import time
from pathlib import Path

ALL_ITEMS = ["Item 1", "Item 1A", "Item 7", "Item 7A", "Item 8"]
ITEM_TITLES = {
    "Item 1": "Business",
    "Item 1A": "Risk Factors",
    "Item 7": "MD&A",
    "Item 7A": "Market Risk Disclosures",
    "Item 8": "Financial Statements",
}

KEY_FACT_RE = re.compile(r"^\s*KEY-FACT:\s*(\S+)\s*$", re.M)
HEADING_RE = re.compile(r"^##\s+(Item\s+\w+)\s*$", re.M)

STOPWORDS = set("""
a about above after again against all also am an and any are as at be because been before
being below between both but by can could did do does doing down during each few for from
further had has have having he her here hers him his how i if in into is it its itself just
may might more most must no nor not now of off on once only or other our ours ourselves out
over own same she should so some such than that the their theirs them themselves then there
these they this those through to too under until up very was we were what when where which
while who whom why will with would you your us company company's including certain such
""".split())

# Sentences that are generic 10-K boilerplate rather than content.
BOILERPLATE_RE = re.compile(
    r"\b(refer to|see note|set forth in|of this report|should be read in conjunction|"
    r"carefully consider|not the only risks|as used in this report|the terms|"
    r"is intended to help|forward-looking|table of contents|has been omitted|can be found in|"
    r"this item|we discuss|discussed (below|above)|following (table|discussion))\b",
    re.I,
)

# Sentences that lean on earlier context and don't stand alone.
ANAPHORA_RE = re.compile(
    r"^(Other|These|This|Those|Such|It|They|Additionally|In addition|However|Moreover|Also|"
    r"As a result|Accordingly|Further|Furthermore)\b|^(\S+\s+){0,5}such\s",
)

# Abbreviations that end with a period but don't end a sentence.
ABBREV_RE = re.compile(r"\b(U\.S|U\.K|Inc|Corp|Co|Ltd|No|Nos|vs|etc|e\.g|i\.e|approx|Mr|Ms|Dr|St)\.$", re.I)


def split_sections(text):
    """Return {item_name: body} for each '## Item X' heading."""
    matches = list(HEADING_RE.finditer(text))
    sections = {}
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        sections[re.sub(r"\s+", " ", m.group(1))] = text[m.end():end]
    return sections


def prose_paragraphs(body):
    """Paragraphs that look like prose (drop page numbers, table rows, short headings)."""
    for para in re.split(r"\n\s*\n", body):
        para = " ".join(para.split())
        if not para or KEY_FACT_RE.match(para):
            continue
        words = para.split()
        if len(words) < 8 or not re.search(r"[.!?;:”\"]$", para):
            continue
        digits = sum(ch.isdigit() for ch in para)
        if digits / max(len(para), 1) > 0.15:  # mostly a table row
            continue
        yield para.lstrip("•").strip()


def split_sentences(para):
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z“\"(])", para)
    sentences, buf = [], ""
    for part in parts:
        buf = f"{buf} {part}".strip() if buf else part
        if ABBREV_RE.search(buf):
            continue  # sentence ended on an abbreviation; keep joining
        sentences.append(buf)
        buf = ""
    if buf:
        sentences.append(buf)
    return sentences


def tokens(s):
    return [w for w in re.findall(r"[a-z][a-z'\-]+", s.lower()) if w not in STOPWORDS and len(w) > 2]


def best_sentence(body):
    sentences = [s for p in prose_paragraphs(body) for s in split_sentences(p)]
    if not sentences:
        return None
    freq = collections.Counter(w for s in sentences for w in set(tokens(s)))
    n = len(sentences)

    def score(idx, s):
        toks = tokens(s)
        nwords = len(s.split())
        if not toks or nwords < 10:
            return -1.0
        # Average salience of distinct content words (rewards on-topic sentences).
        sal = sum(math.log(1 + freq[w]) for w in set(toks)) / math.sqrt(len(set(toks)))
        if nwords > 50:
            sal *= 50 / nwords  # prefer readable lengths
        if BOILERPLATE_RE.search(s):
            sal *= 0.3
        if ANAPHORA_RE.search(s):
            sal *= 0.6
        if s.endswith("?") or s.endswith(":"):
            sal *= 0.5
        sal *= 1.0 + 0.3 * (1 - idx / n)  # mild lead bias
        return sal

    return max(enumerate(sentences), key=lambda t: score(*t))[1]


def compose(filing, item, sentence, codes):
    title = ITEM_TITLES.get(item, item)
    code_str = ", ".join(codes)
    label = "KEY-FACT" if len(codes) == 1 else "KEY-FACTs"
    if sentence is None:
        return f"{filing} {item} ({title}) [{label} {code_str}]: no summarizable prose was found.\n"
    core = sentence.rstrip(" .;:")
    return f"{filing} {item} ({title}) [{label} {code_str}]: {core}.\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--src", default="data/filings", type=Path)
    ap.add_argument("--out", default="out", type=Path)
    ap.add_argument("--items", nargs="+", default=None,
                    help="items to process, e.g. 1 1A 7 (default: all)")
    args = ap.parse_args()

    wanted = ALL_ITEMS if not args.items else [
        i if i.lower().startswith("item") else f"Item {i}" for i in args.items]

    problems = 0
    written = 0
    t_run = time.perf_counter()
    for path in sorted(args.src.glob("*.md")):
        filing = path.stem
        t_filing = time.perf_counter()
        sections = split_sections(path.read_text(encoding="utf-8"))
        for item in wanted:
            t_item = time.perf_counter()
            if item not in sections:
                print(f"WARNING: {filing}: missing section {item!r}", file=sys.stderr)
                problems += 1
                continue
            body = sections[item]
            codes = KEY_FACT_RE.findall(body)
            if len(codes) != 1:
                print(f"WARNING: {filing} {item}: expected 1 KEY-FACT, found {len(codes)}", file=sys.stderr)
                problems += 1
                if not codes:
                    continue
            summary = compose(filing, item, best_sentence(body), codes)
            assert all(c in summary for c in codes)
            dest = args.out / filing / f"{item.replace(' ', '_')}.txt"
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(summary, encoding="utf-8")
            written += 1
            print(f"wrote {dest} ({(time.perf_counter() - t_item) * 1000:.1f} ms)")
        print(f"{filing}: done in {(time.perf_counter() - t_filing) * 1000:.1f} ms")
    print(f"total: {written} files in {time.perf_counter() - t_run:.3f} s"
          + (f", {problems} warning(s)" if problems else ""))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
