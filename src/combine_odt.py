"""
Step 6: Combine the pages into a single ODT document.

Reads pages.json and builds one ODT with all pages in page_index order,
each starting on a new page (except the first).
"""

import argparse
import json

from odt_builder import new_document, add_page_content


def combine_pages(pages_json="pages.json", output_path="book_combined.odt"):
    with open(pages_json, encoding="utf-8") as f:
        pages = json.load(f)

    pages.sort(key=lambda p: p["page_index"])

    doc = new_document()
    for i, page_data in enumerate(pages):
        add_page_content(doc, page_data, page_break_before=(i > 0))

    doc.save(output_path)
    print(f"Combined {len(pages)} pages -> {output_path}")
    return output_path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pages-json", default="pages.json")
    parser.add_argument("--output", default="book_combined.odt")
    args = parser.parse_args()
    combine_pages(args.pages_json, args.output)
