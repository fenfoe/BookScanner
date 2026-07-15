"""
Process a folder of individual page photos (one photo per page) straight
through to JSON + ODT, with no video/motion-detection step at all.

Photos are read in natural filename order (IMG_2.jpg before IMG_10.jpg),
so name them so that order matches the order you photographed the pages in
-- most camera apps already do this via sequential filenames or you can
rename in bulk before running this.

Usage:
    python photo_pipeline.py path/to/photos/ --workdir output/ --lang fra
"""

import argparse
import json
import os
import re

from ocr_extract import extract_page_text
from spread_split import split_spread
from reconcile_page_numbers import run as reconcile_page_numbers
from make_odt import make_all_odt
from combine_odt import combine_pages

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp", ".heic", ".heif"}


def _natural_sort_key(path):
    name = os.path.basename(path)
    return [int(tok) if tok.isdigit() else tok.lower() for tok in re.split(r"(\d+)", name)]


def list_photos(photos_dir):
    files = [os.path.join(photos_dir, f) for f in os.listdir(photos_dir)
             if os.path.splitext(f)[1].lower() in IMAGE_EXTENSIONS]
    files.sort(key=_natural_sort_key)
    return files


def build_pages_json_from_photos(photos_dir, output_path="pages.json", lang="eng",
                                  split_spreads=False, gutter_frac=None):
    photos = list_photos(photos_dir)
    if not photos:
        raise ValueError(f"No image files found in {photos_dir}")

    print("Photo order (check this matches your page order!):")
    for p in photos:
        print(f"  {os.path.basename(p)}")

    split_dir = os.path.join(photos_dir, "split_pages")
    pages = []
    next_index = 1

    for photo in photos:
        if split_spreads:
            left_path, right_path = split_spread(photo, split_dir, gutter_frac)
            sides = [("left", left_path), ("right", right_path)]
        else:
            sides = [("single", photo)]

        for side_name, img_path in sides:
            print(f"OCR: {os.path.basename(photo)} ({side_name})")
            ocr_result = extract_page_text(img_path, lang=lang)
            pages.append({
                "page_index": next_index,
                "source_photo": photo,
                "side": side_name,
                "frame_file": img_path,
                "page_number": ocr_result["page_number"],
                "page_number_source": ocr_result["page_number_source"],
                "body_text": ocr_result["body_text"],
                "footnotes": ocr_result["footnotes"],
                "mean_confidence": ocr_result["mean_confidence"],
            })
            next_index += 1

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(pages, f, indent=2, ensure_ascii=False)

    print(f"\nWrote {len(pages)} page records -> {output_path}")
    return pages


def run_photo_pipeline(photos_dir, workdir="output", lang="eng",
                        split_spreads=False, gutter_frac=None, skip_reconcile=False):
    os.makedirs(workdir, exist_ok=True)
    pages_json = os.path.join(workdir, "pages.json")
    odt_pages_dir = os.path.join(workdir, "odt_pages")
    combined_odt = os.path.join(workdir, "book_combined.odt")

    print("== OCR + JSON ==")
    build_pages_json_from_photos(photos_dir, pages_json, lang, split_spreads, gutter_frac)

    if not skip_reconcile:
        print("\n== Reconciling page numbers against scan sequence ==")
        flagged = [p for p in reconcile_page_numbers(pages_json) if p["needs_review"]]
        if flagged:
            print(f"\n{len(flagged)} page number(s) need a quick manual check. Run:\n"
                  f"    python review_page_numbers.py {pages_json}")

    print("\n== Per-page ODT files ==")
    make_all_odt(pages_json, odt_pages_dir)

    print("\n== Combined ODT ==")
    combine_pages(pages_json, combined_odt)

    print(f"\nDone. Combined document: {combined_odt}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("photos_dir", help="folder containing one photo per page")
    parser.add_argument("--workdir", default="output")
    parser.add_argument("--lang", default="eng",
                         help="Tesseract language code, e.g. 'fra' for French "
                              "(requires that language's tesseract data installed)")
    parser.add_argument("--split-spreads", action="store_true",
                         help="each photo shows a two-page open spread; split "
                              "into left/right pages before OCR")
    parser.add_argument("--gutter-frac", type=float, default=None,
                         help="fixed left/right split point as a fraction of width "
                              "(only used with --split-spreads)")
    parser.add_argument("--skip-reconcile", action="store_true")
    args = parser.parse_args()
    run_photo_pipeline(args.photos_dir, args.workdir, args.lang,
                        args.split_spreads, args.gutter_frac, args.skip_reconcile)
