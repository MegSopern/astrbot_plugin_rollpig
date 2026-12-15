"""小猪档案仓库：合并内置资源与用户自定义档案，并按 id 检索图片。"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any, Iterable, Mapping

from .models import Pig

IMAGE_EXTENSIONS: tuple[str, ...] = ("png", "jpg", "jpeg", "webp", "gif")


def ensure_user_pigs_layout(user_dir: Path, logger) -> None:
    """首次加载时创建用户层目录与空档案文件，已存在的内容保持不变。

    目录与 ``pig.json`` 分开处理，避免用户删了档案文件却又想保留图片时
    被重建覆盖；写入采用临时文件 + 原子替换，防止中途失败留下半个 JSON。
    """
    try:
        (user_dir / "image").mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        logger.warning("创建自定义小猪图片目录失败：%s（%s）", user_dir / "image", exc)

    catalog = user_dir / "pig.json"
    if catalog.exists():
        return
    temporary_path: Path | None = None
    try:
        user_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=user_dir,
            prefix=f".{catalog.name}.",
            suffix=".tmp",
            delete=False,
        ) as temporary_file:
            temporary_path = Path(temporary_file.name)
            json.dump([], temporary_file, ensure_ascii=False, indent=2)
            temporary_file.flush()
            os.fsync(temporary_file.fileno())
        os.replace(temporary_path, catalog)
        temporary_path = None
    except OSError as exc:
        logger.warning("创建自定义小猪档案失败：%s（%s）", catalog, exc)
    finally:
        if temporary_path is not None:
            try:
                temporary_path.unlink(missing_ok=True)
            except OSError as exc:
                logger.warning("清理自定义小猪临时档案失败：%s（%s）", temporary_path, exc)


class PigRepository:
    """只读档案仓库：内置层 + 用户层按 id 合并。

    内置层来自插件包 ``resource/``，用户层来自数据目录 ``user_pigs/``。
    同 id 的用户条目覆盖内置条目，新 id 追加到末尾，内置相对顺序不变；
    黑名单按 id 从结果中剔除。用户层文件缺失或损坏时忽略并记日志，不写回磁盘。
    """

    def __init__(
        self,
        catalog_path: Path,
        image_dir: Path,
        logger,
        *,
        user_catalog_path: Path | None = None,
        user_image_dir: Path | None = None,
        disabled_ids: Iterable[str] = (),
    ) -> None:
        self._catalog_path = catalog_path
        self._image_dir = image_dir
        self._user_catalog_path = user_catalog_path
        self._user_image_dir = user_image_dir
        self._disabled_ids = frozenset(
            item for item in (str(value).strip() for value in disabled_ids) if item
        )
        self._logger = logger
        self._pigs = self._load_pigs()

    @property
    def pigs(self) -> tuple[Pig, ...]:
        """全部有效小猪档案（已合并用户层、已剔除黑名单）。"""
        return self._pigs

    def __bool__(self) -> bool:
        return bool(self._pigs)

    def _load_pigs(self) -> tuple[Pig, ...]:
        """合并内置层与用户层，并按黑名单过滤。"""
        builtin = self._load_catalog(self._catalog_path, self._logger)
        overrides = (
            self._load_user_entries(self._user_catalog_path, self._logger)
            if self._user_catalog_path is not None
            else ()
        )
        return self._merge(builtin, overrides)

    @staticmethod
    def _load_catalog(path: Path, logger=None) -> tuple[Pig, ...]:
        """读取档案列表，失败时返回空元组。"""
        try:
            raw: Any = json.loads(path.read_text("utf-8"))
        except (OSError, UnicodeDecodeError) as exc:
            if logger is not None:
                logger.error("小猪信息为空或不存在，请检查资源文件！（%s）", exc)
            return ()
        except json.JSONDecodeError as exc:
            if logger is not None:
                logger.error("小猪信息解析失败：%s（%s）", path, exc)
            return ()
        if not isinstance(raw, list):
            if logger is not None:
                logger.error("小猪信息格式错误，应为列表：%s", path)
            return ()
        pigs = tuple(Pig.from_mapping(item) for item in raw if isinstance(item, Mapping))
        if not pigs and logger is not None:
            logger.error("小猪信息为空或不存在，请检查资源文件！")
        return pigs

    @staticmethod
    def _load_user_entries(path: Path, logger) -> list[Mapping[str, Any]]:
        """读取用户层条目，文件缺失或损坏时忽略并返回空列表。"""
        try:
            raw: Any = json.loads(path.read_text("utf-8"))
        except FileNotFoundError:
            return []
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            logger.error("自定义小猪档案解析失败，已忽略：%s（%s）", path, exc)
            return []
        if not isinstance(raw, list):
            logger.error("自定义小猪档案格式错误，应为列表：%s", path)
            return []
        return [item for item in raw if isinstance(item, Mapping)]

    def _merge(
        self,
        builtin: tuple[Pig, ...],
        overrides: list[Mapping[str, Any]],
    ) -> tuple[Pig, ...]:
        """按 id 合并两层：内置保序，用户层覆盖或追加，最后剔除黑名单。"""
        builtin_ids = {pig.id for pig in builtin}
        replaced: dict[str, Pig] = {}
        added: dict[str, Pig] = {}
        for raw in overrides:
            pig_id = str(raw.get("id", "")).strip()
            if not pig_id:
                continue
            pig = Pig.from_mapping({**raw, "id": pig_id})
            if pig_id in builtin_ids:
                replaced[pig_id] = pig
            else:
                added[pig_id] = pig
        result = [
            replaced.get(pig.id, pig) for pig in builtin if pig.id not in self._disabled_ids
        ]
        result.extend(pig for pig_id, pig in added.items() if pig_id not in self._disabled_ids)
        return tuple(result)

    def find_by_id(self, pig_id: str) -> Pig | None:
        """按 ID 查找小猪档案；找不到返回 ``None``。"""
        for pig in self._pigs:
            if pig.id == pig_id:
                return pig
        return None

    def find_image(self, pig_id: str) -> Path | None:
        """按 ID 查找图片：用户层优先、内置层兜底，支持多种扩展名。"""
        for directory in (self._user_image_dir, self._image_dir):
            if directory is None:
                continue
            for extension in IMAGE_EXTENSIONS:
                candidate = directory / f"{pig_id}.{extension}"
                if candidate.exists():
                    self._logger.debug("找到的小猪图片文件：%s", candidate.absolute())
                    return candidate
        self._logger.warning("未找到小猪ID %s 对应的图片文件", pig_id)
        return None
