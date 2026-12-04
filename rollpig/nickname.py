"""QQ 昵称查询。

@他人代抽时通过 bot API 查一次目标昵称（优先群名片，其次 QQ 昵称），
随抽取记录写入 SQLite。排行榜直接读库里的昵称，无需渲染时批量查询。

本模块不依赖 AstrBot 类型：``bot_client`` 只需提供异步
``call_action(action: str, **kwargs)`` 方法（aiocqhttp 的 CQHttp 即满足）。
"""

from __future__ import annotations

from typing import Any


async def fetch_nickname(
    bot_client: Any, user_id: str, group_id: str = "", logger=None
) -> str:
    """查用户昵称：群聊优先群名片，取不到退 QQ 昵称；失败返回空串。

    返回空串时由调用方决定是否回退到数据库已有昵称。
    """
    if bot_client is None or not str(user_id).isdigit():
        return ""
    uid = int(user_id)

    # 群聊优先群名片
    if group_id:
        info = await _safe_call(bot_client, "get_group_member_info",
                                group_id=group_id, user_id=uid, no_cache=False, logger=logger)
        nickname = (info.get("card") or info.get("nickname") or "").strip() if info else ""
        if nickname:
            return nickname

    # 退 QQ 昵称
    info = await _safe_call(bot_client, "get_stranger_info",
                            user_id=uid, no_cache=False, logger=logger)
    return (info.get("nick") or info.get("nickname") or "").strip() if info else ""


async def _safe_call(bot_client: Any, action: str, logger=None, **kwargs) -> dict | None:
    """调用 bot API：优先直接方法（event.bot.get_xxx），回退 call_action。

    兼容两种返回形态：直接返回 data 字典，或 ``{"data": {...}}`` 包装。
    任何异常都吞掉并返回 None，由调用方走下一级昵称来源。
    """
    response = None
    try:
        method = getattr(bot_client, action, None)
        if callable(method):
            response = await method(**kwargs)
        elif hasattr(bot_client, "call_action"):
            response = await bot_client.call_action(action=action, **kwargs)
    except Exception as exc:
        if logger:
            logger.debug("bot API %s 调用失败：%s", action, exc)
        return None

    if isinstance(response, dict):
        data = response.get("data")
        return data if isinstance(data, dict) else response
    return None
