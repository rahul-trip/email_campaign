"""Small résumé files built in code, so no binary fixture is kept: text PDFs and DOCX files."""

from __future__ import annotations

import io
import zipfile

from pypdf import PdfReader, PdfWriter

PAGE_WIDTH, PAGE_HEIGHT = 612, 792
WORD_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def _escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def text_pdf(pages: list[str]) -> bytes:
    """A PDF with one page per string; each page shows its string in Helvetica."""
    count = len(pages)
    kids = " ".join(f"{4 + 2 * i} 0 R" for i in range(count))
    objects: list[bytes] = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        f"<< /Type /Pages /Kids [{kids}] /Count {count} >>".encode(),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    for i, text in enumerate(pages):
        stream = f"BT /F1 12 Tf 72 720 Td ({_escape(text)}) Tj ET".encode()
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {PAGE_WIDTH} {PAGE_HEIGHT}] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {5 + 2 * i} 0 R >>".encode()
        )
        objects.append(f"<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"\nendstream")
    out = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode()
    out += (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n"
    ).encode()
    return bytes(out)


def blank_pdf(pages: int = 1) -> bytes:
    """A PDF whose pages have no text at all."""
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(PAGE_WIDTH, PAGE_HEIGHT)
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def encrypted_pdf() -> bytes:
    """A PDF that needs a password to open."""
    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(text_pdf(["Locked text"]))))
    writer.encrypt("a-password-nobody-has")
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def zip_of(parts: dict[str, bytes | str]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in parts.items():
            archive.writestr(name, data)
    return buffer.getvalue()


def docx(paragraphs: list[str]) -> bytes:
    """A Word file whose body holds one paragraph per string. Strings are XML text already
    (so ``&amp;`` stays as written)."""
    body = "".join(f"<w:p><w:r><w:t>{p}</w:t></w:r></w:p>" for p in paragraphs)
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        f'<w:document xmlns:w="{WORD_NS}"><w:body>{body}</w:body></w:document>'
    )
    return zip_of({"word/document.xml": xml})


def docx_with_xml(xml: str | bytes) -> bytes:
    """A zip holding ``word/document.xml`` exactly as given."""
    return zip_of({"word/document.xml": xml})


def with_declared_size(data: bytes, size: int) -> bytes:
    """A one-file zip whose headers claim the file inside is ``size`` bytes when unpacked,
    whatever its real size: both the central directory and the local header are rewritten."""
    out = bytearray(data)
    central, local = out.find(b"PK\x01\x02"), out.find(b"PK\x03\x04")
    assert central > 0 and local == 0
    out[central + 24 : central + 28] = size.to_bytes(4, "little")  # central: uncompressed size
    out[local + 22 : local + 26] = size.to_bytes(4, "little")  # local header: uncompressed size
    return bytes(out)


def docx_xml(text: str, *, pad_to: int | None = None) -> str:
    """A minimal Word body holding ``text`` as one paragraph, padded with spaces after the closing
    tag to exactly ``pad_to`` bytes (ASCII, so characters are bytes)."""
    xml = (
        f'<w:document xmlns:w="{WORD_NS}"><w:body><w:p><w:r><w:t>{text}</w:t></w:r></w:p>'
        "</w:body></w:document>"
    )
    if pad_to is not None:
        assert len(xml) <= pad_to
        xml += " " * (pad_to - len(xml))
    return xml


def pdf_with_links(text: str, urls: list[str]) -> bytes:
    """A text PDF whose first page carries one link annotation (a URI action) per address."""
    from pypdf.annotations import Link

    reader = PdfReader(io.BytesIO(text_pdf([text])))
    writer = PdfWriter()
    writer.append(reader)
    for i, url in enumerate(urls):
        writer.add_annotation(0, Link(rect=(72, 700 - 20 * i, 200, 715 - 20 * i), url=url))
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def docx_with_links(paragraphs: list[str], urls: list[str]) -> bytes:
    """A Word file with one external hyperlink relationship per address."""
    rels = "".join(
        f'<Relationship Id="rId{i + 10}" Type="http://schemas.openxmlformats.org/officeDocument/'
        f'2006/relationships/hyperlink" Target="{url}" TargetMode="External"/>'
        for i, url in enumerate(urls)
    )
    body = "".join(f"<w:p><w:r><w:t>{p}</w:t></w:r></w:p>" for p in paragraphs)
    return zip_of(
        {
            "word/document.xml": '<?xml version="1.0" encoding="UTF-8"?>'
            f'<w:document xmlns:w="{WORD_NS}"><w:body>{body}</w:body></w:document>',
            "word/_rels/document.xml.rels": '<?xml version="1.0" encoding="UTF-8"?>'
            f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            f"{rels}</Relationships>",
        }
    )
