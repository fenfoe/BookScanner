"""
Split a photographed two-page spread into separate left/right page images.

When a book is open, the camera sees two physical pages at once. This finds
the gutter (the spine crease down the middle) and crops the frame into a
left-page image and a right-page image, each of which then gets OCR'd
independently in build_json.py -- so each one keeps its own footer/page
number intact.

Gutter detection: the spine usually casts a shadow, i.e. a noticeably dark
vertical band near the horizontal center of the frame. We search a band
around the center for the darkest column. If nothing stands out (e.g. a
very flat scan with no visible shadow), we fall back to the exact center.
"""

import argparse
import os

import cv2
import numpy as np


def find_gutter_x(gray, search_frac=0.15, min_contrast=8):
    """Returns the x-coordinate (pixel column) of the detected gutter."""
    h, w = gray.shape
    center = w // 2
    radius = max(1, int(w * search_frac))
    lo, hi = max(0, center - radius), min(w, center + radius)

    col_means = gray[:, lo:hi].mean(axis=0)
    band_mean = float(col_means.mean())
    darkest_idx = int(np.argmin(col_means))
    darkest_val = float(col_means[darkest_idx])

    if band_mean - darkest_val >= min_contrast:
        return lo + darkest_idx
    return center  # no clear shadow found -- assume a flat/centered spread


def split_spread(image_path, output_dir, gutter_frac=None,
                  left_suffix="_L", right_suffix="_R"):
    """Splits one spread image into left/right page images.

    gutter_frac: override automatic detection with a fixed fraction of the
    width (e.g. 0.5 for an exact center split). Leave as None to
    auto-detect the spine shadow.
    """
    os.makedirs(output_dir, exist_ok=True)
    img = cv2.imread(image_path)
    if img is None:
        raise IOError(f"Could not read image: {image_path}")

    h, w = img.shape[:2]
    if gutter_frac is not None:
        gutter_x = int(w * gutter_frac)
    else:
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        gutter_x = find_gutter_x(gray)

    left_img = img[:, :gutter_x]
    right_img = img[:, gutter_x:]

    base = os.path.splitext(os.path.basename(image_path))[0]
    left_path = os.path.join(output_dir, f"{base}{left_suffix}.png")
    right_path = os.path.join(output_dir, f"{base}{right_suffix}.png")
    cv2.imwrite(left_path, left_img)
    cv2.imwrite(right_path, right_img)

    return left_path, right_path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image")
    parser.add_argument("--output-dir", default="split_pages")
    parser.add_argument("--gutter-frac", type=float, default=None,
                         help="fixed split fraction (e.g. 0.5); omit to auto-detect")
    args = parser.parse_args()
    left, right = split_spread(args.image, args.output_dir, args.gutter_frac)
    print(f"Left:  {left}")
    print(f"Right: {right}")
