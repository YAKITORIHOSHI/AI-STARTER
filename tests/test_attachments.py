from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from zipfile import ZipFile

from attachments import PdfReader, read_document


def example_pdf():
    stream = b"BT /F1 12 Tf 25 120 Td (Calibration Sheet P-73) Tj ET\n"
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 240 160] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"endstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    pdf = bytearray(b"%PDF-1.4\n")
    offsets = []
    for index, value in enumerate(objects, 1):
        offsets.append(len(pdf))
        pdf.extend(b"%d 0 obj\n" % index + value + b"\nendobj\n")
    xref = len(pdf)
    pdf.extend(b"xref\n0 6\n0000000000 65535 f \n")
    for offset in offsets:
        pdf.extend(b"%010d 00000 n \n" % offset)
    pdf.extend(b"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % xref)
    return bytes(pdf)


class AttachmentTest(unittest.TestCase):
    def test_text_word_and_binary_files(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            text = root / "board.ino"
            text.write_text("const int pin = 47;", encoding="utf-16")
            doc = root / "notes.docx"
            with ZipFile(doc, "w") as archive:
                archive.writestr("word/document.xml", """
                    <w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
                      <w:body><w:p><w:r><w:t>Board K-28</w:t></w:r></w:p></w:body>
                    </w:document>
                """)
            binary = root / "firmware.bin"
            binary.write_bytes(b"\x00\xff\x00")
            self.assertIn("pin = 47", read_document(text, Event()))
            self.assertEqual(read_document(doc, Event()), "Board K-28")
            with self.assertRaisesRegex(ValueError, "Choose an image"):
                read_document(binary, Event())

    @unittest.skipIf(PdfReader is None, "pypdf is unavailable")
    def test_reads_pdf_text_with_page_number(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "calibration.pdf"
            path.write_bytes(example_pdf())
            self.assertEqual(read_document(path, Event()), "Page 1\nCalibration Sheet P-73")
