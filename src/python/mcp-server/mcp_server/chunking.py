"""Splits extracted blocks into chunks of about size_tokens, with overlap, keeping page and section.
Token counts are approximated as 4 characters per token (bge-m3 tokenizer not needed here)."""

import re
from dataclasses import dataclass

CHARS_PER_TOKEN = 4


@dataclass
class Chunk:
    index: int
    text: str
    page: int
    section: str
    token_count: int


def estimate_tokens(text):
    return max(1, (len(text) + CHARS_PER_TOKEN - 1) // CHARS_PER_TOKEN)


def _pieces(text, limit):
    """Splits a long text by sentences, then by words, into pieces of at most limit characters."""
    if len(text) <= limit:
        return [text]
    pieces, current = [], ""
    for sentence in re.split(r"(?<=[.!?;:])\s+|\n+", text):
        while len(sentence) > limit:
            cut = sentence.rfind(" ", 0, limit)
            cut = cut if cut > limit // 2 else limit
            if current:
                pieces.append(current)
                current = ""
            pieces.append(sentence[:cut].strip())
            sentence = sentence[cut:].strip()
        if current and len(current) + 1 + len(sentence) > limit:
            pieces.append(current)
            current = sentence
        else:
            current = (current + " " + sentence).strip()
    if current:
        pieces.append(current)
    return [p for p in pieces if p]


def _tail(text, size):
    """The last size characters of text, starting at a word boundary."""
    if size <= 0:
        return ""
    if len(text) <= size:
        return text
    tail = text[-size:]
    space = tail.find(" ")
    return tail[space + 1:] if 0 <= space < len(tail) - 1 else tail


def chunk_blocks(blocks, size_tokens=500, overlap_tokens=50):
    limit = size_tokens * CHARS_PER_TOKEN
    overlap = min(overlap_tokens * CHARS_PER_TOKEN, limit // 2)
    chunks = []
    current, page, section = "", None, None

    def flush():
        nonlocal current
        if current.strip():
            chunks.append(Chunk(len(chunks), current.strip(), page, section, estimate_tokens(current.strip())))
        current = ""

    for block in blocks:
        new_location = block.page != page or (block.section != section and block.section is not None)
        for piece in _pieces(block.text, limit - overlap):
            if current and (new_location or len(current) + 2 + len(piece) > limit):
                previous = current
                flush()
                # The overlap carries context across a size split; a new page or section starts clean.
                if not new_location:
                    current = _tail(previous, overlap)
            if not current:
                page, section = block.page, block.section
            new_location = False
            current = (current + "\n\n" + piece) if current else piece
    flush()
    return chunks
