"""排行榜用例：聚合排名数据并补齐展示所需的头像与昵称。"""

from __future__ import annotations

from dataclasses import dataclass, replace

from .avatar import AvatarCache
from .database import PigDatabase, RankEntry
from .repository import PigRepository


@dataclass(frozen=True, slots=True)
class RankBoard:
    """一份可渲染的榜单。"""

    entries: list[RankEntry]
    scope_label: str
    title: str = "小猪排行"  # 出图大标题；群榜为「小猪群排行」
    total: int = 0  # 参与排行的总人数，用于截断提示


class RankingService:
    """提供全局榜与群内榜；只做查询与展示字段补齐，不触碰消息层。"""

    def __init__(self, db: PigDatabase, repository: PigRepository, limit: int) -> None:
        self._db = db
        self._repository = repository
        self._limit = limit

    def global_board(self) -> RankBoard:
        """全场景可用的全局榜。"""
        entries = self._db.global_ranking(self._limit)
        return RankBoard(self._decorate(entries), "全体排行", total=self._db.count_users())

    def group_board(self, group_id: str) -> RankBoard:
        """指定群内的排行榜。"""
        entries = self._db.group_ranking(group_id, self._limit)
        return RankBoard(
            self._decorate(entries),
            "本群排行",
            title="小猪群排行",
            total=self._db.count_group_users(group_id),
        )

    async def attach_avatars(self, board: RankBoard, cache: AvatarCache) -> RankBoard:
        """渲染前异步预取 QQ 头像并填入条目；失败条目保持空路径由渲染器回退。"""
        paths = await cache.prefetch(entry.user_id for entry in board.entries)
        entries = [
            replace(entry, avatar_path=str(paths[entry.user_id]))
            if entry.user_id in paths
            else entry
            for entry in board.entries
        ]
        return RankBoard(entries, board.scope_label, title=board.title, total=board.total)

    def _decorate(self, entries: list[RankEntry]) -> list[RankEntry]:
        """补上代表小猪头像与缺省昵称。"""
        user_ids = [entry.user_id for entry in entries]
        pigs = self._db.representative_pigs(user_ids)
        decorated: list[RankEntry] = []
        for entry in entries:
            # GROUP BY 取到的 nickname 可能是组内任意一行（多为旧昵称），
            # 用最新一条记录的用户名覆盖，保证榜单与图鉴展示一致。
            latest = self._db.latest_nickname(entry.user_id)
            nickname = (latest or entry.nickname).strip() or f"用户{entry.user_id[-4:]}"
            pig_id = pigs.get(entry.user_id, "")
            if pig_id and self._repository.find_by_id(pig_id) is None:
                pig_id = ""
            decorated.append(
                RankEntry(
                    user_id=entry.user_id,
                    nickname=nickname,
                    species=entry.species,
                    representative_pig_id=pig_id,
                )
            )
        return decorated
