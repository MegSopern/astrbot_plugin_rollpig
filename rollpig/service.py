"""抽取用例：按每日次数上限发放，达上限则展示当天最后一次结果。"""

from __future__ import annotations

import random
import threading
from datetime import date
from typing import Callable, Sequence

from .config import PluginSettings
from .database import DrawOutcome, PigDatabase
from .models import Pig
from .repository import PigRepository


class RollPigService:
    """「今日小猪」业务用例：每日可配置次数 + A+B 可配置保底。

    时间源与随机源均可注入，便于测试每日刷新与保底逻辑。
    """

    def __init__(
        self,
        db: PigDatabase,
        repository: PigRepository,
        settings: PluginSettings,
        *,
        rng: random.Random | None = None,
        clock: Callable[[], date] | None = None,
    ) -> None:
        self._db = db
        self._repository = repository
        self._settings = settings
        self._rng = rng or random.Random()
        self._clock = clock or date.today
        # 把「计数 → 决策 → 写库 → 推进保底」整段串行化，避免同一用户并发抽取时
        # 次数上限被绕过、保底状态与抽取记录不一致。
        self._draw_lock = threading.RLock()

    def draw(self, user_id: str, group_id: str = "", nickname: str = "") -> Pig | None:
        """为用户抽取小猪；当天已达次数上限则展示最后一次结果，资源为空时返回 ``None``。"""
        with self._draw_lock:
            today = self._clock().isoformat()
            used = self._db.count_draws_on(user_id, today)
            if used >= self._settings.daily_draw_limit:
                cached = self._db.latest_draw(user_id, today)
                if cached is not None:
                    pig = self._repository.find_by_id(cached.pig_id)
                    return pig if pig is not None else self._any_pig()

            pigs = self._repository.pigs
            if not pigs:
                return None

            outcome = self._decide(user_id, pigs)
            pig = self._repository.find_by_id(outcome.pig_id)
            if pig is None:
                return None

            # 昵称兜底：QQ 昵称有时取不到（ sender_name 为空 / 代抽目标无历史昵称），
            # 空昵称入库会导致排行榜与图鉴只能回退显示「用户XXXX」。
            # 写入前统一给可读默认值，保证每条记录都有昵称。
            safe_nickname = (nickname or "").strip() or f"用户{user_id[-4:]}"
            record = self._db.insert_draw(
                user_id=user_id,
                group_id=group_id,
                pig_id=pig.id,
                draw_date=today,
                nickname=safe_nickname,
                is_new=outcome.is_new,
            )
            if record is None:
                # 写库失败（唯一键冲突/磁盘异常）：不推进保底、不返回猪，
                # 避免出现「用户看到结果但无记录」的幽灵抽取。
                return None
            self._db.set_streak(user_id, outcome.repeat_streak)
            return pig

    def _decide(self, user_id: str, pigs: Sequence[Pig]) -> DrawOutcome:
        """按配置决定本次抽取结果（不写库，便于单测）。"""
        collected = self._db.collected_pig_ids(user_id)
        streak = self._db.get_streak(user_id)

        if self._settings.pity_streak <= 0:
            # 保底关闭时不累积连线，避免重开保底首抽被历史 streak 强制出新
            pig = self._rng.choice(pigs)
            return DrawOutcome(
                pig_id=pig.id,
                is_new=pig.id not in collected,
                repeat_streak=0,
                forced_new=False,
            )

        uncollected = [pig for pig in pigs if pig.id not in collected]
        threshold = self._settings.pity_streak
        forced = bool(uncollected) and streak >= threshold
        if forced:
            pig = self._rng.choice(uncollected)
        elif self._settings.pity_weight_factor > 0 and uncollected:
            weights = [
                1.0 + streak * self._settings.pity_weight_factor
                if pig.id not in collected else 1.0
                for pig in pigs
            ]
            pig = self._rng.choices(pigs, weights=weights, k=1)[0]
        else:
            pig = self._rng.choice(pigs)

        is_new = pig.id not in collected
        return DrawOutcome(
            pig_id=pig.id,
            is_new=is_new,
            repeat_streak=0 if is_new else streak + 1,
            forced_new=forced,
        )

    def _any_pig(self) -> Pig | None:
        """缓存记录指向失效档案时，回退到任意一只可用的小猪。"""
        pigs = self._repository.pigs
        return pigs[0] if pigs else None
