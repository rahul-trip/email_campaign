"""Links a résumé holds (a PDF's link annotations, a DOCX's hyperlinks): listed, never fetched."""

from __future__ import annotations

from outbound.services.documents import (
    MAX_LINK_CHARS,
    MAX_LINKS,
    read_document,
    read_document_with_links,
)
from tests.services.sample_files import docx, docx_with_links, pdf_with_links, text_pdf

GOOD = ["https://github.com/jo-test/grid", "https://jo-test.example/about"]


def test_a_pdfs_link_annotations_come_out_with_its_text() -> None:
    read = read_document_with_links(pdf_with_links("Jo CV", GOOD), "cv.pdf")
    assert read.text == "Jo CV"
    assert list(read.links) == GOOD


def test_a_docxs_hyperlinks_come_out_with_its_text() -> None:
    read = read_document_with_links(docx_with_links(["Jo CV"], GOOD), "cv.docx")
    assert read.text == "Jo CV"
    assert list(read.links) == GOOD


def test_only_http_and_https_links_survive_and_each_once() -> None:
    urls = [
        "javascript:alert(1)",
        "mailto:jo@jobs.example",
        "ftp://files.example/cv",
        "https://jo-test.example/a",
        "https://jo-test.example/a",
        "http://plain.example",
        "https://too-long.example/" + "x" * MAX_LINK_CHARS,
    ]
    read = read_document_with_links(pdf_with_links("Jo CV", urls), "cv.pdf")
    assert list(read.links) == ["https://jo-test.example/a", "http://plain.example"]


def test_at_most_thirty_links_are_kept() -> None:
    urls = [f"https://site{i}.example" for i in range(MAX_LINKS + 10)]
    read = read_document_with_links(docx_with_links(["Jo CV"], urls), "cv.docx")
    assert len(read.links) == MAX_LINKS


def test_a_file_with_no_links_has_none_and_read_document_is_unchanged() -> None:
    assert read_document_with_links(text_pdf(["Jo CV"]), "cv.pdf").links == ()
    assert read_document_with_links(docx(["Jo CV"]), "cv.docx").links == ()
    assert read_document(pdf_with_links("Jo CV", GOOD), "cv.pdf") == "Jo CV"
