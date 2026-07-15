"""
Process a scanned PDF (e.g. from a phone scanning app, one page per PDF
page) straight through to JSON + ODT.

Rasterizes each PDF page to a high-resolution PNG with poppler's
`pdftoppm` (already on the system if you have `pdfinfo`/`pdftoppm`
available -- `sudo apt install poppler-utils` / `brew install poppler` if
not), then runs the same OCR -> reconciliation -> ODT pipeline used for
photos and video.

Usage:
    python pdf_pipeline.py book_scan.pdf --workdir output/ --lang fra
"""

import argparse
import glob
import os
import re
import subprocess

from ocr_extract import extract_page_text
from spread_split import split_spread
from reconcile_page_numbers import run as reconcile_page_numbers
from make_odt import make_all_odt
from combine_odt import combine_pages

DEFAULT_DPI = 300  # good balance of OCR accuracy vs. processing time/size


def _natural_sort_key(path):
    name = os.path.basename(path)
    return [int(tok) if tok.isdigit() else tok.lower() for tok in re.split(r"(\d+)", name)]


def rasterize_pdf(pdf_path, output_dir, dpi=DEFAULT_DPI):
    """Renders every page of a PDF to a PNG using poppler's pdftoppm."""
    os.makedirs(output_dir, exist_ok=True)
    prefix = os.path.join(output_dir, "page")
    try:
        subprocess.run(
            ["pdftoppm", "-png", "-r", str(dpi), pdf_path, prefix],
            check=True, capture_output=True, text=True,
        )
    except FileNotFoundError:
        raise RuntimeError(
            "pdftoppm not found. Install poppler-utils "
            "(Ubuntu/Debian: `sudo apt install poppler-utils`; "
            "macOS: `brew install poppler`) and try again."
        )
    except subprocess.CalledProcessError as e:
        raise RuntimeError(f"pdftoppm failed: {e.stderr}")

    pages = sorted(glob.glob(prefix + "-*.png"), key=_natural_sort_key)
    if not pages:
        raise RuntimeError(f"pdftoppm produced no output for {pdf_path}")
    return pages


def build_pages_json_from_pdf(pdf_path, output_path="pages.json", lang="eng",
                               split_spreads=False, gutter_frac=None,
                               dpi=DEFAULT_DPI, raster_dir=None):
    import json

    raster_dir = raster_dir or os.path.join(os.path.dirname(output_path) or ".", "pdf_pages")
    page_images = rasterize_pdf(pdf_path, raster_dir, dpi)
    print(f"Rasterized {len(page_images)} PDF page(s) at {dpi} DPI -> {raster_dir}")

    split_dir = os.path.join(raster_dir, "split_pages")
    pages = []
    next_index = 1

    for page_image in page_images:
        if split_spreads:
            left_path, right_path = split_spread(page_image, split_dir, gutter_frac)
            sides = [("left", left_path), ("right", right_path)]
        else:
            sides = [("single", page_image)]

        for side_name, img_path in sides:
            print(f"OCR: {os.path.basename(page_image)} ({side_name})")
            ocr_result = extract_page_text(img_path, lang=lang)
            pages.append({
                "page_index": next_index,
                "source_pdf_page": page_image,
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


def run_pdf_pipeline(pdf_path, workdir="output", lang="eng",
                      split_spreads=False, gutter_frac=None,
                      skip_reconcile=False, dpi=DEFAULT_DPI):
    os.makedirs(workdir, exist_ok=True)
    pages_json = os.path.join(workdir, "pages.json")
    odt_pages_dir = os.path.join(workdir, "odt_pages")
    combined_odt = os.path.join(workdir, "book_combined.odt")
    raster_dir = os.path.join(workdir, "pdf_pages")

    print("== Rasterizing PDF + OCR + JSON ==")
    build_pages_json_from_pdf(pdf_path, pages_json, lang, split_spreads,
                               gutter_frac, dpi, raster_dir)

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
    parser.add_argument("pdf", help="scanned PDF, one page per PDF page")
    parser.add_argument("--workdir", default="output")
    parser.add_argument("--lang", default="eng",
                         help="Tesseract language code, e.g. 'fra' for French "
                              "(requires that language's tesseract data installed)")
    parser.add_argument("--split-spreads", action="store_true",
                         help="each PDF page shows a two-page open spread; "
                              "split into left/right pages before OCR")
    parser.add_argument("--gutter-frac", type=float, default=None,
                         help="fixed left/right split point as a fraction of width "
                              "(only used with --split-spreads)")
    parser.add_argument("--dpi", type=int, default=DEFAULT_DPI,
                         help="rasterization resolution; higher helps small "
                              "text/page numbers at the cost of speed")
    parser.add_argument("--skip-reconcile", action="store_true")
    args = parser.parse_args()
    run_pdf_pipeline(args.pdf, args.workdir, args.lang, args.split_spreads,
                      args.gutter_frac, args.skip_reconcile, args.dpi)
