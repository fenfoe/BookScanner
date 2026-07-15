"""
Step 5: Create an ODT file for each page.

Reads pages.json (produced by build_json.py) and writes one .odt file per
page into an output directory, e.g. odt_pages/page_0001.odt.
"""

import argparse
import json
import os

from odt_builder import new_document, add_page_content


def make_odt_for_page(page_data, output_dir="odt_pages"):
    os.makedirs(output_dir, exist_ok=True)
    doc = new_document()
    add_page_content(doc, page_data)
    fname = os.path.join(output_dir, f"page_{page_data['page_index']:04d}.odt")
    doc.save(fname)
    return fname


def make_all_odt(pages_json="pages.json", output_dir="odt_pages"):
    with open(pages_json, encoding="utf-8") as f:
        pages = json.load(f)

    written = []
    for page_data in pages:
        fname = make_odt_for_page(page_data, output_dir)
        written.append(fname)
        print(f"Wrote {fname}")

    print(f"Wrote {len(written)} ODT files -> {output_dir}")
    return written


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pages-json", default="pages.json")
    parser.add_argument("--output-dir", default="odt_pages")
    args = parser.parse_args()
    make_all_odt(args.pages_json, args.output_dir)
