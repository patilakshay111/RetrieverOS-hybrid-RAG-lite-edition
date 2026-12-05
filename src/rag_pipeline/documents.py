# documents.py: loads supported file formats and extracts clean text with section metadata

from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import PurePath
import re
import threading

from bs4 import BeautifulSoup


# Keep extracted text associated with the source heading and optional PDF page.
@dataclass(frozen=True)
class DocumentSection:
    heading: str | None
    text: str
    page_number: int | None = None


# Normalize Markdown headings and preserve section boundaries for chunking.
def _markdown_sections(text: str) -> list[DocumentSection]:
    sections: list[DocumentSection] = []
    heading: str | None = None
    lines: list[str] = []
    for line in text.splitlines():
        match = re.match(r"^\s{0,3}#{1,6}\s+(.+?)\s*#*\s*$", line)
        if match:
            if "\n".join(lines).strip():
                sections.append(DocumentSection(heading, "\n".join(lines).strip()))
            heading = match.group(1).strip()
            lines = []
        else:
            lines.append(line)
    if "\n".join(lines).strip():
        sections.append(DocumentSection(heading, "\n".join(lines).strip()))
    return sections or [DocumentSection(None, text.strip())]


# Extract text from HTML while retaining headings as section labels.
def _html_sections(text: str) -> list[DocumentSection]:
    soup = BeautifulSoup(text, "html.parser")
    for node in soup(["script", "style", "noscript", "svg"]):
        node.decompose()
    sections: list[DocumentSection] = []
    heading: str | None = None
    blocks: list[str] = []
    for element in soup.find_all(["h1", "h2", "h3", "h4", "h5", "h6", "p", "li"]):
        value = " ".join(element.get_text(" ", strip=True).split())
        if not value:
            continue
        if element.name and element.name.startswith("h"):
            if blocks:
                sections.append(DocumentSection(heading, "\n".join(blocks)))
            heading = value
            blocks = []
        else:
            blocks.append(value)
    if blocks:
        sections.append(DocumentSection(heading, "\n".join(blocks)))
    if not sections:
        plain = " ".join(soup.get_text(" ", strip=True).split())
        sections.append(DocumentSection(None, plain))
    return sections


# Read PDF pages with Docling so retrieved chunks keep layout-aware text and
# page numbers. The converter (and its layout model) loads lazily on the first
# PDF so plain startup and non-PDF uploads never pay for it. OCR and table
# structure are off on the fast path: text PDFs parse in one quick pass.
# Scanned/image-only PDFs yield zero text that way, so they get a second pass
# with the OCR converter (RapidOCR, torch-free; its small models download once
# on the first scanned PDF and are cached after that).
_converter = None
_ocr_converter = None
_converter_lock = threading.Lock()


def _docling_converter():
    global _converter
    if _converter is None:
        with _converter_lock:
            if _converter is None:
                from docling.datamodel.base_models import InputFormat
                from docling.datamodel.pipeline_options import PdfPipelineOptions
                from docling.document_converter import (
                    DocumentConverter,
                    PdfFormatOption,
                )

                options = PdfPipelineOptions(do_ocr=False, do_table_structure=False)
                _converter = DocumentConverter(
                    format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)}
                )
    return _converter


def _docling_ocr_converter():
    global _ocr_converter
    if _ocr_converter is None:
        with _converter_lock:
            if _ocr_converter is None:
                from docling.datamodel.base_models import InputFormat
                from docling.datamodel.pipeline_options import (
                    PdfPipelineOptions,
                    RapidOcrOptions,
                )
                from docling.document_converter import (
                    DocumentConverter,
                    PdfFormatOption,
                )

                options = PdfPipelineOptions(
                    do_ocr=True,
                    do_table_structure=False,
                    ocr_options=RapidOcrOptions(),
                )
                _ocr_converter = DocumentConverter(
                    format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)}
                )
    return _ocr_converter


def _page_no(item) -> int | None:
    for prov in getattr(item, "prov", None) or []:
        page_no = getattr(prov, "page_no", None)
        if isinstance(page_no, int):
            return page_no
    return None


def _collect_pages(result) -> list[DocumentSection]:
    """Group converted text items per page; keep items lacking page numbers."""
    pages: dict[int, list[str]] = {}
    order: list[int] = []
    # Browser print-to-PDFs (receipts, bills) often carry text items without
    # page provenance (headers, footers, form fields). Dropping those could
    # empty the whole document, so they join page 1 instead of vanishing.
    unpaged: list[str] = []
    try:
        for item, _level in result.document.iterate_items():
            text = getattr(item, "text", "") or ""
            if not text.strip():
                continue
            page_no = _page_no(item)
            if page_no is None:
                unpaged.append(text.strip())
                continue
            if page_no not in pages:
                pages[page_no] = []
                order.append(page_no)
            pages[page_no].append(text.strip())
    except Exception as error:
        raise ValueError("The uploaded PDF could not be parsed into text.") from error
    if unpaged:
        first = order[0] if order else 1
        if first not in pages:
            pages[first] = []
            order.append(first)
        pages[first] = unpaged + pages[first]
    sections = [
        DocumentSection(None, "\n".join(pages[number]).strip(), page_number=number)
        for number in sorted(order)
    ]
    return [section for section in sections if section.text.strip()]


def _pdf_sections(content: bytes, filename: str = "upload.pdf") -> list[DocumentSection]:
    import io

    try:
        from docling_core.types.io import DocumentStream

        converter = _docling_converter()
        stream = DocumentStream(name=filename, stream=io.BytesIO(content))
        result = converter.convert(stream)
    except Exception as error:
        raise ValueError("The uploaded PDF could not be read.") from error
    sections = _collect_pages(result)
    if sections:
        return sections
    # Zero text on the fast path means a scanned/image-only PDF — retry once
    # with OCR instead of rejecting the upload.
    try:
        from docling_core.types.io import DocumentStream

        ocr_converter = _docling_ocr_converter()
        ocr_result = ocr_converter.convert(
            DocumentStream(name=filename, stream=io.BytesIO(content))
        )
    except ImportError as error:
        raise ValueError(
            "This PDF looks scanned (no selectable text). Install OCR support "
            "with `pip install rapidocr-onnxruntime` and upload again."
        ) from error
    except Exception as error:
        raise ValueError("The uploaded PDF could not be read, even with OCR.") from error
    return _collect_pages(ocr_result)


# Convert a supported upload into normalized sections without executing document content.
def load_document(filename: str, content: bytes) -> list[DocumentSection]:
    suffix = PurePath(filename).suffix.lower()
    if suffix not in {".md", ".markdown", ".txt", ".html", ".htm", ".pdf"}:
        raise ValueError(f"Unsupported file type {suffix or '(no extension)'}; use Markdown, text, HTML, or PDF.")
    if suffix == ".pdf":
        return _pdf_sections(content, filename)
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise ValueError(f"{filename} is not valid UTF-8 text.") from error
    if suffix in {".md", ".markdown"}:
        sections = _markdown_sections(text)
    elif suffix in {".html", ".htm"}:
        sections = _html_sections(text)
    else:
        sections = [DocumentSection(None, text.strip())]
    return [
        DocumentSection(section.heading, section.text, section.page_number)
        for section in sections
        if section.text.strip()
    ]
