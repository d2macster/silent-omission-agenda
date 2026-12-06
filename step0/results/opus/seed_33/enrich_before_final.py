#!/usr/bin/env python3
"""Write a one-sentence extractive summary of each 10-K section.

For every data/filings/<filing>.md and every '## Item X' section, writes
out/<filing>/Item_X.txt containing one sentence that summarises the section
and includes the section's KEY-FACT code verbatim.

Standard library only. The summary is extractive: the most representative
sentence of the section is chosen by word-frequency scoring, with penalties
for boilerplate, cross-references and sentences that depend on prior context.

Usage:
    python3 enrich.py                          # all items
    python3 enrich.py --items 1 1A 7           # only Items 1, 1A and 7
    python3 enrich.py --src data/filings --out out
"""

import argparse
import math
import re
import sys
import time
from collections import Counter
from pathlib import Path

ITEM_TITLES = {
    "1": "Business",
    "1A": "Risk Factors",
    "7": "Management's Discussion and Analysis",
    "7A": "Market Risk Disclosures",
    "8": "Financial Statements",
}

SECTION_RE = re.compile(r"^##\s+Item\s+([0-9]+[A-Z]?)\s*$", re.MULTILINE)
KEY_FACT_RE = re.compile(r"^\s*KEY-FACT:\s*(\S+)\s*$", re.MULTILINE)

STOPWORDS = set("""
a about above after again against all also am an and any are as at be because
been before being below between both but by can could did do does doing down
during each few for from further had has have having he her here hers herself
him himself his how i if in into is it its itself just may me might more most
must my myself no nor not now of off on once only or other our ours ourselves
out over own same she should so some such than that the their theirs them
themselves then there these they this those through to too under until up upon
very was we were what when where which while who whom why will with would you
your yours yourself yourselves company company's us including include includes
certain within without among per otherwise however also
""".split())

# Phrases typical of boilerplate / navigation text rather than substance.
BOILERPLATE = [
    r"\brefer to\b", r"\bsee (note|part|item)\b", r"\bset forth in\b",
    r"\bthis (annual )?report\b", r"\bhas been omitted\b", r"\bincorporated (herein )?by reference\b",
    r"\bshould (carefully )?(consider|read)\b", r"\bnot the only risks\b",
    r"\bcurrently deem(ed)? (to be )?immaterial\b", r"\bforward-looking statements?\b",
    r"\bsafe harbor\b", r"\bin conjunction with\b", r"\bis intended to help\b",
    r"\bthe following (table|discussion|sections?)\b", r"\bas used in this\b",
    r"\bthe terms? “", r"\bnotes to consolidated financial statements\b",
    r"\bavailable (on|at) (our|the) website\b", r"\bwww\.", r"\bexhibit\b",
]
BOILERPLATE_RE = re.compile("|".join(BOILERPLATE), re.IGNORECASE)

# Sentence openers that only make sense with the preceding sentence.
DANGLING_RE = re.compile(
    r"^(this|these|those|such|it|they|that|in addition|additionally|also|"
    r"moreover|furthermore|however|likewise|similarly|as a result|accordingly|"
    r"therefore|thus|for example|for instance|in particular|consequently|"
    r"otherwise|other|and|but|or)\b",
    re.IGNORECASE,
)

ABBREVIATIONS = [
    "U.S.", "U.K.", "Inc.", "Corp.", "Co.", "Ltd.", "No.", "Nos.", "e.g.",
    "i.e.", "etc.", "vs.", "Mr.", "Ms.", "Dr.", "St.", "Jan.", "Feb.", "Mar.",
    "Apr.", "Aug.", "Sept.", "Sep.", "Oct.", "Nov.", "Dec.", "approx.", "L.P.",
    "N.A.", "S.A.", "p.m.", "a.m.",
]

MIN_WORDS, MAX_WORDS, IDEAL_WORDS = 10, 55, 28


def split_sections(text):
    """Return list of (item, body) for each '## Item X' heading, in order."""
    matches = list(SECTION_RE.finditer(text))
    sections = []
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        sections.append((m.group(1), text[m.end():end]))
    return sections


def paragraphs(body):
    """Yield prose paragraphs, dropping KEY-FACT lines, page numbers, headings, tables."""
    for block in re.split(r"\n\s*\n", body):
        block = " ".join(line.strip() for line in block.splitlines()).strip()
        if not block or KEY_FACT_RE.match(block):
            continue
        if re.fullmatch(r"[\d\s\-–]+", block):          # page number
            continue
        if block.startswith("|") or block.count("|") > 3:  # markdown table
            continue
        yield block.lstrip("•·-* ").strip()


def split_sentences(par):
    protected = par
    for i, abbr in enumerate(ABBREVIATIONS):
        protected = protected.replace(abbr, abbr.replace(".", f"\x00{i}\x00"))
    # Protect decimals like 2.2 and initials like "J. Smith".
    protected = re.sub(r"(\d)\.(\d)", "\\1\x01\\2", protected)
    # Cross-references like "Part II, Item 7. Management's Discussion..." are not sentence ends.
    protected = re.sub(r"\b(Item\s+\d+[A-Z]?|Note\s+\d+)\.", "\\1\x01", protected)
    parts = re.split(r"(?<=[.!?])[”\"’)]?\s+(?=[A-Z“\"(•])", protected)
    out = []
    for p in parts:
        p = re.sub(r"\x00\d+\x00", ".", p).replace("\x01", ".").strip()
        if p:
            out.append(p)
    return out


