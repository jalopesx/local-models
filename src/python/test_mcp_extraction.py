"""mcp-server: text extraction by format (with OCR) and chunking."""

import io
import shutil
import unittest

import mcp_test_support  # noqa: F401  (puts mcp-server on the path)
from mcp_server.chunking import CHARS_PER_TOKEN, chunk_blocks
from mcp_server.extraction import Block, ExtractionError, Extractor, UnsupportedFormat, detect_format

FORMATS = ("pdf", "docx", "txt", "md", "html")
PT = "O subsídio mensal de teletrabalho é de 35 euros, pago com o vencimento."
EN = "The supplier audit is performed every year by the quality department."


def text_pdf(pages):
    import pymupdf
    document = pymupdf.open()
    for text in pages:
        page = document.new_page(width=595, height=842)
        page.insert_textbox(pymupdf.Rect(50, 50, 545, 800), text, fontsize=12, fontname="helv")
    return document.tobytes()


def scanned_pdf(text):
    """A PDF page that is only an image of the text (no text layer), like a scan."""
    import pymupdf
    source = pymupdf.open(stream=text_pdf([text]), filetype="pdf")
    png = source[0].get_pixmap(dpi=200, colorspace=pymupdf.csGRAY).tobytes("png")
    scanned = pymupdf.open()
    page = scanned.new_page(width=595, height=842)
    page.insert_image(page.rect, stream=png)
    return scanned.tobytes()


def docx_bytes():
    import docx
    document = docx.Document()
    document.add_heading("Remote work", level=1)
    document.add_paragraph(EN)
    table = document.add_table(rows=1, cols=2)
    table.rows[0].cells[0].text = "Allowance"
    table.rows[0].cells[1].text = "35 EUR"
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def interleaved_docx_bytes():
    import docx
    document = docx.Document()
    document.add_heading("Remote work", level=1)
    table = document.add_table(rows=1, cols=2)
    table.rows[0].cells[0].text = "Allowance"
    table.rows[0].cells[1].text = "35 EUR"
    document.add_heading("Travel", level=1)
    document.add_paragraph("Flights need approval.")
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


class ExtractionTest(unittest.TestCase):

    def setUp(self):
        self.extractor = Extractor(ocr_workers=2)

    def test_pdf_text_layer_keeps_pages(self):
        blocks = self.extractor.extract("pdf", text_pdf([PT, EN]))
        self.assertEqual([1, 2], [b.page for b in blocks])
        self.assertIn("teletrabalho", blocks[0].text)
        self.assertIn("supplier audit", blocks[1].text)

    @unittest.skipIf(shutil.which("tesseract") is None, "tesseract is not installed")
    def test_scanned_pdf_page_is_read_with_ocr_in_portuguese(self):
        blocks = self.extractor.extract("pdf", scanned_pdf(PT + "\n\n" + EN))
        self.assertEqual(1, blocks[0].page)
        text = blocks[0].text.lower()
        for word in ("subsídio", "teletrabalho", "vencimento", "supplier", "quality"):
            self.assertIn(word, text)

    def test_docx_headings_become_sections_and_tables_are_read(self):
        blocks = self.extractor.extract("docx", docx_bytes())
        self.assertEqual("Remote work", blocks[1].section)
        self.assertIn(EN, blocks[1].text)
        self.assertIn("Allowance | 35 EUR", [b.text for b in blocks])

    def test_docx_tables_keep_their_document_order_and_section(self):
        blocks = self.extractor.extract("docx", interleaved_docx_bytes())
        self.assertEqual(["Remote work", "Allowance | 35 EUR", "Travel", "Flights need approval."], [block.text for block in blocks])
        self.assertEqual(["Remote work", "Remote work", "Travel", "Travel"], [block.section for block in blocks])

    def test_html_without_scripts_and_styles(self):
        html = ("<html><head><style>p{color:red}</style><script>alert('x')</script></head><body>"
                "<h2>Audits</h2><p>" + EN + "</p><ul><li>Major findings</li></ul></body></html>").encode()
        blocks = self.extractor.extract("html", html)
        joined = " ".join(b.text for b in blocks)
        self.assertNotIn("alert", joined)
        self.assertNotIn("color", joined)
        self.assertEqual("Audits", blocks[1].section)
        self.assertIn("Major findings", joined)

    def test_markdown_sections_and_text_encodings(self):
        blocks = self.extractor.extract("md", "# Title\n\nIntro.\n\n## Allowance\n\n35 EUR per month.\n".encode())
        self.assertEqual(["Title", "Title", "Allowance", "Allowance"], [b.section for b in blocks])
        self.assertEqual("Opção", self.extractor.extract("txt", "Opção".encode("cp1252"))[0].text)
        self.assertEqual("Opção", self.extractor.extract("txt", "﻿Opção".encode("utf-8"))[0].text)

    def test_document_without_text_is_an_error(self):
        with self.assertRaises(ExtractionError):
            self.extractor.extract("txt", b"  \n\n ")
        with self.assertRaises(ExtractionError):
            self.extractor.extract("pdf", b"%PDF-1.7 broken")

    def test_format_detection(self):
        self.assertEqual("pdf", detect_format("A.PDF", b"%PDF-1.7", FORMATS))
        self.assertEqual("html", detect_format("page.htm", b"<html>", FORMATS))
        self.assertEqual("md", detect_format("notes.markdown", b"# x", FORMATS))
        for name, data in (("x.exe", b"MZ"), ("x.pdf", b"PK\x03\x04"), ("x.docx", b"%PDF"), ("x.txt", b"a\x00b"), ("noextension", b"x")):
            with self.subTest(name):
                with self.assertRaises(UnsupportedFormat):
                    detect_format(name, data, FORMATS)
        with self.assertRaises(UnsupportedFormat):
            detect_format("x.md", b"# x", ("pdf",))


