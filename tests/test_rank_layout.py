"""排行榜配置上限与双列列表布局的单元测试。"""

from __future__ import annotations

import json
import logging
import math
import unittest
from pathlib import Path

from rollpig.config import PluginSettings
from rollpig.rank_layout import (
    LIST_BOTTOM,
    LIST_GAP,
    LIST_TOP,
    MAX_CARD_HEIGHT,
    MAX_LIST_ROWS,
    MAX_RANK_ENTRIES,
    MIN_CARD_HEIGHT,
    RankListLayout,
    plan_rank_list_layout,
)
from rollpig.rank_renderer import RankRenderer


class RankLayoutTest(unittest.TestCase):
    def test_boundaries(self) -> None:
        # entry_count 是列表区条数（board.entries[3:] 的长度），括号内为含领奖台的总人数
        cases = {
            0: (0, 0, 0, False),  # 总条目 <= 3
            23: (12, 48, 23, False),  # 总 26
            26: (13, 48, 26, False),  # 总 29
            39: (20, 30, 39, False),  # 总 42
            40: (20, 30, 40, False),  # 总 43
            41: (20, 30, 40, True),  # 总 44
            42: (20, 30, 40, True),  # 总 45
            43: (20, 30, 40, True),  # 总 46
            44: (20, 30, 40, True),  # 总 47
            47: (20, 30, 40, True),  # 总 50
            100: (20, 30, 40, True),  # 总 103
        }
        for entry_count, expected in cases.items():
            layout = plan_rank_list_layout(entry_count)
            self.assertEqual(
                (
                    layout.rows,
                    layout.card_height,
                    layout.visible_entries,
                    layout.truncated,
                ),
                expected,
                msg=f"entry_count={entry_count}",
            )

    def test_all_counts_fit_canvas(self) -> None:
        self.assertEqual(
            MAX_LIST_ROWS,
            (LIST_BOTTOM - LIST_TOP + LIST_GAP) // (MIN_CARD_HEIGHT + LIST_GAP),
        )
        self.assertEqual(MAX_RANK_ENTRIES, 43)
        for entry_count in range(101):
            layout = plan_rank_list_layout(entry_count)
            self.assertLessEqual(LIST_TOP + layout.total_height, LIST_BOTTOM)
            self.assertEqual(layout.visible_entries, min(entry_count, layout.rows * 2))
            self.assertEqual(layout.truncated, layout.visible_entries < entry_count)

    def test_matches_legacy_formula_within_capacity(self) -> None:
        available = LIST_BOTTOM - LIST_TOP
        for entry_count in range(1, 41):
            layout = plan_rank_list_layout(entry_count)
            legacy_rows = math.ceil(entry_count / 2)
            legacy_card = min(
                MAX_CARD_HEIGHT,
                max(
                    MIN_CARD_HEIGHT,
                    int((available - (legacy_rows - 1) * 4) / legacy_rows),
                ),
            )
            self.assertEqual(layout.rows, legacy_rows)
            self.assertEqual(layout.card_height, legacy_card)
            self.assertEqual(layout.visible_entries, entry_count)

    def test_visible_ranks_are_contiguous(self) -> None:
        for entry_count in list(range(101)) + [41]:
            layout = plan_rank_list_layout(entry_count)
            visible = []
            for col in range(2):
                for row in range(layout.rows):
                    index = col * layout.rows + row
                    if index >= layout.visible_entries:
                        break
                    visible.append(index + 4)
            self.assertEqual(
                visible,
                list(range(4, 4 + layout.visible_entries)),
                msg=f"entry_count={entry_count}",
            )
        # 总 44（list 41）时只展示 04..43，第 44 名不出现且没有空洞。
        layout = plan_rank_list_layout(41)
        drawn = [index + 4 for index in range(layout.visible_entries)]
        self.assertIn(43, drawn)
        self.assertNotIn(44, drawn)

    def test_empty_list_returns_empty_layout(self) -> None:
        renderer = RankRenderer(
            repository=None,  # type: ignore[arg-type]
            fonts=None,  # type: ignore[arg-type]
            metrics=None,
            logger=logging.getLogger(__name__),
        )
        layout = renderer._list(None, [])  # type: ignore[arg-type]
        self.assertEqual(layout, RankListLayout(0, 0, 0, False))

    def test_invalid_layout_rejected(self) -> None:
        invalid = [
            (0, 48, 0, False),
            (12, 47, 23, False),
            (20, 31, 40, False),
            (20, 48, 40, False),
            (21, 30, 40, True),
        ]
        for args in invalid:
            with self.assertRaises(ValueError, msg=str(args)):
                RankListLayout(*args)

    def test_invalid_entry_count_types(self) -> None:
        for bad in ("x", True, 40.0, None):
            with self.assertRaises(TypeError, msg=repr(bad)):
                plan_rank_list_layout(bad)  # type: ignore[arg-type]


class PluginSettingsTest(unittest.TestCase):
    def test_rank_limit_default_and_values(self) -> None:
        self.assertEqual(PluginSettings.from_mapping({}).rank_limit, 26)
        cases = {
            26: (26, False),
            43: (43, False),
            43.0: (43, False),
            43.9: (43, True),
            44: (43, True),
            50: (43, True),
            0: (26, False),
            -1: (26, False),
            "abc": (26, False),
            "50": (26, False),
            None: (26, False),
            True: (26, False),
            False: (26, False),
            float("nan"): (26, False),
            float("inf"): (26, False),
            float("-inf"): (26, False),
            50.0: (43, True),
            50.5: (43, True),
        }
        for value, (expected_limit, expected_clamped) in cases.items():
            settings = PluginSettings.from_mapping({"rank_limit": value})
            self.assertEqual(settings.rank_limit, expected_limit, msg=repr(value))
            self.assertEqual(
                settings.rank_limit_clamped, expected_clamped, msg=repr(value)
            )

    def test_schema_slider_matches_max(self) -> None:
        schema_path = Path(__file__).resolve().parents[1] / "_conf_schema.json"
        schema = json.loads(schema_path.read_text("utf-8"))
        self.assertEqual(schema["rank_limit"]["slider"]["max"], 43)
        self.assertEqual(schema["rank_limit"]["default"], 26)


if __name__ == "__main__":
    unittest.main()