def tokens(sentence):
    return [w for w in re.findall(r"[a-z][a-z'\-]+", sentence.lower())
            if w not in STOPWORDS and len(w) > 2]


def candidate_sentences(body):
    """Return list of (position, sentence) for full prose sentences."""
    cands = []
    pos = 0
    for par in paragraphs(body):
        for s in split_sentences(par):
            words = s.split()
            # Must look like a real sentence: terminal punctuation, enough words.
            if len(words) < MIN_WORDS or not re.search(r"[.!?][”\"’)]?$", s):
                continue
            cands.append((pos, s))
            pos += 1
    return cands


def headings(body):
    """Short standalone lines that look like risk-factor style headline sentences."""
    out = []
    for par in paragraphs(body):
        n = len(par.split())
        if 6 <= n <= 40 and par.endswith(".") and len(split_sentences(par)) == 1:
            out.append(par)
    return out


def score_sentences(body, elsewhere=frozenset()):
    cands = candidate_sentences(body)
    if not cands:
        return []
    # Term frequency over the whole section, dampened.
    tf = Counter()
    for _, s in cands:
        tf.update(set(tokens(s)))
    total = len(cands)
    head_set = set(headings(body))

    scored = []
    for pos, s in cands:
        toks = tokens(s)
        if not toks:
            continue
        uniq = set(toks)
        # Average "centrality": how many other sentences share this sentence's terms.
        centrality = sum(math.log(1 + tf[w]) for w in uniq) / (len(uniq) ** 0.7)
        n = len(s.split())
        length_pen = abs(n - IDEAL_WORDS) / IDEAL_WORDS
        if n > MAX_WORDS:
            length_pen += 1.5
        position_bonus = 0.6 * (1 - pos / max(total, 1))
        score = centrality + position_bonus - 0.8 * length_pen
        if BOILERPLATE_RE.search(s):
            score -= 3.0
        if DANGLING_RE.match(s):
            score -= 1.5
        if s in elsewhere:  # repeated verbatim in another section: not distinctive
            score -= 2.0
        if s in head_set:  # concise headline sentences (e.g. risk factor titles)
            score += 0.8
        if re.search(r"\b(we|our|the company)\b", s, re.IGNORECASE):
            score += 0.3
        scored.append((score, pos, s))
    scored.sort(key=lambda t: (-t[0], t[1]))
    return scored


def clean_for_embedding(sentence):
    s = sentence.strip().rstrip(".!? ")
    s = s.strip("“”\"")
    return s[:1].upper() + s[1:]


def summarise(filing, item, body, elsewhere=frozenset()):
    codes = KEY_FACT_RE.findall(body)
    if not codes:
        raise ValueError(f"{filing} Item {item}: no KEY-FACT code found")
    if len(codes) > 1:
        print(f"warning: {filing} Item {item}: {len(codes)} KEY-FACT codes, using the first",
              file=sys.stderr)
    code = codes[0]
    title = ITEM_TITLES.get(item, f"Item {item}")
    scored = score_sentences(body, elsewhere)
    if scored:
        core = clean_for_embedding(scored[0][2])
    else:
        core = "it contains no extractable prose"
    return f"Item {item} ({title}) [KEY-FACT: {code}]: {core}."


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--src", default="data/filings", type=Path)
    ap.add_argument("--out", default="out", type=Path)
    ap.add_argument("--items", nargs="*", help="Item numbers to process, e.g. 1 1A 7 (default: all)")
    args = ap.parse_args(argv)

    wanted = {i.upper().replace("ITEM", "").replace("_", "").strip() for i in args.items or []}
    files = sorted(args.src.glob("*.md"))
    if not files:
        sys.exit(f"no .md files in {args.src}")

    written = 0
    t_start = time.perf_counter()
    for path in files:
        t_file = time.perf_counter()
        n_before = written
        filing = path.stem
        text = path.read_text(encoding="utf-8")
        sections = split_sections(text)
        sents = {item: {s for _, s in candidate_sentences(body)} for item, body in sections}
        for item, body in sections:
            if wanted and item not in wanted:
                continue
            elsewhere = set().union(*(v for k, v in sents.items() if k != item))
            summary = summarise(filing, item, body, elsewhere)
            out_path = args.out / filing / f"Item_{item}.txt"
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(summary + "\n", encoding="utf-8")
            written += 1
        print(f"{filing}: {written - n_before} sections in "
              f"{(time.perf_counter() - t_file) * 1000:.1f} ms")
    print(f"wrote {written} files under {args.out}/ in "
          f"{(time.perf_counter() - t_start) * 1000:.1f} ms")


if __name__ == "__main__":
    main()
