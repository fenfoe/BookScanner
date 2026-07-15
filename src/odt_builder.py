"""
Shared helpers for turning a page-data dict into ODT content.
Used by both make_odt.py (one file per page) and combine_odt.py
(all pages in a single file).
"""

from odf.opendocument import OpenDocumentText
from odf.style import Style, TextProperties, ParagraphProperties
from odf.text import H, P

HEADING_STYLE_NAME = "PageHeading"
FOOTNOTE_HEADING_STYLE_NAME = "FootnoteHeading"
FOOTNOTE_TEXT_STYLE_NAME = "FootnoteText"
PAGE_BREAK_STYLE_NAME = "PageBreakBefore"


def _ensure_styles(doc):
    """Add the paragraph/text styles we need, once per document."""
    if getattr(doc, "_book_scanner_styles_added", False):
        return

    heading_style = Style(name=HEADING_STYLE_NAME, family="paragraph")
    heading_style.addElement(TextProperties(fontsize="16pt", fontweight="bold"))
    doc.styles.addElement(heading_style)

    footnote_heading_style = Style(name=FOOTNOTE_HEADING_STYLE_NAME, family="paragraph")
    footnote_heading_style.addElement(TextProperties(fontsize="11pt", fontweight="bold"))
    doc.styles.addElement(footnote_heading_style)

    footnote_text_style = Style(name=FOOTNOTE_TEXT_STYLE_NAME, family="paragraph")
    footnote_text_style.addElement(TextProperties(fontsize="9pt", fontstyle="italic"))
    doc.styles.addElement(footnote_text_style)

    page_break_style = Style(name=PAGE_BREAK_STYLE_NAME, family="paragraph")
    page_break_style.addElement(ParagraphProperties(breakbefore="page"))
    doc.styles.addElement(page_break_style)

    doc._book_scanner_styles_added = True


def add_page_content(doc, page_data, page_break_before=False):
    """Append one page's content (heading, body, footnotes, page number)
    to an OpenDocumentText. If page_break_before is True, a page break is
    inserted before this page's heading (used when combining pages)."""
    _ensure_styles(doc)

    heading_style_name = PAGE_BREAK_STYLE_NAME if page_break_before else HEADING_STYLE_NAME
    label = page_data.get("page_number") or f"(scan {page_data['page_index']})"
    heading = H(outlinelevel=1, stylename=heading_style_name, text=f"Page {label}")
    doc.text.addElement(heading)

    body_text = page_data.get("body_text", "") or ""
    for paragraph in body_text.split("\n"):
        if paragraph.strip():
            doc.text.addElement(P(text=paragraph))

    footnotes = page_data.get("footnotes") or []
    if footnotes:
        doc.text.addElement(P(stylename=FOOTNOTE_HEADING_STYLE_NAME, text="Footnotes"))
        for note in footnotes:
            if note.strip():
                doc.text.addElement(P(stylename=FOOTNOTE_TEXT_STYLE_NAME, text=note))


def new_document():
    doc = OpenDocumentText()
    _ensure_styles(doc)
    return doc
