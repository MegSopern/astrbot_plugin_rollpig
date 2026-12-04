"""图鉴用例：汇总用户已解锁的小猪，供渲染与文字降级使用。"""

from __future__ import annotations

from dataclasses import dataclass

from .database import PigDatabase
from .repository import PigRepository


@dataclass(frozen=True, slots=True)
class AtlasEntry:
    """图鉴中的一只小猪。"""

    pig_id: str
    name: str
    unlocked: bool


@dataclass(frozen=True, slots=True)
class AtlasBoard:
    """一份可渲染的图鉴；``entries`` 只含当前页，统计字段仍是全局值。"""

    user_id: str
    nickname: str
    entries: list[AtlasEntry]
    unlocked: int
    total: int
    recent: list[str]
    recent_entries: list[AtlasEntry]  # 全局最近解锁条目，不受分页影响
    page: int = 1
    total_pages: int = 1
    page_size: int = 99

    @property
    def progress(self) -> float:
        """解锁进度（0~1）。"""
        return self.unlocked / self.total if self.total else 0.0


class AtlasService:
    """从共享的 SQLite 抽取记录构建图鉴；不关心消息层与渲染。"""

    def __init__(self, db: PigDatabase, repository: PigRepository) -> None:
        self._db = db
        self._repository = repository

    def build(
        self,
        user_id: str,
        nickname: str,
        recent_limit: int = 3,
        page: int = 1,
        page_size: int = 99,
    ) -> AtlasBoard:
        """构建指定用户的图鉴，按 ``page_size`` 分页（默认每页 99 只）。"""
        unlocked_pigs = self._db.collected_pigs_with_date(user_id)
        unlocked_ids = [pig_id for pig_id, _ in unlocked_pigs]
        unlocked_set = set(unlocked_ids)
        valid_ids = {pig.id for pig in self._repository.pigs}

        entries = [
            AtlasEntry(
                pig_id=pig.id,
                name=pig.name,
                unlocked=pig.id in unlocked_set,
            )
            for pig in self._repository.pigs
        ]
        # 已解锁排前、未解锁排后；组内保持图鉴原顺序（稳定排序）
        entries.sort(key=lambda entry: not entry.unlocked)

        # 最近解锁：按首次解锁日期取最后 N 只，且档案仍有效
        recent = [pig_id for pig_id, _ in unlocked_pigs[-recent_limit:] if pig_id in valid_ids]
        entry_by_id = {entry.pig_id: entry for entry in entries}
        recent_entries = [entry_by_id[pig_id] for pig_id in recent if pig_id in entry_by_id]

        # 网格每页最多 99 只（9 列 × 11 行），避免覆盖底部 footer / 越出画布。
        safe_page_size = max(1, page_size)
        total_pages = max(1, (len(entries) + safe_page_size - 1) // safe_page_size)
        current_page = min(max(1, page), total_pages)
        start = (current_page - 1) * safe_page_size
        page_entries = entries[start : start + safe_page_size]

        return AtlasBoard(
            user_id=user_id,
            nickname=nickname,
            entries=page_entries,
            unlocked=len(unlocked_set & valid_ids),
            total=len(entries),
            recent=recent,
            recent_entries=recent_entries,
            page=current_page,
            total_pages=total_pages,
            page_size=safe_page_size,
        )
