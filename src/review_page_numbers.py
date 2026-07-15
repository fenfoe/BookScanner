"""
Interactively confirm/correct only the pages that reconcile_page_numbers.py
flagged with needs_review=True. On a 400+ page book this is normally a
handful of pages, not all of them.

For each flagged page it opens the page image (default: your OS's image
viewer) and asks you to confirm or type the correct page number.

Usage:
    python review_page_numbers.py pages.json
"""

import argparse
import json
import subprocess
import sys


def _open_image(path):
    try:
        if sys.platform == "darwin":
            subprocess.run(["open", path], check=False)
        elif sys.platform.startswith("linux"):
            subprocess.run(["xdg-open", path], check=False)
        elif sys.platform.startswith("win"):
            import os
            os.startfile(path)  # noqa
    except Exception:
        pass  # non-fatal -- user can still open it manually from the printed path


def review(pages_json, auto_open=True):
    with open(pages_json, encoding="utf-8") as f:
        pages = json.load(f)

    flagged = [p for p in pages if p.get("needs_review")]
    if not flagged:
        print("Nothing flagged for review.")
        return

    print(f"{len(flagged)} page(s) to review. Press Enter to accept the guess, "
          f"or type the correct page number.\n")

    for p in flagged:
        print(f"Scan #{p['page_index']}  |  guess: {p['page_number']!r}"
              f"  |  ocr saw: {p.get('ocr_raw_page_number')!r}")
        print(f"  image: {p['frame_file']}")
        if auto_open:
            _open_image(p["frame_file"])

        answer = input("  correct page number (Enter to accept guess, 's' to skip): ").strip()
        if answer.lower() == "s":
            print("  skipped, still flagged for review.\n")
            continue
        if answer:
            p["page_number"] = answer
        p["needs_review"] = False
        p["page_number_confirmed"] = True
        p.pop("ocr_raw_page_number", None)

        with open(pages_json, "w", encoding="utf-8") as f:
            json.dump(pages, f, indent=2, ensure_ascii=False)
        print("  saved.\n")

    remaining = sum(1 for p in pages if p.get("needs_review"))
    print(f"Done. {remaining} page(s) still flagged (skipped).")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pages_json")
    parser.add_argument("--no-open", action="store_true", help="don't auto-open images")
    args = parser.parse_args()
    review(args.pages_json, auto_open=not args.no_open)
