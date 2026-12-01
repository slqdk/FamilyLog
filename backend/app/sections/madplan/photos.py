"""Dish pictures (Madplan 0.7.0, Søren: "og måske også med billede?").

A dish has at most one picture: the family's own photo, or the recipe's
picture from the page a dish was imported from. Either way the bytes are
opened with Pillow and written again as JPEG - upright, at most 1400 px,
EXIF (the phone's GPS position) gone - with a small copy for the lists.
Nothing a site or a phone sends is ever served as it came.

- `stash()` keeps an imported picture in the pending folder under a random
  token, so the dish form can show it before anything is saved; `adopt()`
  gives it to the dish when the family saves. A pending picture nobody
  saved is swept after a day.
- `store()` is the family's own upload.

Files: <data>/madplan/photos/<dish id>-<random>.jpg and ….t.jpg (the small
one). The data folder is in update.sh's backup like the rest.
"""
from __future__ import annotations

import io
import re
import secrets
import time
from pathlib import Path

from app.core import db

MAX_BYTES = 12 * 1024 * 1024
MAX_PX = 1400
THUMB_PX = 360
MAX_PIXELS = 50_000_000
PENDING_HOURS = 24
_TOKEN = re.compile(r"^[A-Za-z0-9_-]{16,40}$")
_NAME = re.compile(r"^\d+-[A-Za-z0-9_-]{6,40}$")
_FORMATS = ("JPEG", "MPO", "PNG", "WEBP", "GIF", "AVIF")


class Invalid(ValueError):
    pass


class NotFound(LookupError):
    pass


def folder() -> Path:
    return db.data_dir() / "madplan" / "photos"


def pending() -> Path:
    return db.data_dir() / "madplan" / "pending"


def process(data: bytes) -> tuple[bytes, bytes]:
    """(picture, small picture), both JPEG - or Invalid with why not."""
    if not data:
        raise Invalid("Billedet er tomt.")
    if len(data) > MAX_BYTES:
        raise Invalid(f"Billedet er større end {MAX_BYTES // 1024 // 1024} MB.")
    try:
        from PIL import Image, ImageOps
    except ImportError:
        raise Invalid("Billeder kan ikke behandles på serveren (Pillow mangler).") from None
    try:
        img = Image.open(io.BytesIO(data))
        if img.format not in _FORMATS:
            raise Invalid("Billedet skal være JPEG, PNG eller WebP.")
        if img.width * img.height > MAX_PIXELS:
            raise Invalid("Billedet har for mange pixels.")
        img = ImageOps.exif_transpose(img)
        if img.mode in ("RGBA", "LA", "P"):               # see-through parts on white
            rgba = img.convert("RGBA")
            img = Image.new("RGB", rgba.size, (255, 255, 255))
            img.paste(rgba, mask=rgba.getchannel("A"))
        elif img.mode != "RGB":
            img = img.convert("RGB")
        full, small = img.copy(), img.copy()
        full.thumbnail((MAX_PX, MAX_PX))
        small.thumbnail((THUMB_PX, THUMB_PX))
        b1, b2 = io.BytesIO(), io.BytesIO()
        full.save(b1, "JPEG", quality=84, optimize=True)
        small.save(b2, "JPEG", quality=80, optimize=True)
        return b1.getvalue(), b2.getvalue()
    except Invalid:
        raise
    except Exception:
        raise Invalid("Billedet kunne ikke læses (JPEG, PNG eller WebP).") from None


def _write(base: Path, full: bytes, small: bytes) -> None:
    base.parent.mkdir(parents=True, exist_ok=True)
    (base.parent / (base.name + ".jpg")).write_bytes(full)
    (base.parent / (base.name + ".t.jpg")).write_bytes(small)


def _sweep() -> None:
    old = time.time() - PENDING_HOURS * 3600
    if pending().is_dir():
        for f in pending().iterdir():
            try:
                if f.stat().st_mtime < old:
                    f.unlink()
            except OSError:
                pass


def stash(data: bytes) -> str:
    """An imported picture, waiting for the dish to be saved: its token."""
    full, small = process(data)
    _sweep()
    token = secrets.token_urlsafe(18)
    _write(pending() / token, full, small)
    return token


def pending_file(token: str, thumb: bool = False) -> Path:
    if not _TOKEN.match(token or ""):
        raise NotFound("Billedet findes ikke.")
    p = pending() / (token + (".t.jpg" if thumb else ".jpg"))
    if not p.is_file():
        raise NotFound("Billedet findes ikke længere - hent opskriften igen.")
    return p


def adopt(token: str, dish_id: int) -> str:
    """The pending picture becomes the dish's: the name to store with it."""
    src_full, src_small = pending_file(token), pending_file(token, True)
    name = f"{int(dish_id)}-{token[:12]}"
    folder().mkdir(parents=True, exist_ok=True)
    src_full.replace(folder() / (name + ".jpg"))
    src_small.replace(folder() / (name + ".t.jpg"))
    return name


def store(dish_id: int, data: bytes) -> str:
    """The family's own picture of the dish: the name to store with it."""
    full, small = process(data)
    name = f"{int(dish_id)}-{secrets.token_urlsafe(9)}"
    _write(folder() / name, full, small)
    return name


def path(name: str, thumb: bool = False) -> Path:
    if not _NAME.match(name or ""):
        raise NotFound("Intet billede.")
    p = folder() / (name + (".t.jpg" if thumb else ".jpg"))
    if not p.is_file():
        raise NotFound("Billedfilen mangler.")
    return p


def remove(name: str | None) -> None:
    if name and _NAME.match(name):
        for suffix in (".jpg", ".t.jpg"):
            (folder() / (name + suffix)).unlink(missing_ok=True)
