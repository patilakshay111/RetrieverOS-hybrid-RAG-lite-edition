"""Docling PDF parsing returns one section per page with page numbers."""

from rag_pipeline.documents import load_document


def _minimal_pdf(pages: list[str]) -> bytes:
    """Build a minimal valid single-font PDF (correct xref offsets)."""
    objects: list[bytes] = []
    kids = " ".join(f"{3 + index} 0 R" for index in range(len(pages)))
    objects.append(
        f"<< /Type /Catalog /Pages 2 0 R >>".encode("ascii"),
    )
    objects.append(
        f"<< /Type /Pages /Kids [{kids}] /Count {len(pages)} >>".encode("ascii"),
    )
    content_ids = []
    for index in range(len(pages)):
        content_ids.append(3 + len(pages) + index)
    for index in range(len(pages)):
        objects.append(
            (
                f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
                f"/Contents {content_ids[index]} 0 R "
                f"/Resources << /Font << /F1 {3 + 2 * len(pages)} 0 R >> >> >>"
            ).encode("ascii")
        )
    font_id = 3 + 2 * len(pages)
    for index, text in enumerate(pages):
        escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        stream = f"BT /F1 24 Tf 100 700 Td ({escaped}) Tj ET".encode("ascii")
        objects.append(b"<< /Length " + str(len(stream)).encode("ascii") + b" >>\nstream\n" + stream + b"\nendstream")
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")

    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode("ascii") + body + b"\nendobj\n"
    xref_at = len(out)
    out += f"xref\n0 {len(objects) + 1}\n".encode("ascii")
    out += b"0000000000 65535 f \n"
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode("ascii")
    out += (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
        "startxref\n".encode("ascii")
        + f"{xref_at}\n%%EOF".encode("ascii")
    )
    return bytes(out)


def test_docling_pdf_returns_sections_per_page():
    pdf = _minimal_pdf(["First page alpha", "Second page beta"])
    sections = load_document("sample.pdf", pdf)
    assert len(sections) == 2
    assert sections[0].page_number == 1
    assert sections[1].page_number == 2
    assert "alpha" in sections[0].text
    assert "beta" in sections[1].text


def test_pdf_sections_keeps_text_without_page_provenance(monkeypatch):
    """Browser print-to-PDFs (receipts) can yield text with no page number.

    That text must land on page 1, not vanish and fail the upload.
    """
    from types import SimpleNamespace

    import rag_pipeline.documents as documents

    items = [
        (SimpleNamespace(text="Mahavitaran - Payment Receipt", prov=[]), 0),
        (SimpleNamespace(text="Amount : Rs.390", prov=[]), 0),
    ]

    class FakeDocument:
        def iterate_items(self):
            return items

    class FakeConverter:
        def convert(self, _stream):
            return SimpleNamespace(document=FakeDocument())

    monkeypatch.setattr(documents, "_converter", FakeConverter())
    sections = documents._pdf_sections(b"fake-bytes", "receipt.pdf")
    assert len(sections) == 1
    assert sections[0].page_number == 1
    assert "Rs.390" in sections[0].text


def test_scanned_pdf_falls_back_to_ocr(monkeypatch):
    """Image-only PDFs (zero fast-path text) retry once with OCR."""
    from types import SimpleNamespace

    import rag_pipeline.documents as documents

    class EmptyDocument:
        def iterate_items(self):
            return []

    class OcrDocument:
        def iterate_items(self):
            return [
                (
                    SimpleNamespace(
                        text="Mahavitaran - Payment Receipt",
                        prov=[SimpleNamespace(page_no=1)],
                    ),
                    0,
                )
            ]

    class FakeFastConverter:
        def convert(self, _stream):
            return SimpleNamespace(document=EmptyDocument())

    class FakeOcrConverter:
        def convert(self, _stream):
            return SimpleNamespace(document=OcrDocument())

    monkeypatch.setattr(documents, "_converter", FakeFastConverter())
    monkeypatch.setattr(
        documents, "_docling_ocr_converter", lambda: FakeOcrConverter()
    )
    sections = documents._pdf_sections(b"fake-scan-bytes", "scan.pdf")
    assert len(sections) == 1
    assert sections[0].page_number == 1
    assert "Payment Receipt" in sections[0].text
