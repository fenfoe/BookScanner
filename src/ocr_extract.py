"""
Step 3: Extract text from a page image, separating body text, footnotes,
and the page number.

Requires the Tesseract OCR binary installed on the system
(e.g. `apt install tesseract-ocr` / `brew install tesseract`), plus the
pytesseract Python wrapper.

Classification heuristic (tune to your book's layout):
- Words are grouped into lines using Tesseract's block/paragraph/line ids.
- Each line's height (a proxy for font size) and vertical position are
  computed.
- A line in the bottom `page_number_zone_frac` of the page, made up of very
  few tokens that are mostly digits, is treated as the page number.
- Remaining lines in the bottom `footnote_zone_frac` of the page whose
  height is noticeably smaller than the median body-text line height are
  treated as footnotes (typical footnote layout: smaller font, bottom of
  page).
- Everything else is main body text, concatenated in reading order.
"""

import argparse
import json
import re

import cv2
import numpy as np
import pytesseract
from pytesseract import Output


def _preprocess(image_path):
    img = cv2.imread(image_path)
    if img is None:
        raise IOError(f"Could not read image: {image_path}")
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    # Adaptive threshold handles uneven lighting / page curvature better
    # than a single global threshold.
    thresh = cv2.adaptiveThreshold(
        gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 15
    )
    return img, thresh


def _group_lines(ocr_data):
    lines = {}
    n = len(ocr_data["text"])
    for i in range(n):
        text = ocr_data["text"][i].strip()
        conf = int(float(ocr_data["conf"][i])) if ocr_data["conf"][i] != "-1" else -1
        if not text or conf < 0:
            continue
        key = (ocr_data["block_num"][i], ocr_data["par_num"][i], ocr_data["line_num"][i])
        lines.setdefault(key, []).append({
            "text": text,
            "left": ocr_data["left"][i],
            "top": ocr_data["top"][i],
            "width": ocr_data["width"][i],
            "height": ocr_data["height"][i],
            "conf": conf,
        })

    result = []
    for key, words in lines.items():
        words.sort(key=lambda w: w["left"])
        line_text = " ".join(w["text"] for w in words)
        top = min(w["top"] for w in words)
        height = np.mean([w["height"] for w in words])
        conf = float(np.mean([w["conf"] for w in words]))
        result.append({"text": line_text, "top": top, "height": height,
                        "conf": conf, "word_count": len(words)})

    result.sort(key=lambda l: l["top"])
    return result


def _looks_like_page_number(text):
    stripped = text.strip()
    # Matches "12", "- 12 -", "Page 12", "xii", roman numerals, etc.
    if re.fullmatch(r"[\-–—\s]*\d{1,4}[\-–—\s]*", stripped):
        return True
    if re.fullmatch(r"(?i)page\s*\d{1,4}", stripped):
        return True
    if re.fullmatch(r"[\-–—\s]*[ivxlcdmIVXLCDM]{1,8}[\-–—\s]*", stripped):
        return True
    return False


# Characters Tesseract is allowed to output for the dedicated page-number
# crop. Digits cover normal pagination; roman numeral letters cover
# front-matter pagination (i, ii, iii, iv, ...); the rest are common
# decorations ("- 12 -", "12.").
_PAGE_NUMBER_WHITELIST = "0123456789ivxlcdmIVXLCDM.-\u2013 "


def _ocr_page_number_crop(img, zone_frac=0.12, upscale=3):
    """Crop the bottom strip of the page, upscale it, and OCR it in
    isolation. This catches small corner/footer page numbers that get
    lost in a full-page OCR pass at normal resolution."""
    h, w = img.shape[:2]
    crop_top = int(h * (1 - zone_frac))
    crop = img[crop_top:h, 0:w]

    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    gray = cv2.resize(gray, None, fx=upscale, fy=upscale, interpolation=cv2.INTER_CUBIC)
    _, thresh = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)

    # psm 6 ("uniform block of text") rather than psm 7 ("single line"),
    # since the bottom-strip crop can contain more than one line (e.g. a
    # footnote sitting just above the page number).
    config = f'--psm 6 -c tessedit_char_whitelist="{_PAGE_NUMBER_WHITELIST}"'
    raw_text = pytesseract.image_to_string(thresh, config=config)

    # Prefer the bottom-most matching line -- the page number is usually
    # the last thing in the footer, below any footnote text.
    candidates = [line.strip() for line in raw_text.splitlines() if line.strip()]
    for line in reversed(candidates):
        if _looks_like_page_number(line):
            return re.sub(r"[\-\u2013.\s]", "", line) or None
    return None


def extract_page_text(image_path, page_number_zone_frac=0.12, footnote_zone_frac=0.30,
                       lang="eng"):
    img, thresh = _preprocess(image_path)
    page_height = img.shape[0]

    ocr_data = pytesseract.image_to_data(thresh, lang=lang, output_type=Output.DICT)
    lines = _group_lines(ocr_data)

    # Dedicated high-resolution pass for the page number, since it's often
    # too small to reliably survive full-page OCR.
    page_number = _ocr_page_number_crop(img, zone_frac=page_number_zone_frac)
    page_number_source = "crop_ocr" if page_number else None

    if not lines:
        return {"body_text": "", "footnotes": [], "page_number": page_number,
                "page_number_source": page_number_source,
                "raw_lines": [], "mean_confidence": 0.0}

    # Exclude lines that look like page numbers when computing the median
    # body-text height -- a lone "12" is much shorter than a full line of
    # body text, and letting it into the median (especially on pages with
    # only a few lines total) skews footnote detection.
    non_page_number_lines = [l for l in lines if not _looks_like_page_number(l["text"])]
    height_reference = non_page_number_lines or lines
    median_height = float(np.median([l["height"] for l in height_reference]))

    page_number_zone_y = page_height * (1 - page_number_zone_frac)
    footnote_zone_y = page_height * (1 - footnote_zone_frac)

    footnote_lines = []
    body_lines = []

    for line in lines:
        in_bottom_strip = line["top"] >= page_number_zone_y
        in_footnote_zone = line["top"] >= footnote_zone_y
        is_small_font = line["height"] < median_height * 0.8

        # Skip lines that are almost certainly the page number so they
        # don't also get swept into the footnotes or body text.
        if (in_bottom_strip and line["word_count"] <= 4
                and _looks_like_page_number(line["text"])):
            if page_number is None:
                page_number = line["text"].strip()
                page_number_source = "line_heuristic"
            continue

        if in_footnote_zone and is_small_font:
            footnote_lines.append(line["text"])
            continue

        body_lines.append(line["text"])

    body_text = "\n".join(body_lines).strip()
    mean_conf = float(np.mean([l["conf"] for l in lines])) if lines else 0.0

    return {
        "body_text": body_text,
        "footnotes": footnote_lines,
        "page_number": page_number,
        "page_number_source": page_number_source,
        "raw_lines": [l["text"] for l in lines],
        "mean_confidence": round(mean_conf, 1),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image")
    args = parser.parse_args()
    result = extract_page_text(args.image)
    print(json.dumps(result, indent=2, ensure_ascii=False))
