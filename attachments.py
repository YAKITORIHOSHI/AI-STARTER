"""Read supported local documents as text for the chat model."""

import codecs
from pathlib import Path
from xml.etree import ElementTree
from zipfile import BadZipFile, ZipFile

try:
    from pypdf import PdfReader
    from pypdf.errors import PyPdfError
except ModuleNotFoundError:
    PdfReader = None


MAX_ATTACHMENTS = 8
MAX_BYTES = 24 * 1024 * 1024
MAX_CHARS = 80_000
IMAGE_SUFFIXES = frozenset({".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff"})
WORD_NAMESPACE = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}


def pdf_text(path, cancel):
    if PdfReader is None:
        raise ValueError("PDF support requires pypdf. Install the app requirements to enable it.")
    pages = []
    length = 0
    try:
        with path.open("rb") as source, PdfReader(source) as pdf:
            if pdf.is_encrypted:
                raise ValueError("Use an unlocked PDF.")
            for index, page in enumerate(pdf.pages, 1):
                if cancel.is_set():
                    raise InterruptedError
                if index > 40 or length >= MAX_CHARS:
                    break
                contents = page.get_contents()
                if contents is not None and len(contents.get_data()) > 4 * 1024 * 1024:
                    raise ValueError(f"Page {index} is too complex to extract. Split the PDF or attach a screenshot.")
                text = page.extract_text().strip()
                if text:
                    pages.append(f"Page {index}\n{text}")
                    length += len(text)
    except PyPdfError as error:
        raise ValueError("Could not read the PDF.") from error
    if not pages:
        raise ValueError("This PDF has no extractable text. Attach a screenshot of the page.")
    return "\n\n".join(pages)[:MAX_CHARS]


def docx_text(path):
    try:
        with ZipFile(path) as archive:
            document = archive.getinfo("word/document.xml")
            if document.file_size > 5 * 1024 * 1024:
                raise ValueError("The Word document's text is too large.")
            data = archive.read(document)
        if b"<!DOCTYPE" in data:
            raise ValueError("This Word document uses an unsupported XML declaration.")
        element = ElementTree.fromstring(data)
    except (BadZipFile, KeyError, ElementTree.ParseError) as error:
        raise ValueError("Could not read the Word document.") from error
    paragraphs = (
        "".join(node.text or "" for node in paragraph.iterfind(".//w:t", WORD_NAMESPACE))
        for paragraph in element.iterfind(".//w:p", WORD_NAMESPACE)
    )
    return "\n".join(paragraphs)[:MAX_CHARS]


def read_document(path: Path, cancel):
    if path.stat().st_size > MAX_BYTES:
        raise ValueError("Choose a document no larger than 24 MiB.")
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        text = pdf_text(path, cancel)
    elif suffix == ".docx":
        text = docx_text(path)
    else:
        with path.open("rb") as source:
            raw = source.read(4 * MAX_CHARS)
        if raw.startswith((codecs.BOM_UTF32_LE, codecs.BOM_UTF32_BE)):
            encoding = "utf-32"
        elif raw.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
            encoding = "utf-16"
        else:
            encoding = "utf-8-sig"
        try:
            text = codecs.getincrementaldecoder(encoding)().decode(raw, final=len(raw) < 4 * MAX_CHARS)[:MAX_CHARS]
        except UnicodeError as error:
            raise ValueError("Choose an image, text file, PDF, or DOCX.") from error
        if any(ord(char) < 32 and char not in "\t\n\r\f" for char in text):
            raise ValueError("Choose an image, text file, PDF, or DOCX.")
    if not text.strip():
        raise ValueError("This file does not contain readable text.")
    return text
