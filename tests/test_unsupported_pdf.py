"""Fictional PDFs must not silently become CSV rows even if renamed."""
import unittest

from backend.analysis import parse


def pdf(content, image=False):
    # Small, valid PDF with an explicit xref; no third-party file or extraction.
    resources = (b"/XObject << /Im0 5 0 R >>" if image else
                 b"/Font << /F1 << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> >>")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] /Resources << " + resources + b" >> /Contents 4 0 R >>",
        b"<< /Length %d >>\nstream\n" % len(content) + content + b"\nendstream",
    ]
    if image:
        objects.append(b"<< /Type /XObject /Subtype /Image /Width 1 /Height 1 /ColorSpace /DeviceGray /BitsPerComponent 8 /Filter /ASCIIHexDecode /Length 3 >>\nstream\n00>\nendstream")
    raw = b"%PDF-1.4\n"
    offsets = []
    for i, obj in enumerate(objects, 1):
        offsets.append(len(raw))
        raw += b"%d 0 obj\n" % i + obj + b"\nendobj\n"
    xref = len(raw)
    raw += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    raw += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    return raw + b"trailer\n<< /Root 1 0 R /Size %d >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref)


class UnsupportedPDF(unittest.TestCase):
    def test_text_pdf_renamed_csv(self):
        with self.assertRaisesRegex(ValueError, "PDF import is not supported"):
            parse(pdf(b"BT /F1 12 Tf 10 100 Td (Units 42) Tj ET"))

    def test_image_pdf_renamed_csv(self):
        with self.assertRaisesRegex(ValueError, "PDF import is not supported"):
            parse(pdf(b"q 10 0 0 10 0 0 cm /Im0 Do Q", image=True))

    def test_pdf_header_with_bom(self):
        with self.assertRaisesRegex(ValueError, "PDF import is not supported"):
            parse(b"\xef\xbb\xbf" + pdf(b"BT /F1 12 Tf (No table) Tj ET"))

    def test_real_csv_is_not_rejected_by_value(self):
        data = parse(b"Format,Count\n%PDF-1.4,2\nCSV,3\n")
        self.assertEqual(data.preview()["rows"][0], ["%PDF-1.4", "2"])
        self.assertEqual(data.analyze("Total Count")["points"][0]["value"], 5)


if __name__ == "__main__":
    unittest.main()
