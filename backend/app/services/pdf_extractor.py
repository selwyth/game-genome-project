import io

import pdfplumber


def extract_text(pdf_bytes: bytes) -> str:
    """Extract the full text of a PDF.

    The whole rulebook is sent to Claude: win conditions and end-of-game scoring are
    often near the back, and the longest rulebooks seen so far (~250k characters,
    roughly 60k tokens) fit easily in the model's context window.
    """
    text_parts = []
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        for page in pdf.pages:
            text = page.extract_text()
            if text:
                text_parts.append(text)
    return "\n".join(text_parts)
