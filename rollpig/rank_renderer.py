"""排行榜渲染：720×1280 竖版双列榜单（奶油晨曦主题）。

版式基准（与视觉定稿 v4_26rows_3.png 一致）：
- 领奖台整体上移 160px，尺寸不变；TOP3 金银铜徽章 + 冠军金色光环
- 下方双列排行，默认每列 13 条、共 26 条，38px 头像 / 48px 卡片
- 徽章辉光用径向渐变（无可见圆环边界），冠军头像保留多层椭圆光环
- 底部文案「排行范围 / ROLLPIG RANKING」，排行范围取自 board.scope_label

所有合成都在 RGBA 图层上完成，避免半透明色被当成不透明像素写入。
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

from .font_fallback import draw_text
from .rank_layout import (
    LIST_BOTTOM,
    LIST_GAP,
    LIST_TOP,
    PODIUM_BASE,
    RankListLayout,
    plan_rank_list_layout,
)
from .ranking import RankBoard
from .repository import PigRepository
from .text import FontLibrary, FontType

WIDTH = 720
HEIGHT = 1280

GOLD = (255, 208, 92)
SILVER = (206, 218, 236)
BRONZE = (198, 132, 82)

BG_TOP = (255, 244, 230)
BG_BOTTOM = (255, 214, 206)
GLOW_1 = (255, 183, 123)
GLOW_2 = (255, 136, 170)
ACCENT = (226, 122, 92)
TEXT = (74, 48, 46)
SUB = (146, 110, 104)
LIST_TEXT = (84, 58, 54)
GLASS_FILL = (255, 255, 255, 175)
GLASS_OUTLINE = (255, 255, 255, 225)
CARD_SHADOW = (168, 112, 96, 55)
PODIUM_PANEL = (255, 255, 255, 160)
PODIUM_TEXT = (70, 48, 44)

NOTO_REGULAR = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
NOTO_BOLD = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"


class RankRenderer:
    """把排行榜数据渲染成 PNG；返回临时文件路径，由调用方清理。"""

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
        self._avatar_cache: dict[str, Image.Image] = {}

    # ---- 对外入口 ------------------------------------------------------------

    def render(self, board: RankBoard) -> Path | None:
        """渲染榜单并返回临时 PNG 路径；失败返回 ``None``。"""
        try:
            canvas = self._build(board)
            return self._save(canvas)
        except Exception as exc:
            self._logger.error("排行榜渲染失败：%s", exc)
            return None

    def _build(self, board: RankBoard) -> Image.Image:
        canvas = self._background(board.title)
        top3 = board.entries[:3]
        self._podium(canvas, top3)
        layout = self._list(canvas, board.entries[3:])
        d = ImageDraw.Draw(canvas)
        d.line((40, 1238, 680, 1238), fill=(*SUB, 70), width=1)
        footer = board.scope_label
        # truncated 只在 visible_entries < len(list_entries) 时为真；
        # entries < 3 时 visible_entries=0 且 truncated=False，不会拼出“前 3 名”。
        if layout.truncated:
            shown = 3 + layout.visible_entries
            footer = f"{footer} · 仅展示前 {shown} 名（共 {len(board.entries)} 人）"
            self._logger.warning(
                "排行榜共 %s 人，超出单张容量，仅展示前 %s 名",
                len(board.entries),
                shown,
            )
        self._text(d, (40, 1250), footer, 14, (*SUB, 220))
        self._text(d, (680, 1250), "ROLLPIG RANKING", 14, (*SUB, 220), anchor="ra")
        return canvas.convert("RGB")

    # ---- 背景 ----------------------------------------------------------------

    def _background(self, title: str = "小猪排行") -> Image.Image:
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
        self._soft_glow(canvas, 90, 210, 260, GLOW_1, 105)
        self._soft_glow(canvas, 630, 330, 300, GLOW_2, 105)
        self._soft_glow(canvas, 360, 1130, 320, GLOW_1, 74)
        d = ImageDraw.Draw(canvas)
        d.rounded_rectangle((40, 58, 51, 120), 5, fill=(*ACCENT, 255))
        self._text(d, (68, 54), title, 40, (*TEXT, 255), bold=True)
        return canvas

    def _soft_glow(self, canvas, cx, cy, radius, color, strength):
        """大面积背景光斑：多层椭圆 + 高斯模糊，边界完全柔和。"""
        layer = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        for step in range(10, 0, -1):
            r = radius * step / 10
            d.ellipse(
                (cx - r, cy - r, cx + r, cy + r),
                fill=(*color, int(strength * (11 - step) / 10)),
            )
        canvas.alpha_composite(layer.filter(ImageFilter.GaussianBlur(38)))

    # ---- 领奖台 --------------------------------------------------------------

    def _podium(self, canvas: Image.Image, entries) -> None:
        # 名次 → (中心 x, 台阶高度, 台阶颜色, 头像尺寸)
        layout = [
            (148, 126, SILVER, 116),  # 第 2 名
            (360, 180, GOLD, 148),    # 第 1 名
            (572, 96, BRONZE, 92),    # 第 3 名
        ]
        # layout 顺序 [左台, 中台, 右台] 对应名次 [2, 1, 3]、数据索引 [1, 0, 2]
        display = [(1, 2), (0, 1), (2, 3)]
        for (cx, height, color, avatar_size), (entry_index, rank) in zip(layout, display):
            self._pillar(canvas, cx, height, color, rank, entry_index, entries)

        images = {}
        for rank, entry_index in [(2, 1), (1, 0), (3, 2)]:
            images[rank] = self._representative_image(entries, entry_index)

        for (cx, height, color, avatar_size), rank in zip(layout, (2, 1, 3)):
            cy = PODIUM_BASE - height - (58 if rank == 2 else 74 if rank == 1 else 46)
            ring = (GOLD, SILVER, BRONZE)[rank - 1]
            self._avatar(canvas, cx, cy, avatar_size, images[rank], ring, winner=(rank == 1))
            self._badge(canvas, cx + avatar_size // 2 - 4, cy - avatar_size // 2 + 6, 24, ring, rank)

    def _pillar(self, canvas, cx, height, color, rank, entry_index, entries) -> None:
        width = 176 if rank == 1 else 152
        x1, x2 = cx - width // 2, cx + width // 2
        layer = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        ld = ImageDraw.Draw(layer)
        ld.rounded_rectangle((x1, PODIUM_BASE - height, x2, PODIUM_BASE), 20, fill=(*color, 242))
        ld.rounded_rectangle(
            (x1, PODIUM_BASE - height, x2, PODIUM_BASE - height + 20), 20,
            fill=(255, 255, 255, 125),
        )
        ld.rounded_rectangle(
            (x1 + 8, PODIUM_BASE - height + 28, x2 - 8, PODIUM_BASE - 10), 14,
            fill=PODIUM_PANEL,
        )
        canvas.alpha_composite(layer)

        top = PODIUM_BASE - height + 28
        panel_h = height - 38
        if height >= 170:
            sizes, ratios = (22, 19, 16), (0.22, 0.50, 0.78)
        elif height >= 115:
            sizes, ratios = (20, 17, 14), (0.20, 0.50, 0.80)
        else:
            sizes, ratios = (18, 15, 13), (0.18, 0.50, 0.82)

        if entry_index < len(entries):
            entry = entries[entry_index]
            name = self._ellipsis(entry.nickname, sizes[1], 8)
            count = f"{entry.species} 种猪猪"
        else:
            name, count = "虚位以待", "0 种猪猪"

        labels = (f"NO.{rank}", name, count)
        d = ImageDraw.Draw(canvas)
        for label, size, ratio in zip(labels, sizes, ratios):
            self._text(d, (cx, top + panel_h * ratio), label, size,
                       (*PODIUM_TEXT, 255), bold=size >= 18, anchor="mm")

    # ---- 双列榜单 ------------------------------------------------------------

    def _list(self, canvas: Image.Image, entries) -> RankListLayout:
        # 两列按行数均分、一左一右交替（04 左 / 05 右 / 06 左 …）
        layout = plan_rank_list_layout(len(entries))
        if not entries:
            return layout
        entries = entries[: layout.visible_entries]
        rows = layout.rows
        card_h = layout.card_height
        gap = LIST_GAP
        avatar_size = min(38, max(22, card_h - 10))
        rank_size = min(19, max(14, card_h - 29))
        name_size = min(20, max(14, card_h - 28))
        num_size = min(19, max(14, card_h - 29))

        xs = (32, 366)
        col_w = 322
        for col in range(2):
            for row in range(rows):
                index = col * rows + row
                if index >= len(entries):
                    break
                entry = entries[index]
                rank = index + 4
                y = LIST_TOP + row * (card_h + gap)
                # 防御性检查：plan_rank_list_layout 正常情况下已保证不会走到这里。
                if y + card_h > LIST_BOTTOM:
                    break
                self._glass_card(canvas, (xs[col], y, xs[col] + col_w, y + card_h))
                d = ImageDraw.Draw(canvas)
                cy = y + card_h / 2
                self._text(d, (xs[col] + 18, cy), f"{rank:02d}", rank_size,
                           (*ACCENT, 255), bold=True, anchor="lm")
                nx = xs[col] + 18 + 32
                image = self._representative_image((entry,), 0)
                if image is not None:
                    fitted = ImageOps.fit(
                        image.convert("RGBA"), (avatar_size, avatar_size), Image.LANCZOS
                    )
                    mask = Image.new("L", (avatar_size, avatar_size), 0)
                    ImageDraw.Draw(mask).ellipse(
                        (0, 0, avatar_size - 1, avatar_size - 1), fill=255
                    )
                    fitted.putalpha(mask)
                    canvas.alpha_composite(fitted, (nx, int(cy - avatar_size / 2)))
                    d = ImageDraw.Draw(canvas)
                nx += avatar_size + 10
                name = self._ellipsis(entry.nickname, name_size, 7)
                self._text(d, (nx, cy), name, name_size, (*LIST_TEXT, 255), anchor="lm")
                self._text(d, (xs[col] + col_w - 14, cy), str(entry.species), num_size,
                           (*ACCENT, 255), bold=True, anchor="rm")
        return layout

    # ---- 绘图基元 ------------------------------------------------------------

    def _glass_card(self, canvas, box, radius=16):
        x1, y1, x2, y2 = box
        shadow = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        ImageDraw.Draw(shadow).rounded_rectangle(
            (x1, y1 + 6, x2, y2 + 6), radius, fill=CARD_SHADOW,
        )
        canvas.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(14)))
        layer = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        ImageDraw.Draw(layer).rounded_rectangle(
            box, radius, fill=GLASS_FILL, outline=GLASS_OUTLINE, width=2,
        )
        canvas.alpha_composite(layer)

    def _avatar(self, canvas, cx, cy, size, image, ring, winner=False):
        shadow = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        ImageDraw.Draw(shadow).ellipse(
            (cx - size * 0.55, cy + size * 0.42, cx + size * 0.55, cy + size * 0.62),
            fill=(0, 0, 0, 70),
        )
        canvas.alpha_composite(shadow)
        if winner:
            self._ring_glow(canvas, cx, cy, size, ring)
        ring_layer = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        rd = ImageDraw.Draw(ring_layer)
        for offset, alpha in ((8, 95), (5, 185), (2, 255)):
            rd.ellipse(
                (cx - size // 2 - offset, cy - size // 2 - offset,
                 cx + size // 2 + offset, cy + size // 2 + offset),
                fill=(*ring, alpha),
            )
        canvas.alpha_composite(ring_layer)
        if image is not None:
            # 裁成圆形再贴
            fitted = ImageOps.fit(image.convert("RGBA"), (size, size), Image.LANCZOS)
            mask = Image.new("L", (size, size), 0)
            ImageDraw.Draw(mask).ellipse((0, 0, size - 1, size - 1), fill=255)
            fitted.putalpha(mask)
            canvas.alpha_composite(fitted, (cx - size // 2, cy - size // 2))
        ImageDraw.Draw(canvas).arc(
            (cx - size // 2, cy - size // 2, cx + size // 2, cy + size // 2),
            190, 330, fill=(255, 255, 255, 180), width=4,
        )

    def _ring_glow(self, canvas, cx, cy, size, color):
        """冠军头像外的金色光环：多层椭圆叠加后轻微模糊。"""
        layer = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        for step in range(5, 0, -1):
            r = size // 2 + step * 9
            d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(*color, 34))
        canvas.alpha_composite(layer.filter(ImageFilter.GaussianBlur(6)))

    def _badge(self, canvas, cx, cy, radius, color, number):
        self._radial_glow(canvas, cx, cy, radius * 3, color, 130)
        d = ImageDraw.Draw(canvas)
        d.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), fill=(*color, 255))
        d.ellipse(
            (cx - radius + 4, cy - radius + 4, cx + radius - 4, cy + radius - 4),
            fill=(*color, 140),
        )
        d.arc(
            (cx - radius + 3, cy - radius + 3, cx + radius - 3, cy + radius - 3),
            195, 340, fill=(255, 255, 255, 220), width=3,
        )
        font = self._font(int(radius * 1.1), bold=True)
        box = d.textbbox((0, 0), str(number), font=font)
        d.text(
            (cx - (box[2] - box[0]) / 2, cy - (box[3] - box[1]) / 2 - box[1]),
            str(number), font=font, fill=(40, 32, 24, 255),
        )

    def _radial_glow(self, canvas, cx, cy, radius, color, strength):
        """径向渐变辉光：从中心平滑衰减到全透明，无可见圆环边界。"""
        size = radius * 2
        layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        px = layer.load()
        for y in range(size):
            for x in range(size):
                dx = x - radius + 0.5
                dy = y - radius + 0.5
                dist = (dx * dx + dy * dy) ** 0.5 / radius
                if dist < 1.0:
                    alpha = int(strength * (1 - dist) ** 2.2)
                    if alpha > 0:
                        px[x, y] = (*color, alpha)
        canvas.alpha_composite(layer, (int(cx - radius), int(cy - radius)))

    # ---- 辅助 ----------------------------------------------------------------

    def _text(self, drawer, xy, content, size, color, bold=False, anchor=None):
        font = self._font(size, bold)
        draw_text(drawer, xy, content, font, color, size, anchor=anchor)

    def _font(self, size: int, bold: bool = False) -> FontType:
        """优先使用系统 Noto CJK（与视觉稿一致），失败时回退到插件字体。"""
        path = NOTO_BOLD if bold else NOTO_REGULAR
        try:
            return ImageFont.truetype(path, size, index=0 if bold else 3)
        except Exception:
            pass
        base = self._fonts.bold if bold else self._fonts.regular
        try:
            return base.font_variant(size=size)
        except AttributeError:
            return base

    def _ellipsis(self, text: str, size: int, max_chars: int) -> str:
        """昵称过长时截断，避免溢出卡片。"""
        cleaned = str(text).strip() or "小猪"
        limit = max(4, max_chars)
        if len(cleaned) <= limit:
            return cleaned
        return cleaned[: limit - 1] + "…"

    def _representative_image(self, entries, index: int) -> Image.Image | None:
        """取指定条目的头像：优先 QQ 头像，缺失/失败回退代表小猪图。

        缓存 key 带来源前缀，避免同一用户的 QQ 头像与小猪图互相覆盖。
        """
        if index >= len(entries):
            return None
        entry = entries[index]
        avatar_path = getattr(entry, "avatar_path", "")

        # 优先 QQ 头像
        if avatar_path:
            key = f"qq:{avatar_path}"
            if key in self._avatar_cache:
                cached = self._avatar_cache[key]
                return cached.copy() if cached is not None else None
            try:
                with Image.open(avatar_path) as source:
                    source = source.convert("RGBA")
                    source = source.resize((160, 160), Image.LANCZOS)
                    image = source.copy()
                self._avatar_cache[key] = image
                return image
            except Exception as exc:
                self._logger.warning("加载 QQ 头像失败：%s（%s）", avatar_path, exc)
                self._avatar_cache[key] = None

        # 回退：代表小猪图
        pig_id = entry.representative_pig_id
        if not pig_id:
            return None
        key = f"pig:{pig_id}"
        if key in self._avatar_cache:
            cached = self._avatar_cache[key]
            return cached.copy() if cached is not None else None
        path = self._repository.find_image(pig_id)
        if path is None:
            self._avatar_cache[key] = None
            return None
        try:
            with Image.open(path) as source:
                source = source.convert("RGBA")
                source.thumbnail((160, 160), Image.LANCZOS)
                image = source.copy()
        except Exception as exc:
            self._logger.warning("加载排行头像失败：%s（%s）", path, exc)
            self._avatar_cache[key] = None
            return None
        self._avatar_cache[key] = image
        return image

    def _save(self, canvas: Image.Image) -> Path | None:
        """写入临时 PNG 文件，由调用方负责清理。"""
        try:
            with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as handle:
                path = Path(handle.name)
            canvas.save(path, format="PNG")
        except Exception as exc:
            self._logger.error("排行榜合成图片失败：%s", exc)
            return None
        return path if path.exists() else None
