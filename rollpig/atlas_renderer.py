"""图鉴渲染：720×1280 竖版图鉴（方案C 定稿·聚光卡片）。

版式基准：
- 标题区（0→216）：主标题 + 右上环形进度，两者在该区间内垂直居中（y≈108）
- 卡片区（216→480）：最近解锁三张并排卡，左右内边距 20；猪图在卡片内偏下居中
- 网格区（502 起）：9 列，已解锁显示小猪图，未解锁显示猪形剪影
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from .atlas import AtlasBoard
from .font_fallback import draw_text
from .repository import PigRepository
from .text import FontLibrary, FontType

WIDTH = 720
HEIGHT = 1280
REG = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
BOLD = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"

BG_TOP, BG_BOTTOM = (255, 244, 230), (255, 214, 206)
GLOW_1, GLOW_2 = (255, 183, 123), (255, 136, 170)
ACCENT, TEXT, SUB = (226, 122, 92), (74, 48, 46), (146, 110, 104)
GLASS, OUTLINE = (255, 255, 255, 175), (255, 255, 255, 225)
SHADOW = (168, 112, 96, 55)
LOCK_BG = (232, 226, 222, 230)
UNLOCK_BG = (255, 255, 255, 225)


class AtlasRenderer:
    """把图鉴数据渲染成 PNG；返回临时文件路径，由调用方清理。"""

    def __init__(
        self,
        *,
        repository: PigRepository,
        fonts: FontLibrary,
        metrics,
        logger,
    ) -> None:
        self._repository = repository
        self._fonts = fonts
        self._metrics = metrics
        self._logger = logger
        self._icon_cache: dict[tuple[str, bool], Image.Image | None] = {}

    def render(self, board: AtlasBoard) -> Path | None:
        """渲染图鉴并返回临时 PNG 路径；失败返回 ``None``。"""
        try:
            canvas = self._build(board)
            return self._save(canvas)
        except Exception as exc:
            self._logger.error("图鉴渲染失败：%s", exc)
            return None

    def _build(self, board: AtlasBoard) -> Image.Image:
        canvas = self._background()
        self._header(canvas, board)
        self._cards(canvas, board)
        self._grid(canvas, board)
        self._footer(canvas, board)
        return canvas.convert("RGB")

    # ---- 背景 ----------------------------------------------------------------

    def _background(self) -> Image.Image:
        strip = Image.new("RGBA", (1, HEIGHT))
        px = strip.load()
        for y in range(HEIGHT):
            t = y / HEIGHT
            px[0, y] = (
                int(BG_TOP[0] + (BG_BOTTOM[0] - BG_TOP[0]) * t),
                int(BG_TOP[1] + (BG_BOTTOM[1] - BG_TOP[1]) * t),
                int(BG_TOP[2] + (BG_BOTTOM[2] - BG_TOP[2]) * t),
                255,
            )
        canvas = strip.resize((WIDTH, HEIGHT))
        self._soft_glow(canvas, 520, 240, 300, GLOW_2, 95)
        self._soft_glow(canvas, 140, 360, 260, GLOW_1, 85)
        return canvas

    def _soft_glow(self, canvas, cx, cy, radius, color, strength):
        layer = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        for step in range(10, 0, -1):
            r = radius * step / 10
            d.ellipse(
                (cx - r, cy - r, cx + r, cy + r),
                fill=(*color, int(strength * (11 - step) / 10)),
            )
        canvas.alpha_composite(layer.filter(ImageFilter.GaussianBlur(38)))

    # ---- 标题区 --------------------------------------------------------------

    def _header(self, canvas, board):
        d = ImageDraw.Draw(canvas)
        # 标题与进度环在「图片顶端 → 卡片区顶端」区间内垂直居中
        center_y = (0 + 216) // 2
        d.rounded_rectangle(
            (32, center_y - 31, 43, center_y + 31), 5, fill=(*ACCENT, 255)
        )
        self._text(
            d, (60, center_y), "小猪图鉴", 42, (*TEXT, 255), bold=True, anchor="lm"
        )
        self._ring(
            canvas, 626, center_y, 74, board.progress, label_size=26, thickness=16
        )

    def _ring(self, canvas, cx, cy, radius, progress, label_size, thickness):
        d = ImageDraw.Draw(canvas)
        d.ellipse(
            (cx - radius, cy - radius, cx + radius, cy + radius),
            outline=(232, 220, 212, 255),
            width=thickness,
        )
        d.arc(
            (cx - radius, cy - radius, cx + radius, cy + radius),
            start=-90,
            end=-90 + 360 * progress,
            fill=(*ACCENT, 255),
            width=thickness,
        )
        self._text(
            d,
            (cx, cy),
            f"{progress * 100:.1f}%",
            label_size,
            (*ACCENT, 255),
            bold=True,
            anchor="mm",
        )

    # ---- 最近解锁卡片 --------------------------------------------------------

    def _cards(self, canvas, board):
        pad, gap = 20, 14
        box_l, box_r = 32, 688
        card_w = (box_r - box_l - pad * 2 - gap * 2) // 3
        self._glass_card(canvas, (box_l, 216, box_r, 480), radius=26)
        d = ImageDraw.Draw(canvas)
        self._text(d, (52, 225), "最近解锁", 20, (*SUB, 255), bold=True)
        self._text(
            d,
            (668, 225),
            f"{board.unlocked} / {board.total} 已解锁",
            20,
            (*ACCENT, 255),
            bold=True,
            anchor="ra",
        )

        card_y, card_h = 268, 205
        recent = self._recent_entries(board)
        for index in range(3):
            bx = box_l + pad + index * (card_w + gap)
            self._glass_card(
                canvas, (bx, card_y, bx + card_w, card_y + card_h), radius=20
            )
            d = ImageDraw.Draw(canvas)
            if index < len(recent):
                icon = self._icon(recent[index].pig_id)
                if icon is not None:
                    fitted = icon.resize((120, 120), Image.LANCZOS)
                    canvas.alpha_composite(
                        fitted, (bx + (card_w - 120) // 2, card_y + 48)
                    )
                    d = ImageDraw.Draw(canvas)
                self._text(
                    d,
                    (bx + card_w // 2, card_y + card_h - 24),
                    recent[index].name,
                    15,
                    (*TEXT, 255),
                    bold=True,
                    anchor="mm",
                )

    def _recent_entries(self, board):
        """取全局最近解锁条目；不受网格分页影响。"""
        return board.recent_entries

    # ---- 网格 ----------------------------------------------------------------

    def _grid(self, canvas, board):
        cols, gap, x0, y0, ch = 9, 5, 32, 502, 60
        cw = (656 - gap * (cols - 1)) / cols
        # 硬上限 99 只（9 列 × 11 行），即使外部传入超额 board 也不越界
        for index, entry in enumerate(board.entries[: cols * 11]):
            row, col = divmod(index, cols)
            box = (
                int(x0 + col * (cw + gap)),
                int(y0 + row * (ch + gap)),
                int(x0 + col * (cw + gap) + cw),
                int(y0 + row * (ch + gap) + ch),
            )
            self._cell(canvas, box, entry)

    def _cell(self, canvas, box, entry):
        x1, y1, x2, y2 = box
        bw, bh = x2 - x1, y2 - y1
        d = ImageDraw.Draw(canvas)
        if entry.unlocked:
            d.rounded_rectangle(box, 14, fill=UNLOCK_BG, outline=OUTLINE, width=2)
            icon = self._icon(entry.pig_id)
            if icon is not None:
                fitted = icon.resize((int(min(bw, bh) * 0.86),) * 2, Image.LANCZOS)
                canvas.alpha_composite(
                    fitted,
                    (x1 + (bw - fitted.width) // 2, y1 + (bh - fitted.height) // 2),
                )
        else:
            d.rounded_rectangle(box, 14, fill=LOCK_BG)
            icon = self._icon(entry.pig_id, silhouette=True)
            if icon is not None:
                fitted = icon.resize((int(min(bw, bh) * 0.7),) * 2, Image.LANCZOS)
                canvas.alpha_composite(
                    fitted,
                    (x1 + (bw - fitted.width) // 2, y1 + (bh - fitted.height) // 2),
                )

    # ---- 绘图基元 ------------------------------------------------------------

    def _glass_card(self, canvas, box, radius=20):
        x1, y1, x2, y2 = box
        shadow = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        ImageDraw.Draw(shadow).rounded_rectangle(
            (x1, y1 + 6, x2, y2 + 6), radius, fill=SHADOW
        )
        canvas.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(14)))
        layer = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        ImageDraw.Draw(layer).rounded_rectangle(
            box, radius, fill=GLASS, outline=OUTLINE, width=2
        )
        canvas.alpha_composite(layer)

    def _icon(self, pig_id: str, silhouette: bool = False) -> Image.Image | None:
        """取小猪图；未解锁时转成灰色剪影。缓存避免重复解码。"""
        key = (pig_id, silhouette)
        if key in self._icon_cache:
            return self._icon_cache[key]
        path = self._repository.find_image(pig_id)
        if path is None:
            self._icon_cache[key] = None
            return None
        try:
            with Image.open(path) as source:
                image = source.convert("RGBA")
                image.thumbnail((160, 160), Image.LANCZOS)
                if silhouette:
                    gray = image.convert("L")
                    tinted = Image.new("RGBA", image.size, (170, 162, 158, 255))
                    tinted.putalpha(gray.point(lambda value: int(value * 0.55)))
                    image = tinted
        except Exception as exc:
            self._logger.warning("加载图鉴头像失败：%s（%s）", path, exc)
            self._icon_cache[key] = None
            return None
        self._icon_cache[key] = image
        return image

    def _text(self, drawer, xy, content, size, color, bold=False, anchor=None):
        font = self._font(size, bold)
        draw_text(drawer, xy, content, font, color, size, anchor=anchor)

    def _font(self, size: int, bold: bool = False) -> FontType:
        """优先系统 Noto CJK（与视觉稿一致），失败回退插件字体。"""
        path = BOLD if bold else REG
        try:
            return ImageFont.truetype(path, size, index=0 if bold else 3)
        except Exception:
            pass
        base = self._fonts.bold if bold else self._fonts.regular
        try:
            return base.font_variant(size=size)
        except AttributeError:
            return base

    def _footer(self, canvas, board=None):
        d = ImageDraw.Draw(canvas)
        d.line((40, 1238, 680, 1238), fill=(*SUB, 70), width=1)
        self._text(d, (40, 1250), "彩色 · 已解锁 | 灰色 · 待发现", 14, (*SUB, 220))
        if board is not None and board.total_pages > 1:
            right = f"第 {board.page} / {board.total_pages} 页 · 图鉴指令加页码翻页"
            self._text(d, (680, 1250), right, 14, (*SUB, 220), anchor="ra")
        else:
            self._text(
                d,
                (680, 1250),
                "ROLLPIG ATLAS · SILHOUETTE",
                14,
                (*SUB, 220),
                anchor="ra",
            )

    def _save(self, canvas: Image.Image) -> Path | None:
        try:
            with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as handle:
                path = Path(handle.name)
            canvas.save(path, format="PNG")
        except Exception as exc:
            self._logger.error("图鉴合成图片失败：%s", exc)
            return None
        return path if path.exists() else None
