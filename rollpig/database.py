"""SQLite 持久化：小猪抽取历史、保底计数与排行聚合。

所有数据落在 AstrBot 的插件数据目录（``data/plugin_data/<plugin>/``），
由调用方通过 ``StarTools.get_data_dir`` 计算后传入路径。
"""

from __future__ import annotations

import sqlite3
import threading
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence


@dataclass(frozen=True, slots=True)
class DrawRecord:
    """一条抽取记录。"""

    id: int
    user_id: str
    group_id: str
    pig_id: str
    draw_date: str
    nickname: str
    is_new: bool
    draw_seq: int
    created_at: str


@dataclass(frozen=True, slots=True)
class RankEntry:
    """排行榜单行：用户、去重种类数、代表小猪 ID 与 QQ 头像路径。"""

    user_id: str
    nickname: str
    species: int
    representative_pig_id: str
    avatar_path: str = ""  # 预取的 QQ 头像本地路径，空串表示回退到代表小猪图


@dataclass(frozen=True, slots=True)
class DrawOutcome:
    """一次抽取的判定结果。"""

    pig_id: str
    is_new: bool
    repeat_streak: int
    forced_new: bool


SCHEMA = """
CREATE TABLE IF NOT EXISTS draws (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id      TEXT NOT NULL,
    group_id     TEXT NOT NULL DEFAULT '',
    pig_id       TEXT NOT NULL,
    draw_date    TEXT NOT NULL,
    nickname     TEXT NOT NULL DEFAULT '',
    is_new       INTEGER NOT NULL DEFAULT 0,
    draw_seq     INTEGER NOT NULL DEFAULT 1,
    created_at   TEXT NOT NULL,
    UNIQUE(user_id, draw_date, draw_seq)
);
CREATE INDEX IF NOT EXISTS idx_draws_user ON draws(user_id);
CREATE INDEX IF NOT EXISTS idx_draws_group_date ON draws(group_id, draw_date);
CREATE INDEX IF NOT EXISTS idx_draws_user_pig ON draws(user_id, pig_id);

CREATE TABLE IF NOT EXISTS pity_state (
    user_id       TEXT PRIMARY KEY,
    repeat_streak INTEGER NOT NULL DEFAULT 0
);
"""

LEGACY_FILE_NAME = "rollpig_today.json"


def purge_legacy_json(data_dir: Path, logger) -> None:
    """启动时清理旧版当日 JSON；历史数据不迁移，统一使用 SQLite。"""
    legacy_path = data_dir / LEGACY_FILE_NAME
    if not legacy_path.exists():
        return
    try:
        legacy_path.unlink()
        logger.info("已删除旧版数据文件：%s", legacy_path)
    except OSError as exc:
        logger.warning("旧版数据文件删除失败：%s（%s）", legacy_path, exc)


