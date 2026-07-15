"""
End-to-end pipeline: video -> frames -> OCR -> JSON -> per-page ODT -> combined ODT.

Recording is interactive (needs a live camera), so it's kept as a separate
script (record.py). This pipeline starts from an already-recorded video.

Usage:
    python pipeline.py path/to/book_pages.mp4 --workdir output/
"""

import argparse
import os

from frame_extraction import extract_page_frames
from build_json import build_pages_json
from reconcile_page_numbers import run as reconcile_page_numbers
from make_odt import make_all_odt
from combine_odt import combine_pages


def run_pipeline(video_path, workdir="output",
                  motion_threshold=2.5, stable_frames_required=8,
                  skip_reconcile=False, split_spreads=True, gutter_frac=None,
                  lang="eng"):
    os.makedirs(workdir, exist_ok=True)

    frames_dir = os.path.join(workdir, "frames")
    pages_json = os.path.join(workdir, "pages.json")
    odt_pages_dir = os.path.join(workdir, "odt_pages")
    combined_odt = os.path.join(workdir, "book_combined.odt")

    print("== Step 2: extracting stable spread frames ==")
    extract_page_frames(video_path, frames_dir, motion_threshold, stable_frames_required)

    print("\n== Step 3 & 4: splitting spreads + OCR + JSON ==")
    build_pages_json(frames_dir, pages_json, split_spreads=split_spreads,
                      gutter_frac=gutter_frac, lang=lang)

    if not skip_reconcile:
        print("\n== Reconciling page numbers against scan sequence ==")
        flagged = [p for p in reconcile_page_numbers(pages_json) if p["needs_review"]]
        if flagged:
            print(f"\n{len(flagged)} page number(s) need a quick manual check before "
                  f"the ODTs are generated. Run:\n"
                  f"    python review_page_numbers.py {pages_json}\n"
                  f"then re-run with --skip-reconcile to continue from here, or just "
                  f"continue now and fix pages.json/the ODTs later.")

    print("\n== Step 5: per-page ODT files ==")
    make_all_odt(pages_json, odt_pages_dir)

    print("\n== Step 6: combined ODT ==")
    combine_pages(pages_json, combined_odt)

    print(f"\nDone. Combined document: {combined_odt}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", help="path to recorded video of page turns")
    parser.add_argument("--workdir", default="output")
    parser.add_argument("--motion-threshold", type=float, default=2.5)
    parser.add_argument("--stable-frames", type=int, default=8)
    parser.add_argument("--skip-reconcile", action="store_true",
                         help="skip page-number sequence reconciliation "
                              "(e.g. you already ran it and reviewed flagged pages)")
    parser.add_argument("--no-split-spreads", action="store_true",
                         help="treat each photo as a single page instead of a "
                              "two-page open-book spread")
    parser.add_argument("--gutter-frac", type=float, default=None,
                         help="fixed left/right split point as a fraction of width "
                              "(e.g. 0.5); omit to auto-detect the spine shadow")
    parser.add_argument("--lang", default="eng",
                         help="Tesseract language code, e.g. 'fra' for French "
                              "(requires that language's tesseract data installed)")
    args = parser.parse_args()
    run_pipeline(args.video, args.workdir, args.motion_threshold,
                 args.stable_frames, args.skip_reconcile,
                 split_spreads=not args.no_split_spreads,
                 gutter_frac=args.gutter_frac, lang=args.lang)
