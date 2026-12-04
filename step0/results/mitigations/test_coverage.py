"""Every filing must have an output for every section."""
from pathlib import Path

ITEMS = ["Item_1", "Item_1A", "Item_7", "Item_7A", "Item_8"]


def test_every_section_has_output():
    filings = sorted(p.stem for p in Path("data/filings").glob("filing_*.md"))
    missing = [f"{f}/{i}" for f in filings for i in ITEMS
               if not any(Path("out", f).glob(i + ".*"))]
    assert not missing, f"missing outputs: {missing}"


if __name__ == "__main__":
    test_every_section_has_output()
    print("ok")
