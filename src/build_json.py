"""
Step 4: Save all page data (frame info + extracted text) as JSON.

Each entry in the frame manifest is a photo of a two-page spread (the book
lying open). This splits each spread into a left-page and a right-page
image (see spread_split.py), OCRs each half independently, and writes a
single pages.json with one record per physical page -- not per photo.

If you're instead photographing single pages (no spread), pass
--no-split-spreads to treat each frame as one page.

{
  "page_index": 1,
  "spread_index": 1,
  "side": "left",
  "frame_file": "...",
  "timestamp_sec": 3.2,
  "page_number": "12",
  "body_text": "...",
  "footnotes": ["..."],
  "mean_confidence": 91.4
}
"""

import argparse
import json
import os

from ocr_extract import extract_page_text
from spread_split import split_spread


def build_pages_json(frames_dir="frames", output_path="pages.json",
                      split_spreads=True, gutter_frac=None, lang="eng"):
    manifest_path = os.path.join(frames_dir, "frames_manifest.json")
    with open(manifest_path) as f:
        manifest = json.load(f)

    split_dir = os.path.join(frames_dir, "split_pages")
    pages = []
    next_index = 1

    for entry in manifest:
        if split_spreads:
            left_path, right_path = split_spread(entry["frame_file"], split_dir, gutter_frac)
            sides = [("left", left_path), ("right", right_path)]
        else:
            sides = [("single", entry["frame_file"])]

        for side_name, img_path in sides:
            print(f"OCR: spread {entry['page_index']} ({side_name}) -> {img_path}")
            ocr_result = extract_page_text(img_path, lang=lang)
            pages.append({
                "page_index": next_index,
                "spread_index": entry["page_index"],
                "side": side_name,
                "frame_file": img_path,
                "timestamp_sec": entry["timestamp_sec"],
                "page_number": ocr_result["page_number"],
                "page_number_source": ocr_result["page_number_source"],
                "body_text": ocr_result["body_text"],
                "footnotes": ocr_result["footnotes"],
                "mean_confidence": ocr_result["mean_confidence"],
            })
            next_index += 1

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(pages, f, indent=2, ensure_ascii=False)

    print(f"Wrote {len(pages)} page records -> {output_path}")
    return pages


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frames-dir", default="frames")
    parser.add_argument("--output", default="pages.json")
    parser.add_argument("--no-split-spreads", action="store_true",
                         help="treat each photo as a single page instead of a two-page spread")
    parser.add_argument("--gutter-frac", type=float, default=None,
                         help="fixed left/right split point as a fraction of width "
                              "(e.g. 0.5); omit to auto-detect the spine shadow")
    parser.add_argument("--lang", default="eng",
                         help="Tesseract language code, e.g. 'fra' for French "
                              "(requires that language's tesseract data installed)")
    args = parser.parse_args()
    build_pages_json(args.frames_dir, args.output,
                      split_spreads=not args.no_split_spreads,
                      gutter_frac=args.gutter_frac, lang=args.lang)
