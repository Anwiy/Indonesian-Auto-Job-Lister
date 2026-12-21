import logging
from pathlib import Path

import pytest

from jobfinder.profile import MAX_CV_CHARS, CVError, load_cv


def make_pdf(text: str) -> bytes:
    """Build a minimal one-page PDF that shows `text`, so tests need no binary fixture."""
    stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (number, body)
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (
        len(objects) + 1,
        xref,
    )
    return bytes(out)


def write(tmp_path: Path, name: str, content: bytes) -> Path:
    path = tmp_path / "profile" / name
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(content)
    return path


def test_reads_a_pdf(tmp_path: Path) -> None:
    cv = write(tmp_path, "cv.pdf", make_pdf("Budi Santoso - Python Developer"))
    assert load_cv(cv, tmp_path / "cache") == "Budi Santoso - Python Developer"


@pytest.mark.parametrize("name", ["cv.txt", "CV.MD"])
def test_reads_text_and_tidies_spacing(tmp_path: Path, name: str) -> None:
    content = "\ufeffBudi   Santoso\t\n\n\n\nSkills:  Python ,  SQL \n".encode()
    cv = write(tmp_path, name, content)
    assert load_cv(cv, tmp_path / "cache") == "Budi Santoso\n\nSkills: Python , SQL"


def test_second_load_uses_the_cache(tmp_path: Path) -> None:
    cv = write(tmp_path, "cv.pdf", make_pdf("Original text"))
    cache = tmp_path / "cache"
    load_cv(cv, cache)
    [cached] = cache.iterdir()
    cached.write_text("Changed cache", encoding="utf-8")
    assert load_cv(cv, cache) == "Changed cache"


def test_edited_cv_is_read_again(tmp_path: Path) -> None:
    cv = write(tmp_path, "cv.txt", b"Version one")
    load_cv(cv, tmp_path / "cache")
    cv.write_bytes(b"Version two")
    assert load_cv(cv, tmp_path / "cache") == "Version two"


def test_long_cv_is_cut(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    cv = write(tmp_path, "cv.txt", b"x" * (MAX_CV_CHARS + 50))
    with caplog.at_level(logging.WARNING):
        assert len(load_cv(cv, tmp_path / "cache")) == MAX_CV_CHARS
    assert "CV is long" in caplog.text


@pytest.mark.parametrize(
    ("name", "content", "message"),
    [
        ("cv.docx", b"PK", "not a PDF, TXT or MD"),
        ("cv.txt", b"  \n\n ", "No text found"),
        ("cv.txt", "caf\u00e9".encode("latin-1"), "not UTF-8"),
        ("cv.pdf", b"this is not a pdf", "Couldn't read cv.pdf"),
        ("cv.pdf", make_pdf(""), "No text found"),
    ],
)
def test_unusable_cv_gives_a_clear_error(
    tmp_path: Path, name: str, content: bytes, message: str
) -> None:
    with pytest.raises(CVError, match=message):
        load_cv(write(tmp_path, name, content), tmp_path / "cache")


def test_missing_cv_says_where_to_put_it(tmp_path: Path) -> None:
    with pytest.raises(CVError, match="Put your CV in profile/"):
        load_cv(tmp_path / "profile" / "cv.pdf", tmp_path / "cache")
