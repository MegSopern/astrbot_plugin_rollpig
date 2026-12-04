"""QQ 头像预取与本地缓存。

排行榜渲染前批量拉取用户 QQ 头像，渲染器只读本地文件，避免在网络 I/O 上阻塞。
缓存放在插件数据目录下（与 rollpig.db 平级），属于运行时数据而非临时产物。
下载失败时静默跳过，由渲染器回退到原来的代表小猪图。
"""

from __future__ import annotations

import asyncio
import time
from pathlib import Path
from typing import Iterable

try:
    import aiohttp
except ImportError:  # pragma: no cover - 环境缺 aiohttp 时禁用头像功能
    aiohttp = None  # type: ignore[assignment]

AVATAR_URL = "https://q1.qlogo.cn/g?b=qq&nk={qq}&s=640"
CACHE_TTL = 7 * 24 * 3600  # 7 天，用户换头像后最多一周刷新
REQUEST_TIMEOUT = 8
MAX_CONCURRENT = 6


class AvatarCache:
    """QQ 头像磁盘缓存 + 异步批量预取。"""

    def __init__(self, cache_dir: Path, logger) -> None:
        self._dir = cache_dir
        self._logger = logger
        self._dir.mkdir(parents=True, exist_ok=True)

    def path_for(self, user_id: str) -> Path | None:
        """把用户 ID 映射到缓存文件；非纯数字（非 QQ 号）返回 None。"""
        qq = str(user_id).strip()
        if not qq.isdigit():
            return None
        return self._dir / f"{qq}.jpg"

    def _is_fresh(self, path: Path) -> bool:
        """缓存文件存在、非空且未过期。"""
        try:
            return (
                path.exists()
                and path.stat().st_size > 0
                and time.time() - path.stat().st_mtime < CACHE_TTL
            )
        except OSError:
            return False

    async def prefetch(self, user_ids: Iterable[str]) -> dict[str, Path]:
        """并发预取头像，返回 ``user_id -> 本地路径`` 的映射（失败的条目不返回）。"""
        if aiohttp is None:
            return {}

        unique_ids = list(dict.fromkeys(str(uid) for uid in user_ids))
        result: dict[str, Path] = {}
        to_fetch: list[tuple[str, Path]] = []

        for uid in unique_ids:
            path = self.path_for(uid)
            if path is None:
                continue
            if self._is_fresh(path):
                result[uid] = path
            else:
                to_fetch.append((uid, path))

        if to_fetch:
            semaphore = asyncio.Semaphore(MAX_CONCURRENT)
            timeout = aiohttp.ClientTimeout(total=REQUEST_TIMEOUT)
            try:
                async with aiohttp.ClientSession(timeout=timeout) as session:
                    await asyncio.gather(
                        *(
                            self._fetch_one(session, semaphore, uid, path)
                            for uid, path in to_fetch
                        )
                    )
            except Exception as exc:
                self._logger.warning("QQ 头像批量预取异常：%s", exc)

            for uid, path in to_fetch:
                if self._is_fresh(path):
                    result[uid] = path

        return result

    async def _fetch_one(
        self, session, semaphore: asyncio.Semaphore, uid: str, path: Path
    ) -> None:
        """下载单个头像；失败只记日志，不抛异常。"""
        async with semaphore:
            try:
                async with session.get(AVATAR_URL.format(qq=uid)) as response:
                    if response.status != 200:
                        return
                    data = await response.read()
                if not data:
                    return
                path.write_bytes(data)
            except Exception as exc:
                self._logger.warning("QQ 头像下载失败（%s）：%s", uid, exc)
