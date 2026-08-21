import hashlib
import io
import re
import zipfile
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree

MAX_FILE_BYTES = 10 * 1024 * 1024
MAX_TEXT_CHARS = 120_000
MAX_PDF_PAGES = 60
MAX_DOCX_EXPANDED_BYTES = 30 * 1024 * 1024


class ResumeParseError(ValueError):
    pass


@dataclass(frozen=True)
class ParsedResume:
    text: str
    sha256: str
    file_type: str
    page_count: int | None = None


def _read_source(source):
    if isinstance(source, (bytes, bytearray)):
        data = bytes(source)
    elif isinstance(source, (str, Path)):
        data = Path(source).read_bytes()
    else:
        data = source.read()
    if not isinstance(data, bytes):
        data = bytes(data)
    if not data:
        raise ResumeParseError("Resume file is empty.")
    if len(data) > MAX_FILE_BYTES:
        raise ResumeParseError("Resume exceeds the 10 MB limit.")
    return data


def _clean_text(text):
    text = (text or "").replace("\x00", "")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if len(text) > MAX_TEXT_CHARS:
        text = text[:MAX_TEXT_CHARS]
    if len(text) < 20:
        raise ResumeParseError(
            "The resume contains too little selectable text; OCR may be required."
        )
    return text


def _extract_pdf(data):
    try:
        import pymupdf
    except ImportError as exc:
        raise ResumeParseError("PyMuPDF is required for PDF resumes.") from exc

    try:
        document = pymupdf.open(stream=data, filetype="pdf")
    except Exception as exc:
        raise ResumeParseError("The PDF cannot be opened.") from exc
    try:
        if document.is_encrypted:
            raise ResumeParseError("Password-protected PDFs are not supported.")
        if document.page_count > MAX_PDF_PAGES:
            raise ResumeParseError("The PDF exceeds the 60-page limit.")
        text = "\n".join(page.get_text("text") for page in document)
        return _clean_text(text), document.page_count
    finally:
        document.close()


def _extract_docx(data):
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise ResumeParseError("The DOCX archive is invalid.") from exc
    with archive:
        members = archive.infolist()
        expanded = sum(member.file_size for member in members)
        if expanded > MAX_DOCX_EXPANDED_BYTES or len(members) > 2_000:
            raise ResumeParseError("The DOCX archive expands beyond safe limits.")
        paths = [
            name
            for name in archive.namelist()
            if name == "word/document.xml"
            or re.fullmatch(r"word/(?:header|footer)\d+\.xml", name)
        ]
        if "word/document.xml" not in paths:
            raise ResumeParseError("The DOCX does not contain a document body.")
        pieces = []
        for path in paths:
            try:
                root = ElementTree.fromstring(archive.read(path))
            except ElementTree.ParseError as exc:
                raise ResumeParseError("The DOCX XML is invalid.") from exc
            for paragraph in root.iter(
                "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}p"
            ):
                line = "".join(
                    node.text or ""
                    for node in paragraph.iter(
                        "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t"
                    )
                )
                if line.strip():
                    pieces.append(line)
    return _clean_text("\n".join(pieces))


def parse_resume(source, filename=None):
    data = _read_source(source)
    suffix = Path(filename or getattr(source, "name", "")).suffix.lower()
    digest = hashlib.sha256(data).hexdigest()
    if suffix == ".pdf" or data.startswith(b"%PDF"):
        text, pages = _extract_pdf(data)
        return ParsedResume(text=text, sha256=digest, file_type="pdf", page_count=pages)
    if suffix == ".docx" or data.startswith(b"PK\x03\x04"):
        return ParsedResume(text=_extract_docx(data), sha256=digest, file_type="docx")
    if suffix == ".txt":
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = data.decode("gb18030", errors="replace")
        return ParsedResume(text=_clean_text(text), sha256=digest, file_type="txt")
    raise ResumeParseError("Only PDF, DOCX, and TXT resumes are supported.")
