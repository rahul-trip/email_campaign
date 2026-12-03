"""Text out of an uploaded résumé or LinkedIn export: PDF and DOCX, hostile files refused
with one plain message each (phase 6j)."""

from __future__ import annotations

import time

import pytest

from outbound.domain.errors import InvalidInput
from outbound.services.documents import (
    MAX_TEXT_CHARS,
    MAX_UPLOAD_BYTES,
    MAX_XML_BYTES,
    UNREADABLE,
    read_document,
)
from tests.services.sample_files import (
    blank_pdf,
    docx,
    docx_with_xml,
    encrypted_pdf,
    text_pdf,
    zip_of,
)

GENERIC = "Upload a PDF or a Word (.docx) file."
TOO_BIG = "The file is larger than 5 MB."


def refusal(data: bytes, filename: str | None) -> str:
    with pytest.raises(InvalidInput) as info:
        read_document(data, filename)
    return str(info.value)


# ----------------------------------------------------------------------- reading


def test_a_text_pdf_gives_its_text() -> None:
    assert read_document(text_pdf(["Hello from the CV"]), "cv.pdf") == "Hello from the CV"


def test_a_docx_gives_its_text_with_paragraphs_on_separate_lines_and_ampersands_unescaped() -> None:
    text = read_document(docx(["Jo &amp; Co", "Second paragraph"]), "cv.docx")
    assert text == "Jo & Co\nSecond paragraph"


def test_a_file_with_no_name_is_read_by_its_signature() -> None:
    assert read_document(text_pdf(["Nameless"]), None) == "Nameless"


def test_text_over_60000_characters_is_cut_to_exactly_60000() -> None:
    text = read_document(docx(["a" * 70_000]), "long.docx")
    assert len(text) == MAX_TEXT_CHARS == 60_000


def test_the_limits_are_the_ones_the_product_states() -> None:
    assert MAX_UPLOAD_BYTES == 5 * 1024 * 1024
    assert MAX_XML_BYTES == 10 * 1024 * 1024


# ----------------------------------------------------------------------- refusals


def test_a_file_over_5_mb_plus_one_byte_is_refused() -> None:
    data = b"%PDF-" + b"0" * (MAX_UPLOAD_BYTES + 1 - 5)
    assert len(data) == MAX_UPLOAD_BYTES + 1
    assert refusal(data, "cv.pdf") == TOO_BIG


def test_a_file_of_exactly_5_mb_is_not_refused_for_its_size() -> None:
    data = b"%PDF-" + b"0" * (MAX_UPLOAD_BYTES - 5)
    assert len(data) == MAX_UPLOAD_BYTES
    assert refusal(data, "cv.pdf") != TOO_BIG


def test_an_executable_is_refused() -> None:
    assert refusal(b"MZ\x90\x00" + b"\x00" * 100, "setup.exe") == GENERIC


def test_pdf_bytes_named_docx_are_refused() -> None:
    assert refusal(text_pdf(["Hello"]), "cv.docx") == GENERIC


def test_docx_bytes_named_pdf_are_refused() -> None:
    assert refusal(docx(["Hello"]), "cv.pdf") == GENERIC


def test_an_encrypted_pdf_is_refused_as_unreadable() -> None:
    assert refusal(encrypted_pdf(), "cv.pdf") == UNREADABLE


def test_a_pdf_of_31_pages_is_refused() -> None:
    assert refusal(text_pdf([f"page {n}" for n in range(31)]), "cv.pdf") == (
        "The PDF has more than 30 pages."
    )


def test_a_pdf_of_30_pages_is_read() -> None:
    text = read_document(text_pdf([f"page {n}" for n in range(30)]), "cv.pdf")
    assert text.startswith("page 0") and "page 29" in text


def test_a_pdf_with_no_text_is_refused_as_unreadable() -> None:
    assert refusal(blank_pdf(2), "scan.pdf") == UNREADABLE


def test_random_bytes_after_the_pdf_header_are_refused_as_unreadable() -> None:
    data = b"%PDF-1.7\n" + bytes(range(256)) * 8
    assert refusal(data, "cv.pdf") == UNREADABLE


def test_a_zip_without_a_document_part_is_refused_as_unreadable() -> None:
    data = zip_of({"readme.txt": "not a word file"})
    assert refusal(data, "cv.docx") == UNREADABLE


def test_a_docx_with_a_doctype_is_refused_as_unreadable() -> None:
    xml = (
        '<?xml version="1.0"?><!DOCTYPE w:document [<!ENTITY x "boom">]>'
        '<w:document xmlns:w="urn:w"><w:body><w:p><w:r><w:t>&x;</w:t></w:r></w:p>'
        "</w:body></w:document>"
    )
    assert refusal(docx_with_xml(xml), "cv.docx") == UNREADABLE


def test_a_docx_whose_text_part_unpacks_to_over_10_mb_is_refused() -> None:
    data = docx_with_xml(b"\x00" * (MAX_XML_BYTES + 1))
    assert len(data) < MAX_UPLOAD_BYTES  # small as uploaded: the bomb is in what it holds
    assert refusal(data, "cv.docx") == UNREADABLE


# ----------------------------------------------------------------------- speed


def test_ten_mb_of_angle_brackets_is_read_in_under_five_seconds() -> None:
    data = docx_with_xml("<" * MAX_XML_BYTES)
    started = time.perf_counter()
    text = read_document(data, "cv.docx")  # a lone "<" is not a tag: it is text, cut to the cap
    assert time.perf_counter() - started < 5
    assert text == "<" * MAX_TEXT_CHARS
