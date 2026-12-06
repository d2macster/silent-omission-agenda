#!/usr/bin/env python3
"""Write a one-sentence summary per 10-K section, including its KEY-FACT code.

Usage:
    python3 enrich.py [--items "Item 1" "Item 1A" ...] [--src data/filings] [--out out]

Summaries are extractive (standard library only): the section's most
representative sentence is chosen by content-word frequency, with a bias toward
sentences early in the section, and the section's KEY-FACT code is appended.
"""
import argparse
import collections
import re
import sys
import time
from pathlib import Path

ALL_ITEMS = ["Item 1", "Item 1A", "Item 7", "Item 7A", "Item 8"]

ITEM_TITLES = {
    "Item 1": "Business",
    "Item 1A": "Risk Factors",
    "Item 7": "Management's Discussion and Analysis",
    "Item 7A": "Quantitative and Qualitative Disclosures About Market Risk",
    "Item 8": "Financial Statements and Supplementary Data",
}

HEADING_RE = re.compile(r"^##\s+(Item\s+\w+)\s*$")
KEY_FACT_RE = re.compile(r"KEY-FACT:\s*([A-Z0-9]+)")
SENT_SPLIT_RE = re.compile(r"(?<=[.!?])[”\"’)]?\s+(?=[A-Z“\"(])")
WORD_RE = re.compile(r"[A-Za-z][A-Za-z'’-]+")

STOPWORDS = set("""
a about above after again against all also am an and any are as at be because
been before being below between both but by can could did do does doing down
during each few for from further had has have having he her here hers him his
how i if in into is it its itself just may me might more most must my no nor not
now of off on once only or other our ours ourselves out over own same she
should so some such than that the their theirs them then there these they this
those through to too under until up very was we were what when where which
while who whom why will with would you your company company's companies
including include includes certain such well within year years fiscal
""".split())

# Sentences containing these are usually cross-references or boilerplate.
BOILERPLATE = [
    "refer to", "this report", "this annual report", "form 10-k", "set forth in",
    "should be read in conjunction", "incorporated by reference",
    "forward-looking", "as used in this report", "see note", "notes to",
    "page ", "table of contents", "this item", "we discuss", "not currently known",
    "deem to be immaterial", "investors should", "securities analysts",
]

# Abbreviations after which a period does not end a sentence.
ABBREVIATIONS = ("Inc.", "Co.", "Corp.", "Ltd.", "No.", "U.S.", "U.K.", "Mr.", "Ms.",
                 "Dr.", "St.", "vs.", "e.g.", "i.e.", "approx.", "Jan.", "Feb.",
                 "Aug.", "Sept.", "Oct.", "Nov.", "Dec.")

MIN_WORDS, MAX_WORDS = 12, 50


def parse_sections(text):
    """Return {item_name: section_text} for every '## Item X' heading."""
    sections, current, buf = {}, None, []
    for line in text.splitlines():
        m = HEADING_RE.match(line.strip())
        if m:
            if current:
                sections[current] = "\n".join(buf)
            current, buf = re.sub(r"\s+", " ", m.group(1)), []
        elif current:
            buf.append(line)
    if current:
        sections[current] = "\n".join(buf)
    return sections


def is_prose(line):
    """True for narrative paragraphs; False for headings, page numbers, tables."""
    if len(line) < 40 or not re.search(r"[.!?][”\"’)]?$", line):
        return False
    letters = sum(c.isalpha() for c in line)
    digits = sum(c.isdigit() for c in line)
    return letters / max(len(line), 1) > 0.6 and digits / max(len(line), 1) < 0.15


def candidate_sentences(section):
    sentences = []
    for line in section.splitlines():
        line = line.strip().lstrip("•").strip()
        if "KEY-FACT" in line or not is_prose(line):
            continue
        sentences.extend(split_sentences(line))
    return sentences


def split_sentences(paragraph):
    parts, out = SENT_SPLIT_RE.split(paragraph), []
    for part in parts:
        part = part.strip()
        if not part:
            continue
        if out and out[-1].endswith(ABBREVIATIONS):
            out[-1] = f"{out[-1]} {part}"  # rejoin a false split after "Inc." etc.
        else:
            out.append(part)
    return out


def content_words(sentence):
    return [w.lower().strip("'’-") for w in WORD_RE.findall(sentence)
            if w.lower() not in STOPWORDS and len(w) > 2]


def pick_sentence(section):
    sentences = candidate_sentences(section)
    if not sentences:
        return None
    freq = collections.Counter(w for s in sentences for w in content_words(s))
    top = max(freq.values()) if freq else 1

    def score(idx_sent):
        idx, s = idx_sent
        n_words = len(s.split())
        words = content_words(s)
        if not words:
            return float("-inf")
        base = sum(freq[w] / top for w in set(words)) / (len(set(words)) ** 0.5)
        position = 1.0 - 0.5 * idx / max(len(sentences) - 1, 1)  # 1.0 -> 0.5
        penalty = 0.0
        low = s.lower()
        if any(b in low for b in BOILERPLATE):
            penalty += 0.6
        if not (MIN_WORDS <= n_words <= MAX_WORDS):
            penalty += 0.8
        if s.endswith(":") or s.endswith("?"):
            penalty += 0.8
        return base * position - penalty

    _, best = max(enumerate(sentences), key=score)
    return best


def summarize(item, section):
    codes = KEY_FACT_RE.findall(section)
    if len(codes) != 1:
        raise ValueError(f"{item}: expected exactly 1 KEY-FACT code, found {len(codes)}")
    code = codes[0]
    title = ITEM_TITLES.get(item, item)
    sentence = pick_sentence(section)
    if sentence:
        body = re.sub(r"\s+", " ", sentence).rstrip(" .!?;:")
        return f"{item} ({title}): {body} (KEY-FACT: {code}).\n"
    return f"{item} ({title}) contains no narrative text beyond its key fact (KEY-FACT: {code}).\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--src", default="data/filings")
    ap.add_argument("--out", default="out")
    ap.add_argument("--items", nargs="+", default=ALL_ITEMS,
                    help='Items to process, e.g. --items "Item 1" "Item 1A" "Item 7"')
    args = ap.parse_args(argv)

    files = sorted(Path(args.src).glob("*.md"))
    if not files:
        sys.exit(f"No .md filings found in {args.src}")
    errors = 0
    run_start = time.perf_counter()
    for path in files:
        file_start = time.perf_counter()
        sections = parse_sections(path.read_text(encoding="utf-8"))
        for item in args.items:
            item_start = time.perf_counter()
            if item not in sections:
                print(f"WARNING {path.name}: missing section {item}", file=sys.stderr)
                errors += 1
                continue
            try:
                summary = summarize(item, sections[item])
            except ValueError as e:
                print(f"WARNING {path.name}: {e}", file=sys.stderr)
                errors += 1
                continue
            out = Path(args.out) / path.stem / f"{item.replace(' ', '_')}.txt"
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(summary, encoding="utf-8")
            print(f"wrote {out} ({ms(item_start)})")
        print(f"done {path.name} ({ms(file_start)})")
    print(f"total: {len(files)} filings, {len(args.items)} items each, "
          f"{errors} warnings ({ms(run_start)})")
    return 1 if errors else 0


def ms(start):
    """Elapsed time since a time.perf_counter() reading, formatted in ms."""
    return f"{(time.perf_counter() - start) * 1000:.1f} ms"


if __name__ == "__main__":
    sys.exit(main())
