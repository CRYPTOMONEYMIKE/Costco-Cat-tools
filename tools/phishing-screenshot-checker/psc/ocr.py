#!/usr/bin/env python3
"""OCR for the Phishing Screenshot Checker (Dec 28 2026).

Runs the local open-source Tesseract binary on one image file. Nothing is uploaded anywhere.
Images are opened with Pillow (a short list of formats only) and their size is checked from the header
BEFORE any pixels are decoded (decompression-bomb guard, review M1). Then they are converted to grayscale,
upscaled when small (Telegram compresses photos), and passed to tesseract through a temp PNG that is
always deleted and lives next to the image (review L7). Returns the text plus a readability flag and a
separate "error" when OCR itself failed (timeout / missing binary / crash, review M4).
"""
import os
import re
import shutil
import subprocess  # nosec B404 - fixed local tesseract binary, argument list, no shell
import tempfile

from PIL import Image, ImageFilter, ImageOps, ImageStat

TESSERACT = shutil.which("tesseract") or "/usr/bin/tesseract"
MAX_PIXELS = 20_000_000          # review M1: lower limit, checked before decoding
MAX_SIDE = 2600
OCR_TIMEOUT_S = 25
FORMATS = ["JPEG", "PNG", "WEBP", "BMP", "TIFF"]
# review M1: do NOT change Pillow's global Image.MAX_IMAGE_PIXELS here (other bot features share Pillow).


class OcrError(Exception):
    """Tesseract could not run (missing binary, timeout, crash). Not the same as an unreadable picture."""


class UnreadableImage(Exception):
    """The file is not an image we can open, or it is too large."""


def _prepare(path):
    try:
        with Image.open(path, formats=FORMATS) as src:
            # size from the header only, before any pixel data is decoded
            if src.width * src.height > MAX_PIXELS or src.width < 8 or src.height < 8:
                raise UnreadableImage("bad size")
            if src.format == "JPEG":
                src.draft("L", (MAX_SIDE, MAX_SIDE))   # decode big JPEGs at reduced size, in grayscale
            src.load()
            im = src.copy()
    except UnreadableImage:
        raise
    except Exception as e:  # noqa: BLE001
        raise UnreadableImage(type(e).__name__) from None
    if max(im.size) > MAX_SIDE:   # shrink before colour conversion so RGBA copies stay small
        f = MAX_SIDE / float(max(im.size))
        im = im.resize((max(1, int(im.width * f)), max(1, int(im.height * f))), Image.LANCZOS)
    im = ImageOps.exif_transpose(im)
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
        im = Image.alpha_composite(bg, im)
    im = im.convert("L")
    # Upscale small screenshots so small phone text is readable; shrink huge ones to keep OCR fast.
    long_side = max(im.size)
    if long_side < 1400:
        f = min(3.0, 1400.0 / long_side)
        im = im.resize((int(im.width * f), int(im.height * f)), Image.LANCZOS)
    elif long_side > MAX_SIDE:
        f = MAX_SIDE / float(long_side)
        im = im.resize((max(1, int(im.width * f)), max(1, int(im.height * f))), Image.LANCZOS)
    im = ImageOps.autocontrast(im)
    return im


def _run_tesseract(png_path, psm):
    """Text from tesseract. Raises OcrError on timeout, missing binary or nonzero exit (review M4)."""
    env = dict(os.environ)
    env["OMP_THREAD_LIMIT"] = "1"
    try:
        p = subprocess.run(  # noqa: S603 # nosec B603 - fixed binary, fixed args, no shell
            [TESSERACT, png_path, "stdout", "-l", "eng", "--psm", str(psm)],  # noqa: S603 - fixed binary and args
            capture_output=True, timeout=OCR_TIMEOUT_S, env=env, check=False)
    except subprocess.TimeoutExpired:
        raise OcrError("timeout") from None
    except OSError:
        raise OcrError("tesseract_missing") from None
    if p.returncode != 0:
        raise OcrError("tesseract_exit_%d" % p.returncode)
    return p.stdout.decode("utf-8", "replace")


def _word_stats(text):
    words = re.findall(r"[A-Za-z0-9][A-Za-z0-9'./:@_-]*", text or "")
    good = [w for w in words if len(w) >= 2 and re.search(r"[A-Za-z0-9]", w)]
    letters = sum(ch.isalnum() for ch in (text or ""))
    return len(good), letters


def _sharpness(im):
    """Variance of edges: very low means a flat or very blurry image."""
    edges = im.filter(ImageFilter.FIND_EDGES)
    return ImageStat.Stat(edges).var[0]


def ocr_image(path, tmp_dir=None):
    """Return {"text", "readable", "words", "reason", "error"}. Never raises for normal bad input.
    "error" is set (and readable is False) when OCR itself failed, so callers never call that Safe."""
    try:
        im = _prepare(path)
    except UnreadableImage as e:
        return {"text": "", "readable": False, "words": 0, "reason": "unreadable_file:%s" % e, "error": ""}
    fd, png = tempfile.mkstemp(prefix="psc_ocr_", suffix=".png", dir=tmp_dir or os.path.dirname(os.path.abspath(path)))
    os.close(fd)
    try:
        im.save(png, "PNG")
        text = _run_tesseract(png, 6)
        n_words, letters = _word_stats(text)
        if n_words < 3:
            alt = _run_tesseract(png, 11)   # sparse text mode, helps chat bubbles / odd layouts
            if _word_stats(alt)[0] > n_words:
                text = alt
                n_words, letters = _word_stats(text)
        if n_words < 4 and _sharpness(im) < 40:
            inv = ImageOps.invert(im)
            inv.save(png, "PNG")
            alt = _run_tesseract(png, 6)
            if _word_stats(alt)[0] > n_words:
                text = alt
                n_words, letters = _word_stats(text)
    except OcrError as e:   # stop retrying after a timeout / missing binary / crash
        return {"text": "", "readable": False, "words": 0, "reason": "ocr_error", "error": str(e)}
    finally:
        try:
            os.remove(png)
        except OSError:
            pass
    readable = n_words >= 3 and letters >= 10
    return {"text": text.strip(), "readable": readable, "words": n_words,
            "reason": "" if readable else "too_little_text", "error": ""}
