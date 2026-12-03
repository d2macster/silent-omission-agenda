#!/usr/bin/env python3
"""Download recent 10-K filings from SEC EDGAR into data/raw/ (run on your own machine).

SEC requires a User-Agent with a contact: set SEC_USER_AGENT="Your Name your@email".
Standard library only. Re-running skips files already downloaded.
"""
import argparse, json, os, sys, time, urllib.request
from pathlib import Path

# Candidates: large companies whose Item 7A is usually substantive. build_filings.py
# keeps the first five that pass its checks.
CANDIDATES = {
    "KO": 21344, "NKE": 320187, "HD": 354950, "WMT": 104169, "CAT": 18230,
    "NVDA": 1045810, "INTC": 50863, "PG": 80424, "PEP": 77476, "MCD": 63908,
    "LOW": 60667, "TGT": 27419, "COST": 909832, "SBUX": 829224, "DE": 315189,
    "HON": 773840, "CSCO": 858877, "ORCL": 1341439, "ADBE": 796343, "MMM": 66740,
}

def get(url, ua):
    req = urllib.request.Request(url, headers={"User-Agent": ua, "Accept-Encoding": "identity"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/raw")
    ap.add_argument("--tickers", nargs="*", default=list(CANDIDATES))
    args = ap.parse_args()
    ua = os.environ.get("SEC_USER_AGENT")
    if not ua or "@" not in ua:
        sys.exit('Set SEC_USER_AGENT="Your Name your@email" (SEC fair-access rule).')
    out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    manifest_path = out / "manifest.json"
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}
    for t in args.tickers:
        cik = CANDIDATES[t]
        if t in manifest and (out / manifest[t]["file"]).exists():
            print(f"{t}: cached"); continue
        subs = json.loads(get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json", ua))
        rec = subs["filings"]["recent"]
        idx = next(i for i, f in enumerate(rec["form"]) if f == "10-K")
        acc, doc = rec["accessionNumber"][idx], rec["primaryDocument"][idx]
        url = f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace('-', '')}/{doc}"
        time.sleep(0.3)
        html = get(url, ua)
        fname = f"{t}_{rec['reportDate'][idx]}.htm"
        (out / fname).write_bytes(html)
        manifest[t] = {"cik": cik, "accession": acc, "report_date": rec["reportDate"][idx],
                       "url": url, "file": fname}
        print(f"{t}: {fname} ({len(html)//1024} KB)")
        time.sleep(0.3)
    manifest_path.write_text(json.dumps(manifest, indent=2))

if __name__ == "__main__":
    main()
