"""排行榜双列列表的容量与布局计算（纯函数，不依赖 Pillow）。

常量与 ``rank_renderer`` 共用，保证配置上限与画面容量来自同一处。
"""

from __future__ import annotations

import math
from dataclasses import dataclass

PODIUM_SHIFT = 160
PODIUM_BASE = 676 - PODIUM_SHIFT  # 516
LIST_TOP = PODIUM_BASE + 16  # 532
LIST_BOTTOM = 1222
LIST_GAP = 4
MIN_CARD_HEIGHT = 30
MAX_CARD_HEIGHT = 48

_AVAILABLE_HEIGHT = LIST_BOTTOM - LIST_TOP

# 在最小卡高 30、间距 4 时：20 行占 20*30 + 19*4 = 676px <= 690px，
# 21 行需要 21*30 + 20*4 = 710px > 690px，因此最多 20 行。
MAX_LIST_ROWS = (_AVAILABLE_HEIGHT + LIST_GAP) // (MIN_CARD_HEIGHT + LIST_GAP)
# 领奖台固定 3 人（与 rank_renderer._podium 对应） + 双列 × 每列 20 行。
MAX_RANK_ENTRIES = 3 + MAX_LIST_ROWS * 2  # 43


@dataclass(frozen=True, slots=True)
class RankListLayout:
    """双列榜单列表区的布局结果。

    ``rows`` 为每列行数；``visible_entries`` 为实际可绘制的列表条数；
    ``truncated`` 表示调用方传入的列表条目数大于可绘制容量。
    """

    rows: int
    card_height: int
    visible_entries: int
    truncated: bool

    def __post_init__(self) -> None:
        if self.rows < 0:
            raise ValueError("rows must be non-negative")
        if self.rows == 0:
            if (
                self.card_height != 0
                or self.visible_entries != 0
                or self.truncated
            ):
                raise ValueError(
                    "empty layout requires zero card_height/visible_entries and truncated=False"
                )
            return
        if self.rows > MAX_LIST_ROWS:
            raise ValueError("rows exceeds MAX_LIST_ROWS")
        if self.card_height <= 0:
            raise ValueError("card_height must be positive")
        expected_card_height = min(
            MAX_CARD_HEIGHT,
            (_AVAILABLE_HEIGHT - (self.rows - 1) * LIST_GAP) // self.rows,
        )
        if self.card_height != expected_card_height:
            raise ValueError(
                f"card_height must be {expected_card_height} for {self.rows} rows"
            )
        if not 0 <= self.visible_entries <= self.rows * 2:
            raise ValueError("visible_entries out of range")
        if self.total_height > _AVAILABLE_HEIGHT:
            raise ValueError("layout exceeds available height")

    @property
    def total_height(self) -> int:
        """列表区总高度（含行间距）；无条目时为 0。"""
        if self.rows == 0:
            return 0
        return self.rows * self.card_height + (self.rows - 1) * LIST_GAP


def plan_rank_list_layout(entry_count: int) -> RankListLayout:
    """按可用画布高度规划双列榜单布局。

    ``entry_count`` 是列表区条目数（即 ``board.entries[3:]`` 的长度）。
    超出容量的条目会被截掉（调用方应在页脚与日志中提示），而不是在绘制
    循环中按行 ``break`` 造成名次空洞。
    """
    if isinstance(entry_count, bool) or not isinstance(entry_count, int):
        raise TypeError("entry_count must be int")
    if entry_count <= 0:
        return RankListLayout(rows=0, card_height=0, visible_entries=0, truncated=False)

    rows = min(math.ceil(entry_count / 2), MAX_LIST_ROWS)
    card_height = min(
        MAX_CARD_HEIGHT,
        (_AVAILABLE_HEIGHT - (rows - 1) * LIST_GAP) // rows,
    )
    visible_entries = min(entry_count, rows * 2)
    return RankListLayout(
        rows=rows,
        card_height=card_height,
        visible_entries=visible_entries,
        truncated=visible_entries < entry_count,
    )