class ChunkingTest(unittest.TestCase):

    def test_short_blocks_of_one_page_make_one_chunk(self):
        chunks = chunk_blocks([Block("First.", page=1), Block("Second.", page=1)], size_tokens=100)
        self.assertEqual(1, len(chunks))
        self.assertEqual("First.\n\nSecond.", chunks[0].text)
        self.assertEqual((0, 1), (chunks[0].index, chunks[0].page))

    def test_long_text_is_split_with_overlap_and_size_limit(self):
        sentences = " ".join("Sentence number {} talks about audits and findings.".format(i) for i in range(200))
        chunks = chunk_blocks([Block(sentences, page=3, section="Audits")], size_tokens=100, overlap_tokens=20)
        self.assertGreater(len(chunks), 5)
        for previous, chunk in zip(chunks, chunks[1:]):
            self.assertLessEqual(len(chunk.text), 100 * CHARS_PER_TOKEN)
            self.assertTrue(chunk.text.startswith(previous.text[-20 * CHARS_PER_TOKEN:].split(" ", 1)[1][:20]), "no overlap")
            self.assertEqual((3, "Audits"), (chunk.page, chunk.section))
        self.assertEqual(list(range(len(chunks))), [c.index for c in chunks])
        self.assertIn("Sentence number 199", chunks[-1].text)

    def test_a_new_page_or_section_starts_a_new_chunk(self):
        chunks = chunk_blocks([Block("Page one.", page=1), Block("Page two.", page=2), Block("Intro.", section="A"), Block("Rules.", section="B")], size_tokens=100)
        self.assertEqual(["Page one.", "Page two.", "Intro.", "Rules."], [c.text for c in chunks])
        self.assertEqual([1, 2, None, None], [c.page for c in chunks])

    def test_words_longer_than_a_chunk_are_cut(self):
        chunks = chunk_blocks([Block("x" * 1000)], size_tokens=50, overlap_tokens=0)
        self.assertTrue(all(len(c.text) <= 200 for c in chunks))
        self.assertEqual(1000, sum(len(c.text) for c in chunks))


if __name__ == "__main__":
    unittest.main()
