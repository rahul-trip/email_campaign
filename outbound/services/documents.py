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
from dataclasses import dataclass
from pathlib import PurePath
from urllib.parse import urlsplit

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


MAX_LINKS = 30
MAX_LINK_CHARS = 300
_REL_HYPERLINK = re.compile(rb"<Relationship\b[^>]*>")
_ATTR_TARGET = re.compile(rb'\bTarget="([^"]*)"')
_ATTR_MODE = re.compile(rb'\bTargetMode="External"')
_ATTR_TYPE = re.compile(rb'\bType="[^"]*/hyperlink"')


@dataclass(frozen=True)
class DocumentRead:
    text: str
    links: tuple[str, ...] = ()  # distinct http(s) addresses found in the file, never fetched


def clean_links(candidates: list[str]) -> tuple[str, ...]:
    """At most ``MAX_LINKS`` distinct http(s) addresses of at most ``MAX_LINK_CHARS`` characters.
    ``javascript:``, ``mailto:`` and every other scheme are dropped; the file is hostile."""
    seen: dict[str, None] = {}
    for raw in candidates:
        value = html.unescape(raw).strip()
        if not value or len(value) > MAX_LINK_CHARS or _BINARY.search(value) or " " in value:
            continue
        try:
            parts = urlsplit(value)
        except ValueError:
            continue
        if parts.scheme.lower() not in ("http", "https") or not parts.hostname:
            continue
        seen.setdefault(value)
        if len(seen) >= MAX_LINKS:
            break
    return tuple(seen)


def read_document(data: bytes, filename: str | None, *, text_files: bool = False) -> str:
    """The text of a PDF or DOCX (and, with ``text_files``, a TXT or MD file), at most
    ``MAX_TEXT_CHARS`` characters.

    Raises ``InvalidInput`` for a file too large, of another type, encrypted, unreadable, or
    without text."""
    return read_document_with_links(data, filename, text_files=text_files).text


def read_document_with_links(
    data: bytes, filename: str | None, *, text_files: bool = False
) -> DocumentRead:
    """``read_document`` and the web links the file holds (a PDF's link annotations, a DOCX's
    hyperlinks). A link is only ever listed, never fetched."""
    if len(data) > MAX_UPLOAD_BYTES:
        raise InvalidInput("The file is larger than 5 MB.")
    suffix = PurePath(filename or "").suffix.lower()
    links: list[str] = []
    if data.startswith(b"%PDF-") and suffix in ("", ".pdf"):
        text = _pdf_text(data, links)
    elif data.startswith(b"PK") and suffix in ("", ".docx"):
        text = _docx_text(data, links)
    elif text_files and suffix in (".txt", ".md"):
        text = _plain_text(data)
    else:
        raise InvalidInput(NOT_A_DOCUMENT_OR_TEXT if text_files else NOT_A_DOCUMENT)
    text = text.strip()
    if not text:
        raise InvalidInput(UNREADABLE)
    return DocumentRead(text[:MAX_TEXT_CHARS], clean_links(links))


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


def _pdf_text(data: bytes, links: list[str] | None = None) -> str:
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
            if links is not None:
                links.extend(_page_links(page))
            parts.append(part)
            size += len(part)
            if size > MAX_TEXT_CHARS:
                break
        return "\n".join(parts)
    except InvalidInput:
        raise
    except Exception:  # noqa: BLE001 - a damaged or hostile file can fail in any way
        raise InvalidInput(UNREADABLE) from None


def _page_links(page: object) -> list[str]:
    """URI actions of a page's link annotations. A page with a damaged annotation gives none."""
    found: list[str] = []
    try:
        for ref in page.get("/Annots") or []:  # type: ignore[attr-defined]
            action = ref.get_object().get("/A")
            if action is None:
                continue
            action = action.get_object()
            uri = action.get("/URI")
            if uri:
                found.append(str(uri))
    except Exception:  # noqa: BLE001 - links are a bonus; never fail the read for them
        return found
    return found


def _docx_links(archive: zipfile.ZipFile) -> list[str]:
    """External hyperlinks from word/_rels/document.xml.rels (size-capped, no DOCTYPE)."""
    try:
        info = archive.getinfo("word/_rels/document.xml.rels")
        if info.file_size > MAX_XML_BYTES:
            return []
        with archive.open(info) as part:
            xml = part.read(MAX_XML_BYTES)
    except Exception:  # noqa: BLE001 - no relationships part
        return []
    if _DOCTYPE.search(xml):
        return []
    found: list[str] = []
    for tag in _REL_HYPERLINK.findall(xml):
        if _ATTR_TYPE.search(tag) and _ATTR_MODE.search(tag):
            target = _ATTR_TARGET.search(tag)
            if target:
                found.append(target.group(1).decode("utf-8", errors="replace"))
    return found


def _docx_text(data: bytes, links: list[str] | None = None) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            info = archive.getinfo("word/document.xml")
            if links is not None:
                links.extend(_docx_links(archive))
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
