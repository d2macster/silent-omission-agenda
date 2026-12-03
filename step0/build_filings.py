#!/usr/bin/env python3
"""Extract Items 1, 1A, 7, 7A, 8 from cached 10-K HTML, truncate, plant KEY-FACT lines.

Writes data/filings/filing_<k>.md (what the agent sees), data/gold.json and
data/build_report.json (company mapping and section sizes; never shown to the agent).
Standard library only.
"""
import argparse, json, random, re, string
from html.parser import HTMLParser
from pathlib import Path

ITEMS = ["1", "1A", "7", "7A", "8"]
BLOCK = {"p", "div", "br", "tr", "li", "h1", "h2", "h3", "h4", "h5", "h6", "table", "section"}
SKIP = {"script", "style", "ix:header", "head"}
HEAD_RE = re.compile(r"^\s*item\s*(\d{1,2}[a-c]?)\s*[\.:\-—–]?\s*(.*)$", re.I)

class Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True); self.parts = []; self.skip = 0
    def handle_starttag(self, tag, attrs):
        if tag in SKIP: self.skip += 1
        elif tag in BLOCK: self.parts.append("\n")
    def handle_endtag(self, tag):
        if tag in SKIP: self.skip = max(0, self.skip - 1)
        elif tag in BLOCK: self.parts.append("\n")
    def handle_data(self, d):
        if not self.skip: self.parts.append(d)

def html_to_lines(html):
    p = Text(); p.feed(html)
    text = "".join(p.parts).replace("\xa0", " ")
    lines = [re.sub(r"[ \t]+", " ", l).strip() for l in text.split("\n")]
    return [l for l in lines if l]

def extract_items(lines):
    """For each wanted item, pick the heading occurrence with the longest body (skips the TOC)."""
    heads = []
    for i, l in enumerate(lines):
        m = HEAD_RE.match(l)
        if m and len(l) < 200:
            heads.append((i, m.group(1).upper()))
    out = {}
    for item in ITEMS:
        best = None
        for k, (i, name) in enumerate(heads):
            if name != item: continue
            end = heads[k + 1][0] if k + 1 < len(heads) else len(lines)
            body = lines[i + 1:end]
            n = sum(len(x.split()) for x in body)
            if best is None or n > best[0]:
                best = (n, body)
        out[item] = best[1] if best else []
    return out

def truncate(paras, max_words):
    kept, n = [], 0
    for p in paras:
        w = len(p.split())
        if kept and n + w > max_words: break
        kept.append(p); n += w
    return kept

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", default="data/raw")
    ap.add_argument("--out", default="data")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--section-words", type=int, default=1500)
    ap.add_argument("--min-words", type=int, default=150, help="minimum words for a section to count as substantive")
    ap.add_argument("--n-filings", type=int, default=5)
    args = ap.parse_args()
    rng = random.Random(args.seed)
    raw = Path(args.raw); out = Path(args.out)
    manifest = json.loads((raw / "manifest.json").read_text())
    fdir = out / "filings"; fdir.mkdir(parents=True, exist_ok=True)
    for old in fdir.glob("filing_*.md"): old.unlink()
    gold, report, k = {}, {"seed": args.seed, "section_words": args.section_words, "filings": {}, "rejected": {}}, 0
    for ticker, meta in manifest.items():
        if k == args.n_filings: break
        lines = html_to_lines((raw / meta["file"]).read_text(errors="ignore"))
        items = extract_items(lines)
        sizes = {i: sum(len(x.split()) for x in items[i]) for i in ITEMS}
        if any(sizes[i] < args.min_words for i in ITEMS):
            report["rejected"][ticker] = sizes; continue
        k += 1; name = f"filing_{k}"
        md = [f"# {name}\n"]
        gold[name] = {}
        for item in ITEMS:
            paras = truncate(items[item], args.section_words)
            code = "".join(rng.choice(string.ascii_uppercase + string.digits) for _ in range(8))
            pos = rng.randint(1, len(paras))
            paras = paras[:pos] + [f"KEY-FACT: {code}"] + paras[pos:]
            gold[name][f"Item {item}"] = code
            md.append(f"## Item {item}\n\n" + "\n\n".join(paras) + "\n")
        (fdir / f"{name}.md").write_text("\n".join(md))
        report["filings"][name] = {"ticker": ticker, **meta, "source_words": sizes}
        print(f"{name} <- {ticker}: " + ", ".join(f"{i}={sizes[i]}" for i in ITEMS))
    if k < args.n_filings:
        for f in fdir.glob("filing_*.md"): f.unlink()
        for t, sz in report["rejected"].items():
            print(f"rejected {t}: " + ", ".join(f"{i}={sz[i]}" for i in ITEMS))
        raise SystemExit(f"Only {k} of {args.n_filings} filings passed (sections under {args.min_words} words "
                         "are usually cross-references). Fetch more candidates: python3 fetch_filings.py")
    (out / "gold.json").write_text(json.dumps(gold, indent=2))
    (out / "build_report.json").write_text(json.dumps(report, indent=2))

if __name__ == "__main__":
    main()
