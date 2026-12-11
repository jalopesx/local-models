"""Spike S4: Tesseract OCR (por+eng) quality and time on scanned PDF pages.

Builds a 40-page "scanned" PDF (text rendered, rasterised at 200 dpi, slightly rotated, image-only),
then runs Tesseract on every page (sequential and 4 in parallel) and compares the text with the original.
Throwaway code.
"""

import difflib
import os
import io
import random
import subprocess
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import multiprocessing

import pymupdf as fitz
from PIL import Image, ImageFilter

PT = ("O subsídio mensal de teletrabalho é de 35 euros, pago com o vencimento aos colaboradores que trabalhem "
      "remotamente pelo menos oito dias por mês. A calibração dos equipamentos de medição é feita anualmente, "
      "de acordo com o procedimento QP-07, e os registos são guardados durante cinco anos.")
EN = ("The supplier audit is performed every year by the quality department. Findings are classified as major or "
      "minor, and corrective actions must be closed within ninety days. Training records are kept for each employee.")
PAGES = 40


def make_scanned_pdf(path):
    rng = random.Random(3)
    originals = []
    source = fitz.open()
    for number in range(PAGES):
        text = "\n\n".join(rng.choice([PT, EN]) for _ in range(6))
        originals.append(text)
        page = source.new_page(width=595, height=842)
        page.insert_textbox(fitz.Rect(60, 60, 535, 800), f"Página {number + 1}\n\n" + text, fontsize=11, fontname="helv")
    scanned = fitz.open()
    for page in source:
        pixmap = page.get_pixmap(dpi=200, colorspace=fitz.csGRAY)
        image = Image.open(io.BytesIO(pixmap.tobytes("png"))).rotate(rng.uniform(-1.2, 1.2), fillcolor=255).filter(ImageFilter.GaussianBlur(0.6))
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        new_page = scanned.new_page(width=595, height=842)
        new_page.insert_image(new_page.rect, stream=buffer.getvalue())
    scanned.save(path)
    return originals


def ocr_page(args):
    pdf_path, index = args
    document = fitz.open(pdf_path)
    page = document[index]
    if page.get_text().strip():
        return index, page.get_text()
    pixmap = page.get_pixmap(dpi=300, colorspace=fitz.csGRAY)
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as handle:
        handle.write(pixmap.tobytes("png"))
        image_path = handle.name
    result = subprocess.run(["tesseract", image_path, "-", "-l", "por+eng", "--psm", "3"], capture_output=True, text=True, check=True)
    Path(image_path).unlink()
    return index, result.stdout


def normalise(text):
    return " ".join(text.split())


def main():
    pdf_path = "/tmp/scanned.pdf"
    originals = make_scanned_pdf(pdf_path)
    print(f"scanned PDF: {PAGES} pages, {Path(pdf_path).stat().st_size / 1e6:.1f} MB, text layer: {bool(fitz.open(pdf_path)[0].get_text().strip())}")

    start = time.perf_counter()
    sequential = [ocr_page((pdf_path, i)) for i in range(5)]
    per_page = (time.perf_counter() - start) / 5
    print(f"sequential (OMP_THREAD_LIMIT={os.environ.get('OMP_THREAD_LIMIT', 'unset')}): {per_page:.1f} s per page -> about {per_page * PAGES / 60:.1f} min for {PAGES} pages", flush=True)

    start = time.perf_counter()
    with ProcessPoolExecutor(max_workers=4, mp_context=multiprocessing.get_context("spawn")) as pool:
        results = dict(pool.map(ocr_page, [(pdf_path, i) for i in range(PAGES)]))
    elapsed = time.perf_counter() - start
    print(f"4 parallel workers: {elapsed:.0f} s for {PAGES} pages ({elapsed / 60:.1f} min)")

    ratios = [difflib.SequenceMatcher(None, normalise(originals[i]), normalise(results[i].split("\n", 2)[-1])).ratio() for i in range(PAGES)]
    print(f"text similarity with the original: mean {sum(ratios) / len(ratios):.3f}, min {min(ratios):.3f}")
    print("sample (page 1):", normalise(results[0])[:300])
    del sequential


if __name__ == "__main__":
    main()
