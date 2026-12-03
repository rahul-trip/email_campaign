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
    WORD_NS,
    blank_pdf,
    docx,
    docx_with_xml,
    docx_xml,
    encrypted_pdf,
    text_pdf,
    with_declared_size,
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


# ----------------------------------------------------------------------- the limits, edge by edge


def test_a_docx_text_part_of_exactly_10_mb_is_read() -> None:
    xml = docx_xml("at the limit", pad_to=MAX_XML_BYTES)
    assert len(xml.encode()) == MAX_XML_BYTES
    assert read_document(docx_with_xml(xml), "cv.docx") == "at the limit"


def test_a_docx_text_part_one_byte_over_10_mb_is_refused() -> None:
    xml = docx_xml("over the limit", pad_to=MAX_XML_BYTES + 1)
    data = docx_with_xml(xml)
    assert len(data) < MAX_UPLOAD_BYTES
    assert refusal(data, "cv.docx") == UNREADABLE


def test_a_docx_that_claims_to_be_huge_is_refused_even_though_it_is_small() -> None:
    honest = docx(["Jo Bloggs"])
    assert read_document(honest, "cv.docx") == "Jo Bloggs"
    lying = with_declared_size(honest, MAX_XML_BYTES + 1)
    assert refusal(lying, "cv.docx") == UNREADABLE


def test_a_docx_that_claims_to_be_tiny_but_unpacks_to_30_mb_is_refused_quickly() -> None:
    big = docx_xml("x", pad_to=30 * 1024 * 1024)
    assert refusal(docx_with_xml(big), "cv.docx") == UNREADABLE  # the honest bomb
    lying = with_declared_size(docx_with_xml(big), 100)
    started = time.perf_counter()
    assert refusal(lying, "cv.docx") == UNREADABLE
    assert time.perf_counter() - started < 5


@pytest.mark.parametrize(
    "doctype", ["<!DOCTYPE x>", "<!doctype x>", "<! DOCTYPE x>", "<!DocType x [<!ENTITY a 'b'>]>"]
)
def test_a_doctype_is_refused_however_it_is_spelled(doctype: str) -> None:
    xml = f"{doctype}{docx_xml('hello')}"
    assert refusal(docx_with_xml(xml), "cv.docx") == UNREADABLE


def test_a_docx_with_the_word_doctype_in_its_text_but_no_declaration_is_read() -> None:
    assert (
        read_document(docx(["I wrote a DOCTYPE parser"]), "cv.docx") == "I wrote a DOCTYPE parser"
    )


def test_tabs_and_line_breaks_in_a_docx_become_tabs_and_newlines() -> None:
    xml = (
        f'<w:document xmlns:w="{WORD_NS}"><w:body><w:p><w:r><w:t>a</w:t><w:tab/><w:t>b</w:t>'
        "<w:br/><w:t>c</w:t></w:r></w:p></w:body></w:document>"
    )
    assert read_document(docx_with_xml(xml), "cv.docx") == "a\tb\nc"


def test_a_pdf_with_more_than_60000_characters_is_cut_to_exactly_60000() -> None:
    pages = [f"{n:02d}" + "z" * 3000 for n in range(30)]  # 90,000 characters over 30 pages
    text = read_document(text_pdf(pages), "long.pdf")
    assert len(text) == 60_000
    assert text.startswith("00zzz")


@pytest.mark.parametrize("name", ["CV.PDF", "cv", None])
def test_a_pdf_is_read_with_an_upper_case_or_missing_extension(name: str | None) -> None:
    assert read_document(text_pdf(["Hello"]), name) == "Hello"


@pytest.mark.parametrize("name", ["CV.DOCX", "cv", None])
def test_a_docx_is_read_with_an_upper_case_or_missing_extension(name: str | None) -> None:
    assert read_document(docx(["Hello"]), name) == "Hello"


@pytest.mark.parametrize("name", ["cv.txt", "cv.doc", "cv.exe"])
def test_a_pdf_with_another_extension_is_refused(name: str) -> None:
    assert refusal(text_pdf(["Hello"]), name) == GENERIC


