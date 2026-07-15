# Book Scanner

Turns photos, a scanned PDF, or a video of a book's pages into a single ODT
document, plus structured JSON and one ODT per page. Three workflows are
supported:

- **PDF workflow** (recommended if you have a scanning app): scan pages with
  a phone scanning app (built-in iOS Notes scanner, Google Drive scan,
  Adobe Scan, etc.) into one PDF; each page is rasterized and OCR'd.
- **Photo workflow**: take one photo per page yourself; no scanning app or
  video needed.
- **Video workflow**: record continuous video while turning pages; frames
  are extracted automatically.

All three converge on the same OCR -> JSON -> reconciliation -> ODT
pipeline.

Scanning apps are usually the best source material: they auto-correct
perspective/skew and crop tightly to the page, which fixes the biggest
source of OCR errors (page curvature, camera angle) before any code here
even runs. If your app has a choice, prefer a color/high-quality mode over
aggressive black-and-white compression -- that can hurt small text like
page numbers.

## Setup

```bash
pip install -r requirements.txt
# Tesseract OCR binary must also be installed:
#   Ubuntu/Debian: sudo apt install tesseract-ocr
#   macOS:         brew install tesseract
```

### Non-English text (e.g. French)

Install the language's Tesseract data pack, then pass `--lang` to whichever
pipeline script you use:

```bash
# Ubuntu/Debian
sudo apt install tesseract-ocr-fra
# macOS
brew install tesseract-lang

python src/photo_pipeline.py photos/ --workdir output/ --lang fra
# or
python src/pdf_pipeline.py book_scan.pdf --workdir output/ --lang fra
# or
python src/pipeline.py book_pages.mp4 --workdir output/ --lang fra
```

`tesseract --list-langs` shows what's installed. Language codes are
Tesseract's three-letter ISO codes (`fra`, `deu`, `spa`, `ita`, ...). You can
combine languages too, e.g. `--lang fra+eng` for a bilingual page.

## PDF workflow (recommended)

```bash
python src/pdf_pipeline.py book_scan.pdf --workdir output/
```

Requires poppler's `pdftoppm` on the system (separate from the Python
packages in requirements.txt):
```bash
sudo apt install poppler-utils   # Ubuntu/Debian
brew install poppler             # macOS
```

- Each PDF page is rasterized to a PNG at 300 DPI (`--dpi` to change) and
  run through the same OCR pipeline as the other workflows.
- Page order is exactly the PDF's page order — no filename-sorting risk.
- If a PDF page shows a two-page open spread rather than one scanned page
  (less common with scanning apps, more common if you photographed spreads
  and combined them into a PDF yourself), add `--split-spreads`.

## Photo workflow (if photographing pages yourself, no scanning app)

```bash
python src/photo_pipeline.py path/to/photos/ --workdir output/
```

- Photos are read in **natural filename order** (`IMG_2.jpg` before
  `IMG_10.jpg`), so name/number them so that order matches the order you
  photographed pages in. The script prints the order it detected before
  OCR'ing anything -- check that list matches your page order before
  walking away from a 400-page run.
- If each photo shows a two-page open spread rather than a single page, add
  `--split-spreads` (see "Two-page spreads" below).
- Supports .jpg, .jpeg, .png, .tif, .tiff, .bmp, .heic, .heif.

This produces the same `output/` structure as the other workflows (below).

## Video workflow

Record (interactive, needs a camera; press 'q' to stop):
```bash
python src/record.py --output book_pages.mp4
```
Hold each page still for about a second before turning to the next —
the motion detector uses those pauses to find page boundaries.

Run the rest of the pipeline on the recorded video:
```bash
python src/pipeline.py book_pages.mp4 --workdir output/
```

### Pipeline stages (video workflow)

1. **`src/record.py`** — record a video from a webcam while turning pages.
2. **`src/frame_extraction.py`** — detect page turns via frame-to-frame
   motion, and pull the sharpest frame from each "page held open" segment.
3. **`src/spread_split.py`** — (if scanning open spreads) splits each photo
   into a left-page image and a right-page image by detecting the spine
   shadow. Falls back to a center split if no shadow is detected.
