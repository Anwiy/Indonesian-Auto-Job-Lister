"""Load the user's CV as plain text, cached by file hash so a PDF is only parsed once."""

import hashlib
import io
import logging
import re
from pathlib import Path

from pypdf import PdfReader
from pypdf.errors import PdfReadError

MAX_CV_CHARS = 20_000
SUPPORTED = {".pdf", ".txt", ".md"}

log = logging.getLogger(__name__)


class CVError(Exception):
    """The CV can't be used, with a message meant to be shown to the user."""


def load_cv(path: Path, cache_dir: Path = Path("data/cache")) -> str:
    """Return the CV's text, reading it from the cache if this exact file was read before."""
    if not path.is_file():
        raise CVError(f"CV not found at {path}. Put your CV in profile/ and check config.yaml.")
    suffix = path.suffix.lower()
    if suffix not in SUPPORTED:
        raise CVError(f"{path.name} is not a PDF, TXT or MD file.")
    data = path.read_bytes()
    cached = cache_dir / f"cv-{hashlib.sha256(data).hexdigest()}.txt"
    if cached.is_file():
        return cached.read_text(encoding="utf-8")
    text = _tidy(_extract(data, suffix, path.name))
    if not text:
        raise CVError(
            f"No text found in {path.name}. If it is a scanned PDF, save your CV as text instead."
        )
    if len(text) > MAX_CV_CHARS:
        log.warning(
            "CV is long; using its first %d characters to keep LLM costs down.", MAX_CV_CHARS
        )
        text = text[:MAX_CV_CHARS]
    cache_dir.mkdir(parents=True, exist_ok=True)
    cached.write_text(text, encoding="utf-8")
    return text


def _extract(data: bytes, suffix: str, name: str) -> str:
    if suffix != ".pdf":
        try:
            return data.decode("utf-8-sig")
        except UnicodeDecodeError as error:
            raise CVError(f"{name} is not UTF-8 text. Re-save it as UTF-8.") from error
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted and not reader.decrypt(""):
            raise CVError(f"{name} is password-protected. Save a copy without a password.")
        return "\n".join(page.extract_text() or "" for page in reader.pages)
    except (PdfReadError, ValueError) as error:
        raise CVError(f"Couldn't read {name} as a PDF: {error}") from error


def _tidy(text: str) -> str:
    """Collapse runs of spaces and blank lines, which PDFs produce a lot of."""
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = re.sub(r" ?\n ?", "\n", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()
