"""Text out of an uploaded résumé, LinkedIn export or other document (PDF, DOCX, and for other
documents TXT or MD).

An upload is hostile until read: it is size-capped, its content signature is checked (not only
its extension), a PDF may have few pages, a DOCX's text part may not unpack beyond a limit, and
a text part with a DOCTYPE is refused (no entity tricks). Only text comes out. The bytes are
never stored or logged, and a failure says nothing about why beyond the message below.

A TXT or MD file must be UTF-8 (a byte-order mark is allowed) with no control characters other
than tab, new line and carriage return: binary content is refused whatever the file is called.
There is no OCR: a scan or an image has no text and is refused.
"""

from __future__ import annotations

import html
import io
import re
import zipfile
from pathlib import PurePath

from outbound.domain.errors import InvalidInput

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_PDF_PAGES = 30
MAX_XML_BYTES = 10 * 1024 * 1024  # the DECOMPRESSED size of word/document.xml
MAX_TEXT_CHARS = 60_000
UNREADABLE = (
    "We could not read text in this file. A scan or an image has no text we can read: save it "
    "as a text PDF and try again."
)
NOT_A_DOCUMENT = "Upload a PDF or a Word (.docx) file."
NOT_A_DOCUMENT_OR_TEXT = "Upload a PDF, a Word (.docx), a .txt or a .md file."
# What a file that is not text starts with, though some of it may look like text to a decoder.
_SIGNATURES = (b"%PDF-", b"PK\x03\x04", b"PK\x05\x06", b"\xd0\xcf\x11\xe0", b"{\\rtf", b"%!PS")
_BINARY = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_DOCTYPE = re.compile(rb"<!\s*DOCTYPE", re.IGNORECASE)
_BREAKS = re.compile(r"</w:p>|<w:br\s*/?>|<w:cr\s*/?>")
_TABS = re.compile(r"<w:tab\s*/?>")
_TAGS = re.compile(r"<[^<>]+>")  # no "<" inside, so an unclosed "<" is not rescanned


def read_document(data: bytes, filename: str | None, *, text_files: bool = False) -> str:
    """The text of a PDF or DOCX (and, with ``text_files``, a TXT or MD file), at most
    ``MAX_TEXT_CHARS`` characters.

    Raises ``InvalidInput`` for a file too large, of another type, encrypted, unreadable, or
    without text."""
    if len(data) > MAX_UPLOAD_BYTES:
        raise InvalidInput("The file is larger than 5 MB.")
    suffix = PurePath(filename or "").suffix.lower()
    if data.startswith(b"%PDF-") and suffix in ("", ".pdf"):
        text = _pdf_text(data)
    elif data.startswith(b"PK") and suffix in ("", ".docx"):
        text = _docx_text(data)
    elif text_files and suffix in (".txt", ".md"):
        text = _plain_text(data)
    else:
        raise InvalidInput(NOT_A_DOCUMENT_OR_TEXT if text_files else NOT_A_DOCUMENT)
    text = text.strip()
    if not text:
        raise InvalidInput(UNREADABLE)
    return text[:MAX_TEXT_CHARS]


def _plain_text(data: bytes) -> str:
    """UTF-8 text. Anything else, or any binary control character, is not a text file."""
    if data.startswith(_SIGNATURES):
        raise InvalidInput("This file is not text: it holds binary content.")
    try:
        text = data.decode("utf-8-sig")  # strict: a byte that is not UTF-8 is an error
    except UnicodeDecodeError:
        raise InvalidInput(
            "This is not a UTF-8 text file. Save it as UTF-8 and try again."
        ) from None
    if _BINARY.search(text):
        raise InvalidInput("This file is not text: it holds binary content.")
    return text


def _pdf_text(data: bytes) -> str:
    from pypdf import PdfReader

    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise InvalidInput(UNREADABLE)
        if len(reader.pages) > MAX_PDF_PAGES:
            raise InvalidInput(f"The PDF has more than {MAX_PDF_PAGES} pages.")
        parts: list[str] = []
        size = 0
        for page in reader.pages:
            part = page.extract_text() or ""
            parts.append(part)
            size += len(part)
            if size > MAX_TEXT_CHARS:
                break
        return "\n".join(parts)
    except InvalidInput:
        raise
    except Exception:  # noqa: BLE001 - a damaged or hostile file can fail in any way
        raise InvalidInput(UNREADABLE) from None


def _docx_text(data: bytes) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            info = archive.getinfo("word/document.xml")
            if info.file_size > MAX_XML_BYTES:
                raise InvalidInput(UNREADABLE)
            with archive.open(info) as part:
                xml = part.read(MAX_XML_BYTES)  # zipfile stops at the declared size, checked above
    except InvalidInput:
        raise
    except Exception:  # noqa: BLE001 - not a zip, a missing part, a damaged archive
        raise InvalidInput(UNREADABLE) from None
    if _DOCTYPE.search(xml):
        raise InvalidInput(UNREADABLE)
    text = xml.decode("utf-8", errors="replace")
    text = _TABS.sub("\t", _BREAKS.sub("\n", text))
    return html.unescape(_TAGS.sub("", text))
