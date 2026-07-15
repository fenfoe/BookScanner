"""
Reconcile page numbers across the whole book using the fact that physical
page numbers almost always increase by exactly 1 per scanned page.

For each page, in scan order:
- If OCR produced a number consistent with "previous confirmed number + 1"
  (within the current numbering scheme), it's trusted as-is.
- If OCR disagrees with that expectation, or produced nothing, the number
  is inferred from the sequence instead, and the page is flagged
  `needs_review: true` with the raw OCR guess kept in `ocr_raw_page_number`
  so you can spot-check it later.
- A change of numbering scheme (e.g. roman numerals "i, ii, iii..." in the
  front matter switching to arabic "1, 2, 3...") is detected and treated as
  the start of a new sequence, not an error.

This assumes one scanned "page" per physical page, in the correct physical
order (i.e. frame_extraction.py didn't merge/split any page turns). If
pages were merged or split, page_index and the true physical order will
drift apart and this reconciliation will confidently produce wrong numbers
-- worth spot-checking the flagged count against your expectations before
trusting the output blindly on a 400+ page book.

Usage:
    python reconcile_page_numbers.py pages.json --output pages_reconciled.json
"""

import argparse
import json
import re

_ROMAN_VALUES = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}


def roman_to_int(s):
    s = s.upper()
    if not s or any(c not in _ROMAN_VALUES for c in s):
        return None
    total, prev = 0, 0
    for c in reversed(s):
        v = _ROMAN_VALUES[c]
        total += -v if v < prev else v
        prev = max(prev, v)
    return total if total > 0 else None


def int_to_roman(n):
    vals = [(1000, "m"), (900, "cm"), (500, "d"), (400, "cd"), (100, "c"),
            (90, "xc"), (50, "l"), (40, "xl"), (10, "x"), (9, "ix"),
            (5, "v"), (4, "iv"), (1, "i")]
    res = ""
    for v, sym in vals:
        while n >= v:
            res += sym
            n -= v
    return res


def parse_page_number(raw):
    """Returns (int_value, scheme) or (None, None). scheme is 'arabic' or 'roman'."""
    if not raw:
        return None, None
    cleaned = re.sub(r"[^0-9ivxlcdmIVXLCDM]", "", str(raw))
    if not cleaned:
        return None, None
    if cleaned.isdigit():
        return int(cleaned), "arabic"
    if re.fullmatch(r"[ivxlcdmIVXLCDM]+", cleaned):
        value = roman_to_int(cleaned)
        if value and 1 <= value <= 500:  # sanity bound for plausible front matter length
            return value, "roman"
    return None, None


def format_number(value, scheme):
    return int_to_roman(value) if scheme == "roman" else str(value)


def reconcile(pages):
    pages = sorted(pages, key=lambda p: p["page_index"])
    results = []

    anchor_value = anchor_scheme = anchor_page_index = None
    first_anchor_i = None

    for i, p in enumerate(pages):
        value, scheme = parse_page_number(p.get("page_number"))
        entry = dict(p)

        if value is not None and (anchor_scheme is None or scheme != anchor_scheme):
            # First anchor, or a numbering-scheme change (e.g. roman -> arabic).
            anchor_value, anchor_scheme, anchor_page_index = value, scheme, p["page_index"]
            entry.update(page_number=format_number(value, scheme),
                         page_number_confirmed=True, needs_review=False)
            if first_anchor_i is None:
                first_anchor_i = i

        elif value is not None:
            expected = anchor_value + (p["page_index"] - anchor_page_index)
            if value == expected:
                entry.update(page_number=format_number(value, scheme),
                             page_number_confirmed=True, needs_review=False)
            else:
                entry.update(page_number=format_number(expected, scheme),
                             page_number_confirmed=False, needs_review=True,
                             ocr_raw_page_number=p.get("page_number"))

        elif anchor_scheme is not None:
            expected = anchor_value + (p["page_index"] - anchor_page_index)
            entry.update(page_number=format_number(expected, anchor_scheme),
                         page_number_confirmed=False, needs_review=True,
                         ocr_raw_page_number=p.get("page_number"))

        else:
            # No anchor established yet (OCR has failed on every page so far).
            entry.update(page_number=None, page_number_confirmed=False,
                         needs_review=True, ocr_raw_page_number=p.get("page_number"))

        results.append(entry)

    # Back-fill any leading pages that had no anchor yet when first processed
    # (e.g. the very first scanned page's number OCR'd as garbage).
    if first_anchor_i:
        anchor_val, anchor_sch = parse_page_number(results[first_anchor_i]["page_number"])
        anchor_pi = results[first_anchor_i]["page_index"]
        for i in range(first_anchor_i - 1, -1, -1):
            expected = anchor_val - (anchor_pi - results[i]["page_index"])
            if expected >= 1:
                results[i].update(page_number=format_number(expected, anchor_sch),
                                  page_number_confirmed=False, needs_review=True)

    return results


def run(pages_json, output_path=None):
    with open(pages_json, encoding="utf-8") as f:
        pages = json.load(f)

    reconciled = reconcile(pages)
    output_path = output_path or pages_json

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(reconciled, f, indent=2, ensure_ascii=False)

    flagged = [p for p in reconciled if p["needs_review"]]
    print(f"Reconciled {len(reconciled)} pages -> {output_path}")
    print(f"{len(flagged)} page(s) flagged for review:")
    for p in flagged:
        print(f"  scan #{p['page_index']:>4}  ->  page_number={p['page_number']!r}"
              f"  (ocr guess: {p.get('ocr_raw_page_number')!r})  {p['frame_file']}")
    if flagged:
        print("\nRun review_page_numbers.py to quickly confirm/correct these.")

    return reconciled


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pages_json")
    parser.add_argument("--output", default=None, help="defaults to overwriting pages_json")
    args = parser.parse_args()
    run(args.pages_json, args.output)
