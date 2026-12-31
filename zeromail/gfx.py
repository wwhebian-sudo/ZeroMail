"""Graphics primitives, font cache, and dark theme for ZeroMail (320x170)."""

from __future__ import annotations

import os
from typing import Dict, List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFont

WIDTH = 320
HEIGHT = 170

# Modern dark mail-terminal palette
BG = (11, 14, 20)
PANEL = (18, 23, 33)
HEADER = (16, 22, 34)
ROW_ALT = (14, 18, 26)
ROW_SEL = (28, 43, 68)
BORDER = (40, 52, 74)
DIVIDER = (27, 35, 50)

TEXT = (234, 240, 248)
TEXT_SOFT = (186, 198, 216)
MUTED = (128, 142, 165)
DIM = (82, 95, 118)

ACCENT = (59, 130, 246)
ACCENT_SOFT = (96, 165, 250)
GREEN = (16, 185, 129)
AMBER = (245, 158, 11)
RED = (244, 63, 94)
CYAN = (34, 211, 238)

_FONT_CANDIDATES = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Medium.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]

_FONT_CACHE: Dict[int, ImageFont.ImageFont] = {}


def get_font(size: int) -> ImageFont.ImageFont:
    if size in _FONT_CACHE:
        return _FONT_CACHE[size]
    font: Optional[ImageFont.ImageFont] = None
    for path in _FONT_CANDIDATES:
        if os.path.exists(path):
            try:
                font = ImageFont.truetype(path, size=size)
                break
            except Exception:
                continue
    if font is None:
        font = ImageFont.load_default()
    _FONT_CACHE[size] = font
    return font


def text_width(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont) -> int:
    if not text:
        return 0
    try:
        return int(draw.textlength(text, font=font))
    except Exception:
        bbox = draw.textbbox((0, 0), text, font=font)
        return int(bbox[2] - bbox[0])


def truncate(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, max_w: int) -> str:
    text = text.replace("\r", " ").replace("\n", " ").strip()
    if max_w <= 0 or not text:
        return ""
    if text_width(draw, text, font) <= max_w:
        return text
    ell = "…"
    ell_w = text_width(draw, ell, font)
    lo, hi = 0, len(text)
    best = ""
    while lo <= hi:
        mid = (lo + hi) // 2
        cand = text[:mid]
        if text_width(draw, cand, font) + ell_w <= max_w:
            best = cand
            lo = mid + 1
        else:
            hi = mid - 1
    return (best.rstrip() + ell) if best else ell


def wrap_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, max_w: int) -> List[str]:
    """Smart mixed CJK/English word wrap: breaks English on word boundaries, CJK per char."""
    lines: List[str] = []
    for raw_line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if not raw_line:
            lines.append("")
            continue
        # Tokenize into ASCII words/emails, whitespace, and individual non-ASCII (CJK) chars
        tokens: List[str] = []
        buf = ""
        for ch in raw_line:
            if ord(ch) < 128 and not ch.isspace():
                buf += ch
            else:
                if buf:
                    tokens.append(buf)
                    buf = ""
                tokens.append(ch)
        if buf:
            tokens.append(buf)

        cur = ""
        cur_w = 0
        for tok in tokens:
            tw = text_width(draw, tok, font)
            if cur and cur_w + tw > max_w:
                # Avoid leading space on wrapped line
                if tok.isspace():
                    lines.append(cur.rstrip())
                    cur = ""
                    cur_w = 0
                    continue
                lines.append(cur.rstrip())
                cur = ""
                cur_w = 0
            # If a single token is wider than max_w, hard-wrap it char by char
            if tw > max_w and len(tok) > 1:
                for ch in tok:
                    cw = text_width(draw, ch, font)
                    if cur and cur_w + cw > max_w:
                        lines.append(cur)
                        cur = ch
                        cur_w = cw
                    else:
                        cur += ch
                        cur_w += cw
            else:
                if not cur and tok.isspace():
                    continue
                cur += tok
                cur_w += tw
        if cur:
            lines.append(cur.rstrip())
    return lines or [""]


def new_canvas() -> Tuple[Image.Image, ImageDraw.ImageDraw]:
    img = Image.new("RGB", (WIDTH, HEIGHT), BG)
    return img, ImageDraw.Draw(img)


def draw_header(draw: ImageDraw.ImageDraw, title: str, right: str = "", badge: str = "", badge_color=AMBER) -> None:
    draw.rectangle([0, 0, WIDTH - 1, 19], fill=HEADER)
    draw.line([0, 19, WIDTH - 1, 19], fill=BORDER, width=1)
    f_title = get_font(11)
    f_small = get_font(9)
    x = 6
    draw.text((x, 2), title, fill=TEXT, font=f_title)
    x += text_width(draw, title, f_title) + 5
    if badge:
        bw = text_width(draw, badge, f_small) + 8
        draw.rounded_rectangle([x, 4, x + bw, 15], radius=3, fill=badge_color)
        draw.text((x + 4, 3), badge, fill=(10, 14, 20), font=f_small)
    if right:
        rw = text_width(draw, right, f_small)
        draw.text((WIDTH - 6 - rw, 4), right, fill=MUTED, font=f_small)


def draw_footer(draw: ImageDraw.ImageDraw, hint: str) -> None:
    draw.rectangle([0, HEIGHT - 15, WIDTH - 1, HEIGHT - 1], fill=HEADER)
    draw.line([0, HEIGHT - 15, WIDTH - 1, HEIGHT - 15], fill=BORDER, width=1)
    f = get_font(9)
    draw.text((6, HEIGHT - 13), truncate(draw, hint, f, WIDTH - 12), fill=MUTED, font=f)