4. **`src/ocr_extract.py`** — OCR one page image, splitting body text,
   footnotes, and the page number. The page number gets its own dedicated
   high-resolution crop+OCR pass, plus a fallback heuristic on the full-page
   text.
5. **`src/build_json.py`** / **`src/photo_pipeline.py`** — OCRs every page
   and writes `pages.json` with one record per physical page.
6. **`src/reconcile_page_numbers.py`** — cross-checks every page's OCR'd
   number against what's expected from the scan sequence (page numbers
   almost always go up by 1), auto-fills anything OCR missed or misread,
   and flags anything it had to guess with `needs_review: true`.
7. **`src/review_page_numbers.py`** — walks you through only the flagged
   pages so you can confirm/correct them by hand — a handful of pages on a
   400-page book, not all of them.
8. **`src/make_odt.py`** — write one `.odt` file per page.
9. **`src/combine_odt.py`** — merge all pages into one `.odt`, each starting
   on a new page.

Either `pipeline.py` (video) or `photo_pipeline.py` (photos) runs steps
5–9 end-to-end. Each script can also be run individually if you want to
inspect or redo one stage.

## Output

```
output/
  pages.json              structured text data for every page
  odt_pages/page_0001.odt ... one ODT per page
  book_combined.odt       all pages combined into one document
```

After the pipeline finishes, if it printed a list of flagged pages, review
them before trusting `pages.json` (the ODTs are already generated from the
best-guess numbers at that point, so re-run steps 8–9 after fixing
`pages.json` if any numbers changed):
```bash
python src/review_page_numbers.py output/pages.json
python src/make_odt.py --pages-json output/pages.json --output-dir output/odt_pages
python src/combine_odt.py --pages-json output/pages.json --output output/book_combined.odt
```

## Two-page spreads

If a photo/frame shows the book open with two pages visible at once, pass
`--split-spreads` (photo workflow) or leave the default on (video workflow
defaults to splitting; use `--no-split-spreads` to turn it off). Each spread
is cropped at the spine into a left and right page image, each OCR'd
independently, so page numbers correctly advance by 1 across the spread
(left page, then right page) rather than by 1 per photo.

If the gutter (spine) split ever lands in the wrong place — e.g. very flat
lighting with no visible spine shadow, or a book held at an angle — pass
`--gutter-frac 0.5` (or whatever fraction fits your setup) to force a fixed
split point instead of relying on shadow detection.

## Scanning a long book (400+ pages)

- Batch it (e.g. per chapter) instead of one continuous session, so a
  problem partway through only costs you redoing one batch.
- Use a copy stand or weighted cradle so the camera and page position stay
  fixed — this keeps thresholds/lighting consistent across the whole
  session.
- Keep whichever corner the page number sits in unobstructed.
- Reconciliation assumes one scanned page per physical page in the correct
  order. In the video workflow, if `frame_extraction.py` ever merges two
  page turns into one segment or splits one into two, page_index and the
  true physical order drift apart, and reconciliation will confidently
  produce wrong numbers instead of flagging them. In the photo workflow,
  the equivalent risk is photos being out of order or a page missed — the
  printed photo order list is your check for that. Worth spot-checking that
  `pages.json` has the number of pages you expect either way.

## Tuning notes

- **`--motion-threshold` / `--stable-frames`** (video workflow only): raise
  the threshold or required stable-frame count if page turns are being
  detected inside a single held page (too many pages extracted); lower them
  if held pages are being missed (too few pages extracted).
- **Page-number / footnote zones** (`ocr_extract.py`,
  `page_number_zone_frac` / `footnote_zone_frac`): assumes footnotes and
  page numbers sit near the bottom of the page in a smaller font than the
  body text, which is a common but not universal layout. Adjust the zone
  fractions, or replace the heuristic entirely, to match your book.
- OCR accuracy depends heavily on lighting, focus, and page curvature near
  the spine; a copy stand or flat scanning cradle will help a lot more than
  any code change here.
