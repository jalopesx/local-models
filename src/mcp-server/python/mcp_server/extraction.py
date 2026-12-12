"""Text extraction from uploaded documents: PDF (OCR for pages without a text layer), DOCX, HTML, TXT, MD."""

import io
import os
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

CONTENT_TYPES = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "txt": "text/plain",
    "md": "text/markdown",
    "html": "text/html",
}
EXTENSIONS = {".pdf": "pdf", ".docx": "docx", ".txt": "txt", ".md": "md", ".markdown": "md", ".html": "html", ".htm": "html"}


@dataclass
class Block:
    """A piece of text with its location: page (PDF) and/or section (heading)."""
    text: str
    page: int = None
    section: str = None


class UnsupportedFormat(Exception):
    pass


class ExtractionError(Exception):
    pass


def detect_format(file_name, data, allowed):
    """Format from the extension, checked against the file content."""
    fmt = EXTENSIONS.get(os.path.splitext(file_name or "")[1].lower())
    if fmt is None or fmt not in allowed:
        raise UnsupportedFormat("unsupported format: accepted formats are " + ", ".join(f.upper() for f in allowed))
    if fmt == "pdf" and not data.startswith(b"%PDF"):
        raise UnsupportedFormat("the file is not a PDF document")
    if fmt == "docx" and not data.startswith(b"PK"):
        raise UnsupportedFormat("the file is not a DOCX document")
    if fmt in ("txt", "md", "html") and b"\x00" in data[:4096]:
        raise UnsupportedFormat("the file is not a text file")
    return fmt


def decode_text(data):
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


class Extractor:

    def __init__(self, ocr_languages="por+eng", ocr_dpi=300, ocr_workers=2, min_text_chars=20):
        self._languages = ocr_languages
        self._dpi = ocr_dpi
        self._workers = max(1, ocr_workers)
        self._min_text_chars = min_text_chars

    @classmethod
    def from_config(cls, config):
        return cls(config.get("ocr.languages", "por+eng"), int(config.get("ocr.dpi", 300)), int(config.get("ocr.workers", 2)),
                   int(config.get("ocr.min-text-chars", 20)))

    def extract(self, fmt, data):
        blocks = {"pdf": self._pdf, "docx": self._docx, "html": self._html, "md": self._markdown, "txt": self._text}[fmt](data)
        blocks = [b for b in blocks if b.text.strip()]
        if not blocks:
            raise ExtractionError("no text found in the document")
        return blocks

    # --- PDF -------------------------------------------------------------------------------------

    def _pdf(self, data):
        import pymupdf
        try:
            document = pymupdf.open(stream=data, filetype="pdf")
        except Exception as error:
            raise ExtractionError("the PDF document cannot be opened: " + str(error))
        with document:
            if document.needs_pass:
                raise ExtractionError("the PDF document is protected by a password")
            texts, scans = {}, {}
            for index, page in enumerate(document):
                text = page.get_text("text")
                if len(text.strip()) >= self._min_text_chars or not page.get_images():
                    texts[index + 1] = text
                else:
                    # Page without a text layer: rendered here (PyMuPDF is not thread-safe), read by Tesseract in parallel.
                    scans[index + 1] = page.get_pixmap(dpi=self._dpi, colorspace=pymupdf.csGRAY).tobytes("png")
        if scans:
            with ThreadPoolExecutor(self._workers) as pool:
                for number, text in zip(scans, pool.map(self.ocr, scans.values())):
                    texts[number] = text
        return [Block(_clean(texts[number]), page=number) for number in sorted(texts)]

    def ocr(self, png):
        """Tesseract on one page image. One thread per process: the pool provides the parallelism (spike S4)."""
        env = dict(os.environ, OMP_THREAD_LIMIT="1")
        try:
            result = subprocess.run(["tesseract", "stdin", "stdout", "-l", self._languages, "--psm", "3"], input=png,
                                    capture_output=True, env=env, timeout=300, check=False)
        except FileNotFoundError:
            raise ExtractionError("OCR is not available: tesseract is not installed")
        except subprocess.TimeoutExpired:
            raise ExtractionError("OCR took too long on a page")
        if result.returncode != 0:
            raise ExtractionError("OCR failed: " + result.stderr.decode("utf-8", errors="replace").strip()[-300:])
        return result.stdout.decode("utf-8", errors="replace")

    # --- DOCX ------------------------------------------------------------------------------------

    def _docx(self, data):
        import docx
        from docx.table import Table
        from docx.text.paragraph import Paragraph
        try:
            document = docx.Document(io.BytesIO(data))
        except Exception as error:
            raise ExtractionError("the DOCX document cannot be opened: " + str(error))
        blocks, section = [], None
        for element in document.iter_inner_content():
            if isinstance(element, Paragraph):
                text = element.text.strip()
                if not text:
                    continue
                style = (element.style.name if element.style is not None else "") or ""
                if style.lower().startswith(("heading", "title")):
                    section = text
                blocks.append(Block(text, section=section))
            elif isinstance(element, Table):
                for row in element.rows:
                    cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                    if cells:
                        blocks.append(Block(" | ".join(cells), section=section))
        return blocks

    # --- HTML, Markdown, text --------------------------------------------------------------------

    def _html(self, data):
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(decode_text(data), "html.parser")
        for tag in soup(["script", "style", "noscript", "template", "svg"]):
            tag.decompose()
        blocks, section = [], None
        for element in soup.find_all(["h1", "h2", "h3", "h4", "h5", "h6", "p", "li", "pre", "td", "th", "blockquote", "dt", "dd"]):
            if element.find(["p", "li", "td", "th"]):
                continue  # the inner elements are read on their own
            text = _clean(element.get_text(" "))
            if not text:
                continue
            if element.name in ("h1", "h2", "h3", "h4", "h5", "h6"):
                section = text
            blocks.append(Block(text, section=section))
        if not blocks and soup.body is not None:
            blocks.append(Block(_clean(soup.body.get_text("\n"))))
        return blocks

    def _markdown(self, data):
        blocks, section = [], None
        for paragraph in re.split(r"\n\s*\n", decode_text(data)):
            text = paragraph.strip()
            if not text:
                continue
            heading = re.match(r"^#{1,6}\s+(.*)", text)
            if heading:
                section = heading.group(1).strip().rstrip("#").strip()
            blocks.append(Block(text, section=section))
        return blocks

    def _text(self, data):
        return [Block(p.strip()) for p in re.split(r"\n\s*\n", decode_text(data)) if p.strip()]


def _clean(text):
    text = text.replace("\r", "")
    text = re.sub(r"[ \t ]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()
