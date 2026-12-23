"""插件配置的不可变值对象。"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Iterable, Mapping

from .rank_layout import MAX_RANK_ENTRIES


@dataclass(frozen=True, slots=True)
class PluginSettings:
    """插件运行期所需配置（构造后不可变，便于跨协程共享）。

    由 ``_conf_schema.json`` 的配置字典与全局管理员列表装配，业务层只依赖本对象，
    不再直接读取裸 dict。
    """

    at_view_pig: bool
    at_reply_user: bool
    wake_free_trigger: bool
    daily_draw_limit: int
    pity_streak: int
    pity_weight_factor: float
    rank_limit: int
    disabled_pig_ids: tuple[str, ...]
    admin_ids: tuple[str, ...]
    rank_limit_clamped: bool = False

    @classmethod
    def from_mapping(
        cls,
        config: Mapping[str, Any],
        admin_ids: Iterable[Any] = (),
    ) -> PluginSettings:
        """由插件配置字典构造配置对象，缺失或非法值回退默认。"""
        raw_rank_limit = config.get("rank_limit", 26)
        requested_rank_limit = _positive_int(raw_rank_limit, 26)
        rank_limit_over = (
            not _is_bool(raw_rank_limit)
            and _finite(raw_rank_limit)
            and raw_rank_limit > MAX_RANK_ENTRIES
        )
        return cls(
            at_view_pig=bool(config.get("at_view_pig", False)),
            at_reply_user=bool(config.get("at_reply_user", True)),
            wake_free_trigger=bool(config.get("wake_free_trigger", False)),
            daily_draw_limit=_positive_int(config.get("daily_draw_limit", 1), 1),
            pity_streak=_nonnegative_int(config.get("pity_streak", 3), 3),
            pity_weight_factor=_nonnegative_float(config.get("pity_weight_factor", 0.5), 0.5),
            rank_limit=min(requested_rank_limit, MAX_RANK_ENTRIES),
            disabled_pig_ids=_string_tuple(config.get("disabled_pig_ids", ())),
            admin_ids=tuple(str(item) for item in admin_ids),
            rank_limit_clamped=rank_limit_over,
        )

    def is_admin(self, user_id: str) -> bool:
        """判断用户是否属于全局管理员。"""
        return user_id in self.admin_ids


def _string_tuple(value: Any) -> tuple[str, ...]:
    """把配置里的 id 列表转成去空、去重的字符串元组。"""
    if isinstance(value, (str, bytes, Mapping)) or not isinstance(value, Iterable):
        return ()
    result: list[str] = []
    seen: set[str] = set()
    for item in value:
        text = str(item).strip()
        if text and text not in seen:
            seen.add(text)
            result.append(text)
    return tuple(result)


def _is_bool(value: Any) -> bool:
    """bool 是 int 的子类，但配置里 True/False 不该被当成 1/0。"""
    return isinstance(value, bool)


def _finite(value: Any) -> bool:
    """过滤 inf/nan，避免进入随机加权后抛 ValueError。"""
    if isinstance(value, bool):
        return False
    if isinstance(value, int):
        return True
    return isinstance(value, float) and math.isfinite(value)


def _positive_int(value: Any, default: int) -> int:
    """把配置转成正整数；非法值回退默认值。

    bool 优先排除；仅接受有限 int/float（float 用 int() 截断，非四舍五入）；
    字符串数字（如 "50"）、None、nan/inf 均视为非法并回退 default。
    """
    if _is_bool(value) or not _finite(value):
        return default
    try:
        result = int(value)
    except (TypeError, ValueError, OverflowError):
        return default
    return result if result > 0 else default


def _nonnegative_int(value: Any, default: int) -> int:
    """把配置转成非负整数；非法值回退默认值。0 用于关闭保底。"""
    if _is_bool(value) or not _finite(value):
        return default
    try:
        result = int(value)
    except (TypeError, ValueError, OverflowError):
        return default
    return result if result >= 0 else default


def _nonnegative_float(value: Any, default: float) -> float:
    """把配置转成非负有限浮点数；非法值回退默认值。"""
    if _is_bool(value) or not _finite(value):
        return default
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError):
        return default
    return result if result >= 0 else default
