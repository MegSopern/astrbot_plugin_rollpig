"""昵称文字绘制：剔除字体渲染不出的字符，避免出现豆腐块。

通过对比字符位图与一个保证缺字的码位（U+10FFFF）来判断字形是否缺失。
"""

from __future__ import annotations

from PIL import ImageDraw, ImageFont

_MISSING_CHAR = chr(0x10FFFF)  # 保证任何字体都不含的字形，用作缺字基准
_mask_cache: dict[tuple[int, str], bool] = {}

# 组合字符区段：依赖与基字符叠加，单独渲染易出现方框，绘制时过滤。
_COMBINING_RANGES = (
    (0x0300, 0x036F),
    (0x1AB0, 0x1AFF),
    (0x1DC0, 0x1DFF),
    (0x20D0, 0x20FF),
    (0xFE00, 0xFE0F),
    (0xFE20, 0xFE2F),
)


def _is_combining(char: str) -> bool:
    code = ord(char)
    return any(lo <= code <= hi for lo, hi in _COMBINING_RANGES)


def _is_missing(font: ImageFont.FreeTypeFont, char: str) -> bool:
    """判断字体是否缺该字符的字形。"""
    key = (id(font), char)
    if key in _mask_cache:
        return _mask_cache[key]
    try:
        missing_obj = font.getmask(_MISSING_CHAR)
        missing_mask = (bytes(missing_obj), missing_obj.size)
        char_obj = font.getmask(char)
        char_mask = (bytes(char_obj), char_obj.size)
        result = char_mask == missing_mask
    except Exception:
        result = False
    _mask_cache[key] = result
    return result


def draw_text(
    drawer: ImageDraw.ImageDraw,
    xy: tuple[float, float],
    text: str,
    font: ImageFont.FreeTypeFont,
    fill,
    size: int,
    anchor: str | None = None,
) -> None:
    """绘制文字；先剔除主字体渲染不出的字符，再一次性原生绘制。

    整段绘制保证组合字符（如 ·͈）正确叠加，也不会出现豆腐块。
    无法显示的字符被静默丢弃，字号与视觉风格不变。
    """
    text = str(text)
    if not text:
        return

    safe = "".join(
        ch
        for ch in text
        if not _is_combining(ch) and not _is_missing(font, ch)
    )
    if not safe:
        return
    drawer.text(xy, safe, font=font, fill=fill, anchor=anchor)