def test_nothing_comes_out_but_text() -> None:
    text = read_document(
        docx(["<b>not markup</b>".replace("<", "&lt;").replace(">", "&gt;")]), None
    )
    assert text == "<b>not markup</b>"  # escaped markup is text; real tags never survive
    stripped = read_document(docx(["a<w:footnoteReference/>b"]), None)
    assert stripped == "ab"


# ----------------------------------------------------------------------- other documents (S5c)

OTHER = "Upload a PDF, a Word (.docx), a .txt or a .md file."


def other(data: bytes, filename: str | None) -> str:
    return read_document(data, filename, text_files=True)


def refusal_of_other(data: bytes, filename: str | None) -> str:
    with pytest.raises(InvalidInput) as info:
        read_document(data, filename, text_files=True)
    return str(info.value)


@pytest.mark.parametrize(
    ("data", "name", "expected"),
    [
        (b"Talk notes\nline two", "notes.txt", "Talk notes\nline two"),
        (
            b"# Portfolio\n\nA **bold** claim",
            "portfolio.md",
            "# Portfolio\n\nA **bold** claim",
        ),
        (b"\xef\xbb\xbfWith a byte order mark", "bom.txt", "With a byte order mark"),
        ("Zoë wrote it ✓".encode(), "ZOE.TXT", "Zoë wrote it ✓"),
        (b"tab\there\r\nwindows lines", "win.md", "tab\there\r\nwindows lines"),
        (text_pdf(["A certificate"]), "cert.pdf", "A certificate"),
        (docx(["A letter"]), "letter.docx", "A letter"),
    ],
    ids=["txt", "md", "bom", "upper_case_name", "tab_and_crlf", "pdf", "docx"],
)
def test_each_type_of_other_document_is_read(data: bytes, name: str, expected: str) -> None:
    assert other(data, name) == expected


def test_a_text_file_is_not_a_résumé_type() -> None:
    assert refusal(b"plain words", "cv.txt") == GENERIC  # a résumé stays PDF or Word


@pytest.mark.parametrize(
    ("data", "name"),
    [
        (text_pdf(["x"]), "notes.txt"),  # a PDF with a text name
        (docx(["x"]), "notes.md"),  # a Word file with a text name
        (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR", "notes.txt"),  # an image with a text name
        (b"abc\x00def", "notes.txt"),  # a NUL byte
        (b"abc\x1b[31mred", "notes.md"),  # an escape control
        (b"\xff\xfe\x00\x00 text", "utf16.txt"),  # not UTF-8
        ("café".encode("latin-1"), "latin.txt"),  # not UTF-8
    ],
    ids=["pdf_named_txt", "docx_named_md", "png_named_txt", "nul", "escape", "utf16", "latin1"],
)
def test_binary_content_is_refused_whatever_the_file_is_called(data: bytes, name: str) -> None:
    assert refusal_of_other(data, name) != ""
    with pytest.raises(InvalidInput):
        other(data, name)


def test_text_in_a_file_named_as_a_pdf_or_with_no_type_is_refused() -> None:
    assert refusal_of_other(b"plain words", "notes.pdf") == OTHER
    assert refusal_of_other(b"plain words", None) == OTHER
    assert refusal_of_other(b"plain words", "notes.rtf") == OTHER


@pytest.mark.parametrize("data", [b"", b"   \n\t ", b"\xef\xbb\xbf"], ids=["empty", "blank", "bom"])
def test_an_empty_text_file_is_refused_in_plain_words(data: bytes) -> None:
    assert refusal_of_other(data, "empty.txt") == UNREADABLE


def test_a_scan_or_an_image_without_text_is_refused_without_ocr() -> None:
    assert refusal_of_other(blank_pdf(3), "scan.pdf") == UNREADABLE
    assert "scan" in UNREADABLE and "image" in UNREADABLE


def test_an_encrypted_pdf_is_refused_as_a_document_too() -> None:
    assert refusal_of_other(encrypted_pdf(), "locked.pdf") == UNREADABLE


def test_a_text_file_has_the_same_size_and_text_limits() -> None:
    assert refusal_of_other(b"a" * (MAX_UPLOAD_BYTES + 1), "big.txt") == TOO_BIG
    exactly = b"a" * MAX_UPLOAD_BYTES
    assert len(other(exactly, "big.txt")) == MAX_TEXT_CHARS
    assert len(other(b"word " * 100_000, "long.md")) == MAX_TEXT_CHARS