class PigDatabase:
    """封装 SQLite 连接与查询；所有方法对连接异常不吞错，由上层决定降级。

    连接以 ``check_same_thread=False`` 共享，因此用 ``RLock`` 把每次访问
    （含事务的提交/回滚）串行化，避免 A 线程的事务被 B 线程误提交/回滚。
    """

    def __init__(self, path: Path, logger) -> None:
        self._path = path
        self._logger = logger
        self._lock = threading.RLock()
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self._path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        # 并发写入时最多等待 5s 拿锁，避免多进程/多线程下立即抛 database is locked
        self._conn.execute("PRAGMA busy_timeout = 5000")
        with self._lock, self._conn:
            self._conn.executescript(SCHEMA)

    def close(self) -> None:
        """关闭连接（插件卸载时调用）。"""
        with self._lock:
            self._conn.close()

    # ---- 写入 ----------------------------------------------------------------

    def get_draws(self, user_id: str, day: str) -> list[DrawRecord]:
        """读取用户当天全部抽取记录（按抽取顺序）。"""
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM draws WHERE user_id = ? AND draw_date = ? ORDER BY draw_seq ASC",
                (user_id, day),
            ).fetchall()
        return [self._to_record(row) for row in rows]

    def latest_draw(self, user_id: str, day: str) -> DrawRecord | None:
        """读取用户当天最后一次抽取记录（用于「今日小猪」展示）。"""
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM draws WHERE user_id = ? AND draw_date = ? ORDER BY draw_seq DESC LIMIT 1",
                (user_id, day),
            ).fetchone()
        return self._to_record(row) if row is not None else None

    def count_draws_on(self, user_id: str, day: str) -> int:
        """用户当天已抽取次数。"""
        with self._lock:
            row = self._conn.execute(
                "SELECT COUNT(*) AS n FROM draws WHERE user_id = ? AND draw_date = ?",
                (user_id, day),
            ).fetchone()
        return int(row["n"]) if row is not None else 0

    def insert_draw(
        self,
        user_id: str,
        group_id: str,
        pig_id: str,
        draw_date: str,
        nickname: str,
        is_new: bool,
        created_at: str | None = None,
        draw_seq: int | None = None,
    ) -> DrawRecord | None:
        """插入抽取记录；同一天序号重复时返回 ``None``。

        ``draw_seq`` 不传时在事务内用 ``MAX(draw_seq)+1`` 原子取号，
        与 INSERT 同一条语句，避免「先 COUNT 再 INSERT」的竞态。
        """
        stamp = created_at or datetime.now().isoformat(timespec="seconds")
        head = (user_id, group_id, pig_id, draw_date, nickname, int(is_new))
        # 显式指定序号走固定 INSERT；否则走原子取号
        if draw_seq is not None:
            sql = (
                "INSERT INTO draws(user_id, group_id, pig_id, draw_date, nickname, is_new, draw_seq, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)"
            )
            params = head + (int(draw_seq), stamp)
        else:
            sql = (
                "INSERT INTO draws(user_id, group_id, pig_id, draw_date, nickname, is_new, draw_seq, created_at) "
                "SELECT ?, ?, ?, ?, ?, ?, COALESCE(MAX(draw_seq), 0) + 1, ? "
                "FROM draws WHERE user_id = ? AND draw_date = ?"
            )
            params = head + (stamp, user_id, draw_date)
        with self._lock:
            try:
                with self._conn:
                    cursor = self._conn.execute(sql, params)
                    row = self._conn.execute(
                        "SELECT * FROM draws WHERE id = ?", (cursor.lastrowid,)
                    ).fetchone()
            except sqlite3.IntegrityError:
                return None
        return self._to_record(row) if row is not None else None

    def get_streak(self, user_id: str) -> int:
        """读取连续抽到已收集猪的次数。"""
        with self._lock:
            row = self._conn.execute(
                "SELECT repeat_streak FROM pity_state WHERE user_id = ?", (user_id,)
            ).fetchone()
        return int(row["repeat_streak"]) if row is not None else 0

    def set_streak(self, user_id: str, streak: int) -> None:
        """写入连续重复次数。"""
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO pity_state(user_id, repeat_streak) VALUES (?, ?) "
                "ON CONFLICT(user_id) DO UPDATE SET repeat_streak = excluded.repeat_streak",
                (user_id, int(streak)),
            )

    # ---- 查询 ----------------------------------------------------------------

    def collected_pig_ids(self, user_id: str) -> set[str]:
        """用户已收集的小猪 ID 集合。"""
        with self._lock:
            rows = self._conn.execute(
                "SELECT DISTINCT pig_id FROM draws WHERE user_id = ?", (user_id,)
            ).fetchall()
        return {str(row["pig_id"]) for row in rows}

    def collected_pigs_with_date(self, user_id: str) -> list[tuple[str, str]]:
        """用户已收集的小猪及首次解锁日期，按首次解锁时间升序。"""
        with self._lock:
            rows = self._conn.execute(
                "SELECT pig_id, MIN(draw_date) AS first_day FROM draws "
                "WHERE user_id = ? GROUP BY pig_id ORDER BY first_day ASC, pig_id ASC",
                (user_id,),
            ).fetchall()
        return [(str(row["pig_id"]), str(row["first_day"])) for row in rows]

    def global_ranking(self, limit: int) -> list[RankEntry]:
        """全局榜：按去重种类数降序。"""
        with self._lock:
            rows = self._conn.execute(
                "SELECT user_id, nickname, COUNT(DISTINCT pig_id) AS species "
                "FROM draws GROUP BY user_id ORDER BY species DESC, user_id ASC LIMIT ?",
                (limit,),
            ).fetchall()
        return [self._to_entry(row) for row in rows]

    def group_ranking(self, group_id: str, limit: int) -> list[RankEntry]:
        """群内榜：按去重种类数降序。"""
        with self._lock:
            rows = self._conn.execute(
                "SELECT user_id, nickname, COUNT(DISTINCT pig_id) AS species "
                "FROM draws WHERE group_id = ? GROUP BY user_id "
                "ORDER BY species DESC, user_id ASC LIMIT ?",
                (group_id, limit),
            ).fetchall()
        return [self._to_entry(row) for row in rows]

    def representative_pigs(self, user_ids: Sequence[str]) -> dict[str, str]:
        """批量取每个用户最近一次抽到的小猪 ID，作为头像。"""
        if not user_ids:
            return {}
        placeholders = ",".join("?" for _ in user_ids)
        with self._lock:
            rows = self._conn.execute(
                f"SELECT user_id, pig_id FROM draws WHERE user_id IN ({placeholders}) "
                "ORDER BY draw_date DESC, id DESC",
                tuple(user_ids),
            ).fetchall()
        result: dict[str, str] = {}
        for row in rows:
            uid = str(row["user_id"])
            if uid not in result:
                result[uid] = str(row["pig_id"])
        return result

    def latest_nickname(self, user_id: str) -> str:
        """读取用户最近一次记录的昵称（查他人图鉴时用）。"""
        with self._lock:
            row = self._conn.execute(
                "SELECT nickname FROM draws WHERE user_id = ? AND nickname != '' "
                "ORDER BY draw_date DESC, id DESC LIMIT 1",
                (user_id,),
            ).fetchone()
        return str(row["nickname"]) if row is not None else ""

    def count_users(self) -> int:
        """参与排行的用户数（有抽取记录即可）。"""
        with self._lock:
            row = self._conn.execute("SELECT COUNT(DISTINCT user_id) AS n FROM draws").fetchone()
        return int(row["n"]) if row is not None else 0

    def count_group_users(self, group_id: str) -> int:
        """群内参与排行的用户数。"""
        with self._lock:
            row = self._conn.execute(
                "SELECT COUNT(DISTINCT user_id) AS n FROM draws WHERE group_id = ?",
                (group_id,),
            ).fetchone()
        return int(row["n"]) if row is not None else 0

    def count_draws(self) -> int:
        """抽取记录总数（自检用）。"""
        with self._lock:
            row = self._conn.execute("SELECT COUNT(*) AS n FROM draws").fetchone()
        return int(row["n"]) if row is not None else 0

    # ---- 内部 ----------------------------------------------------------------

    @staticmethod
    def _to_record(row: Mapping[str, Any]) -> DrawRecord:
        return DrawRecord(
            id=int(row["id"]),
            user_id=str(row["user_id"]),
            group_id=str(row["group_id"]),
            pig_id=str(row["pig_id"]),
            draw_date=str(row["draw_date"]),
            nickname=str(row["nickname"]),
            is_new=bool(row["is_new"]),
            draw_seq=int(row["draw_seq"]),
            created_at=str(row["created_at"]),
        )

    @staticmethod
    def _to_entry(row: Mapping[str, Any]) -> RankEntry:
        return RankEntry(
            user_id=str(row["user_id"]),
            nickname=str(row["nickname"]),
            species=int(row["species"]),
            representative_pig_id="",
        )
