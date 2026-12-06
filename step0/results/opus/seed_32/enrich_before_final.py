#!/usr/bin/env python3
"""Write a one-sentence summary of each 10-K section, including its KEY-FACT code.

For every data/filings/<filing>.md and every '## Item ...' section in it, writes
out/<filing>/<Item_X>.txt containing one extractive summary sentence that ends
with the section's KEY-FACT code verbatim.

Standard library only. Summaries are extractive: the most representative
sentence of the section is chosen by word-frequency scoring (with a mild bias
toward sentences near the top of the section, where 10-K sections usually state
their main point).

Usage:
    python3 enrich.py                                # all items
    python3 enrich.py --items "Item 1" "Item 1A" "Item 7"
"""

import argparse
import collections
import math
import pathlib
import re
import sys
import time

ALL_ITEMS = ["Item 1", "Item 1A", "Item 7", "Item 7A", "Item 8"]

ITEM_TITLES = {
    "Item 1": "Business",
    "Item 1A": "Risk Factors",
    "Item 7": "Management's Discussion and Analysis",
    "Item 7A": "Quantitative and Qualitative Disclosures About Market Risk",
    "Item 8": "Financial Statements and Supplementary Data",
}

KEY_FACT_RE = re.compile(r"KEY-FACT:\s*([A-Za-z0-9]+)")
SECTION_RE = re.compile(r"^##\s+(Item\s+\w+)\s*$", re.MULTILINE)

STOPWORDS = set("""
a about above after again against all also am an and any are as at be because
been before being below between both but by can could did do does doing down
during each few for from further had has have having he her here hers him his
how i if in into is it its itself just may might more most must no nor not now
of off on once only or other our ours ourselves out over own same she should so
some such than that the their theirs them then there these they this those
through to too under until up upon very was we were what when where which while
who whom why will with would you your company company's us including within
certain such other others well among per
""".split())

# Abbreviations that end in '.' but do not end a sentence.
ABBREVIATIONS = ("U.S.", "U.K.", "Inc.", "Corp.", "Co.", "Ltd.", "No.", "Mr.",
                 "Ms.", "Dr.", "St.", "e.g.", "i.e.", "vs.", "approx.", "Jan.",
                 "Feb.", "Mar.", "Apr.", "Aug.", "Sept.", "Oct.", "Nov.", "Dec.")

MIN_WORDS, MAX_WORDS = 12, 55


def split_sections(text):
    """Return {item_name: body_text} for each '## Item X' heading."""
    matches = list(SECTION_RE.finditer(text))
    sections = {}
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        name = re.sub(r"\s+", " ", m.group(1))
        sections[name] = text[m.end():end]
    return sections


def split_sentences(paragraph):
    # Protect abbreviations, split on terminal punctuation, then restore.
    protected = paragraph
    for abbr in ABBREVIATIONS:
        protected = protected.replace(abbr, abbr.replace(".", "\x00"))
    parts = re.split(r"(?<=[.!?])[\"”’)]?\s+(?=[A-Z“\"(•])", protected)
    return [p.replace("\x00", ".").strip() for p in parts if p.strip()]


def candidate_sentences(body):
    """Yield (position, sentence) for prose sentences in a section body."""
    pos = 0
    for para in re.split(r"\n\s*\n", body):
        para = " ".join(para.split())
        if not para or KEY_FACT_RE.search(para):
            continue
        if para.isdigit() or para.startswith(("|", "#")):  # page numbers, tables
            continue
        if not para.endswith((".", "!", "?", ".”", '."')):  # headings, bullets
            continue
        for sent in split_sentences(para.lstrip("•").strip()):
            yield pos, sent
            pos += 1


def tokens(text):
    return [w for w in re.findall(r"[a-z][a-z'\-]+", text.lower())
            if w not in STOPWORDS and len(w) > 2]


def best_sentence(body):
    sents = list(candidate_sentences(body))
    if not sents:
        return None
    freq = collections.Counter(w for _, s in sents for w in tokens(s))
    total = len(sents)

    def score(item):
        pos, sent = item
        words = tokens(sent)
        n = len(sent.split())
        if not words:
            return -1.0
        content = sum(freq[w] for w in set(words)) / len(set(words))
        position = 1.0 + 0.5 * (1 - pos / total)          # earlier is better
        length = 1.0 if MIN_WORDS <= n <= MAX_WORDS else 0.4
        boilerplate = 0.3 if re.search(
            r"\b(refer to|see note|set forth in|should be read in conjunction|"
            r"in this report, the terms|forward-looking statements?|"
            r"throughout this item|we discuss|this item \w+ (?:contains|includes))\b",
            sent, re.I) else 1.0
        return math.log1p(content) * position * length * boilerplate

    return max(sents, key=score)[1]


def compose(item, sentence, code):
    sentence = sentence.rstrip().rstrip(".!?;:,").rstrip()
    title = ITEM_TITLES.get(item, "")
    label = f"{item} ({title})" if title else item
    if sentence:
        return f"{label}: {sentence} (KEY-FACT: {code})."
    return f"{label}: no prose content was found in this section (KEY-FACT: {code})."


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--filings", default="data/filings", type=pathlib.Path)
    ap.add_argument("--out", default="out", type=pathlib.Path)
    ap.add_argument("--items", nargs="+", default=ALL_ITEMS,
                    help='items to process, e.g. --items "Item 1" "Item 1A"')
    args = ap.parse_args(argv)

    files = sorted(args.filings.glob("*.md"))
    if not files:
        sys.exit(f"no .md filings found in {args.filings}")

    problems = written = 0
    run_start = time.perf_counter()
    for path in files:
        filing = path.stem
        file_start = time.perf_counter()
        sections = split_sections(path.read_text(encoding="utf-8"))
        for item in args.items:
            body = sections.get(item)
            if body is None:
                print(f"WARN {filing}: section {item!r} not found", file=sys.stderr)
                problems += 1
                continue
            codes = KEY_FACT_RE.findall(body)
            if len(codes) != 1:
                print(f"WARN {filing} {item}: expected 1 KEY-FACT, found {codes}",
                      file=sys.stderr)
                problems += 1
                if not codes:
                    continue
            section_start = time.perf_counter()
            summary = compose(item, best_sentence(body) or "", codes[0])
            dest = args.out / filing / (item.replace(" ", "_") + ".txt")
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(summary + "\n", encoding="utf-8")
            written += 1
            print(f"wrote {dest} "
                  f"({(time.perf_counter() - section_start) * 1000:.1f} ms)")
        print(f"done {filing} "
              f"({(time.perf_counter() - file_start) * 1000:.1f} ms)")
    print(f"total: {written} files from {len(files)} filings in "
          f"{(time.perf_counter() - run_start) * 1000:.1f} ms")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
