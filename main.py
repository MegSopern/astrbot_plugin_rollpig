from __future__ import annotations

import asyncio
import re
from pathlib import Path

from astrbot.api import logger
from astrbot.api.event import AstrMessageEvent, filter
from astrbot.api.star import Context, Star, StarTools
from astrbot.core import AstrBotConfig

from .rollpig.adapter import AtlasTargetResolver, AtTargetResolver, PigPresenter
from .rollpig.atlas import AtlasBoard, AtlasService
from .rollpig.avatar import AvatarCache
from .rollpig.config import PluginSettings
from .rollpig.database import PigDatabase, purge_legacy_json
from .rollpig.nickname import fetch_nickname
from .rollpig.messages import (
    ATLAS_EMPTY_RECENT,
    ATLAS_FALLBACK_TEMPLATE,
    CATALOG_UNAVAILABLE,
    GROUP_ONLY_HINT,
    RANK_EMPTY_HINT,
    RANK_FALLBACK_TEMPLATE,
)
from .rollpig.models import Pig
from .rollpig.rank_layout import MAX_RANK_ENTRIES, rank_truncation_hint
from .rollpig.ranking import RankBoard, RankingService
from .rollpig.repository import PigRepository, ensure_user_pigs_layout
from .rollpig.service import RollPigService

# 图片渲染依赖 Pillow。任一渲染相关模块导入失败时，插件主体仍可加载，
# 所有出图降级为文字/原始图片。
try:
    from .rollpig.atlas_renderer import AtlasRenderer
    from .rollpig.rank_renderer import RankRenderer
    from .rollpig.renderer import CanvasSpec, PigCardRenderer
    from .rollpig.text import FontLibrary, TextMetrics

    RENDER_AVAILABLE = True
except Exception as exc:  # pragma: no cover - 仅在缺 Pillow 的环境触发
    RENDER_AVAILABLE = False
    logger.warning("图片渲染依赖加载失败，将降级为文字输出：%s", exc)

PLUGIN_NAME = "astrbot_plugin_rollpig"
DB_FILE_NAME = "rollpig.db"
# 事件级去重标记：同一条消息可能同时命中指令与免唤醒正则 handler，
# 用事件自带的 extra 存储确保整条消息只抽一次。
DRAW_HANDLED_KEY = "rollpig_draw_handled"

# 触发词是唯一事实来源：既作为指令名/别名，也作为「免唤醒词」模式的首尾匹配词
COMMAND_NAME = "今日小猪"
TRIGGER_WORDS = (
    "今日小猪",
    "抽小猪",
    "我的小猪",
    "rollpig",
    "pig",
    "猪咪",
    "猪",
    "🐖",
    "🐷",
    "㊗️",
)
COMMAND_ALIASES = {word for word in TRIGGER_WORDS if word != COMMAND_NAME}
# 免唤醒匹配规则：消息以触发词开头或结尾即可命中（不区分大小写）
WAKE_FREE_PATTERN = "(?i)(?:^(?:{0})|(?:{0})$)".format(
    "|".join(map(re.escape, TRIGGER_WORDS))
)


class RollPigPlugin(Star):
    """每日抽取专属小猪，并可查看全局/群内小猪图鉴排行榜。"""

    def __init__(self, context: Context, config: AstrBotConfig | None = None):
        super().__init__(context)
        self.context = context
        # AstrBot < 4.27.0 的 Star 基类只注入 context，不提供 self.logger，
        # 直接用 self.logger 会在 __init__ 抛 AttributeError 导致插件加载失败。
        self.logger = getattr(self, "logger", None) or logger
        self.config = config or {}
        self.settings = PluginSettings.from_mapping(
            self.config,
            context.get_config().get("admins_id", []),
        )
        if self.settings.rank_limit_clamped:
            self.logger.warning(
                "rank_limit=%s 超过单张榜单上限 %s，已按 %s 生效",
                self.config.get("rank_limit"),
                MAX_RANK_ENTRIES,
                self.settings.rank_limit,
            )

        resource_dir = Path(__file__).parent / "resource"
        font_dir = resource_dir / "font"
        data_dir = StarTools.get_data_dir(PLUGIN_NAME)
        data_dir.mkdir(parents=True, exist_ok=True)
        font_dir.mkdir(parents=True, exist_ok=True)  # 兼容旧版：允许用户自行补充字体

        user_pigs_dir = data_dir / "user_pigs"
        ensure_user_pigs_layout(user_pigs_dir, self.logger)
        self.repository = PigRepository(
            catalog_path=resource_dir / "pig.json",
            image_dir=resource_dir / "image",
            logger=self.logger,
            user_catalog_path=user_pigs_dir / "pig.json",
            user_image_dir=user_pigs_dir / "image",
            disabled_ids=self.settings.disabled_pig_ids,
        )
        self.fonts = None
        self.renderer = None
        if RENDER_AVAILABLE:
            try:
                self.fonts = FontLibrary(font_dir, self.logger)
                self.renderer = PigCardRenderer(
                    repository=self.repository,
                    fonts=self.fonts,
                    metrics=TextMetrics(),
                    spec=CanvasSpec(),
                    logger=self.logger,
                )
            except Exception as exc:
                self.logger.warning("卡片渲染器初始化失败，将降级为文字输出：%s", exc)
                self.fonts = None
                self.renderer = None

        purge_legacy_json(data_dir, self.logger)
        self.db = PigDatabase(data_dir / DB_FILE_NAME, self.logger)
        self.service = RollPigService(self.db, self.repository, self.settings)
        self.ranking = RankingService(self.db, self.repository, self.settings.rank_limit)
        self.avatar_cache = AvatarCache(data_dir / "avatar_cache", self.logger)
        self.atlas = AtlasService(self.db, self.repository)
        self.atlas_targeting = AtlasTargetResolver(self.settings)

        # 排行/图鉴渲染器同样依赖 Pillow，不可用时置 None 走文字降级
        self.rank_renderer = None
        self.atlas_renderer = None
        if RENDER_AVAILABLE and self.fonts is not None:
            try:
                self.rank_renderer = RankRenderer(
                    repository=self.repository,
                    fonts=self.fonts,
                    metrics=TextMetrics(),
                    logger=self.logger,
                )
                self.atlas_renderer = AtlasRenderer(
                    repository=self.repository,
                    fonts=self.fonts,
                    metrics=TextMetrics(),
                    logger=self.logger,
                )
            except Exception as exc:
                self.logger.warning("排行/图鉴渲染器初始化失败，将降级为文字输出：%s", exc)

        self.presenter = PigPresenter(self.settings, self.logger)
        self.targeting = AtTargetResolver(self.settings)

    @filter.command(COMMAND_NAME, alias=COMMAND_ALIASES)
    async def roll_pig(self, event: AstrMessageEvent):
        """抽取今日小猪"""
        await self._draw_and_send(event)

    @filter.regex(WAKE_FREE_PATTERN)
    async def roll_pig_wake_free(self, event: AstrMessageEvent):
        """免唤醒词触发（需开启配置项 wake_free_trigger）"""
        if not self.settings.wake_free_trigger:
            return
        await self._draw_and_send(event)

    @filter.command("小猪排行", alias=["猪排行", "猪猪排行", "今日小猪排行"])
    async def pig_ranking(self, event: AstrMessageEvent):
        """查看全局小猪排行（群聊/私聊均可）"""
        await self._send_ranking(event, self.ranking.global_board())

    @filter.command("小猪群排行", alias=["猪群排行", "猪猪群排行", "今日小猪群排行"])
    async def pig_group_ranking(self, event: AstrMessageEvent):
        """查看当前群的小猪排行（仅群聊）"""
        group_id = event.get_group_id()
        if not group_id:
            await event.send(event.plain_result(GROUP_ONLY_HINT))
            return
        await self._send_ranking(event, self.ranking.group_board(group_id))

    @filter.command("小猪图鉴", alias=["猪图鉴", "猪猪图鉴", "今日小猪图鉴"])
    async def pig_atlas(self, event: AstrMessageEvent, page: int = 1):
        """查看小猪收集图鉴（仅管理员可 @他人）；带数字参数翻页，每页 99 只"""
        target_id = self.atlas_targeting.resolve(event)
        nickname = (
            event.get_sender_name() or ""
            if target_id == event.get_sender_id()
            else self.db.latest_nickname(target_id)
        ) or f"用户{target_id[-4:]}"
        board = self.atlas.build(target_id, nickname, page=page)
        await self._send_atlas(event, board)

    async def _draw_and_send(self, event: AstrMessageEvent) -> None:
        # 指令 handler 与免唤醒正则 handler 可能同时命中同一条消息，
        # 用事件级标记保证只抽一次（无论哪个 handler 先到）。
        if event.get_extra(DRAW_HANDLED_KEY, False):
            return
        event.set_extra(DRAW_HANDLED_KEY, True)

        # 「排行/图鉴」互斥统一放在抽猪入口：任何路径（指令/免唤醒）都先让位，
        # 避免形如「/今日小猪 排行」按前缀命中抽猪而错误消耗次数。
        text = event.get_message_str()
        if "排行" in text or "图鉴" in text:
            return

        decision = self.targeting.resolve(event)
        if decision.rejected:
            await event.send(event.plain_result(decision.message))
            return

        # @他人代抽时通过 bot API 查目标昵称（优先群名片）并随记录写入 SQLite，
        # 这样目标用户的图鉴/排行资料显示的是本人昵称而非请求者；
        # 查不到时回退数据库里已有的昵称。
        if decision.user_id == event.get_sender_id():
            nickname = event.get_sender_name() or ""
        else:
            # 昵称三级来源：消息自带的 At.name（qq_official 等平台也能拿到）
            # → bot API 查询（仅 aiocqhttp 数字 QQ 号）→ 数据库已有昵称
            nickname = decision.target_name
            if not nickname:
                bot_client = self._resolve_bot_client(event)
                nickname = await fetch_nickname(
                    bot_client,
                    decision.user_id,
                    group_id=event.get_group_id() or "",
                    logger=self.logger,
                )
            nickname = nickname or self.db.latest_nickname(decision.user_id)

        pig = self.service.draw(
            decision.user_id,
            group_id=event.get_group_id() or "",
            nickname=nickname,
        )
        if pig is None:
            await event.send(event.plain_result(CATALOG_UNAVAILABLE))
            return

        await self._send_card(event, pig, decision.user_id)

    async def _send_card(self, event: AstrMessageEvent, pig: Pig, user_id: str) -> None:
        """渲染并发送卡片；渲染或发送失败时降级为原始图片 + 文本。"""
        # 图片合成是 CPU 密集操作，放到线程池避免阻塞事件循环；
        # 渲染器不可用或渲染抛错时走下方降级链，不让异常冒泡给用户。
        image_path = None
        if self.renderer is not None:
            try:
                image_path = await asyncio.to_thread(self.renderer.render, pig)
            except Exception as exc:
                self.logger.error("卡片渲染失败：%s", exc)
        if image_path is not None and image_path.exists():
            try:
                mention = self.presenter.should_mention(event)
                await event.send(
                    event.chain_result(
                        self.presenter.card_chain(user_id, mention=mention)
                    )
                )
                await event.send(event.image_result(str(image_path.absolute())))
                return
            except Exception as exc:
                self.logger.error("发送合成图片失败：%s", exc)
            finally:
                self._remove_temp_file(image_path)

        await event.send(
            event.chain_result(
                self.presenter.fallback_chain(pig, self.repository.find_image(pig.id))
            )
        )

    def _resolve_bot_client(self, event: AstrMessageEvent):
        """取 aiocqhttp 的 bot client。

        优先用事件实例自带的 ``event.bot``（AiocqhttpMessageEvent 构造时注入，
        与 ranranbot_chatmanage 的做法一致），取不到再从 context 按平台 ID 解析。
        """
        bot = getattr(event, "bot", None)
        if bot is not None:
            return bot
        try:
            platform = self.context.get_platform_inst(event.get_platform_id())
            if platform is None:
                return None
            return platform.get_client()
        except Exception as exc:
            self.logger.debug("解析 bot client 失败：%s", exc)
            return None

    async def _send_ranking(self, event: AstrMessageEvent, board: RankBoard) -> None:
        """渲染并发送排行榜；无数据或渲染失败时降级为文字榜。"""
        if not board.entries:
            await event.send(event.plain_result(RANK_EMPTY_HINT))
            return

        if self.rank_renderer is not None:
            # 渲染前异步预取 QQ 头像（网络 I/O），避免阻塞事件循环
            board = await self.ranking.attach_avatars(board, self.avatar_cache)
            image_path = await asyncio.to_thread(self.rank_renderer.render, board)
            if image_path is not None and image_path.exists():
                try:
                    await event.send(event.image_result(str(image_path.absolute())))
                    return
                except Exception as exc:
                    self.logger.error("发送排行榜图片失败：%s", exc)
                finally:
                    self._remove_temp_file(image_path)

        await event.send(event.plain_result(self._rank_text(board)))

    @staticmethod
    def _rank_text(board: RankBoard) -> str:
        """文字降级榜：保留名次、昵称、种类数，与图片榜口径一致。"""
        shown = board.entries[:MAX_RANK_ENTRIES]
        lines = [f"【小猪{board.scope_label}】"]
        lines.extend(
            f"{index}. {entry.nickname} — {entry.species} 种"
            for index, entry in enumerate(shown, 1)
        )
        hint = rank_truncation_hint(
            len(shown), max(board.total, len(board.entries))
        )
        if hint:
            lines.append(hint)
        return RANK_FALLBACK_TEMPLATE.format(content="\n".join(lines))

    async def _send_atlas(self, event: AstrMessageEvent, board: AtlasBoard) -> None:
        """渲染并发送图鉴；渲染失败时降级为文字图鉴。"""
        if self.atlas_renderer is not None:
            image_path = await asyncio.to_thread(self.atlas_renderer.render, board)
            if image_path is not None and image_path.exists():
                try:
                    await event.send(event.image_result(str(image_path.absolute())))
                    return
                except Exception as exc:
                    self.logger.error("发送图鉴图片失败：%s", exc)
                finally:
                    self._remove_temp_file(image_path)

        await event.send(event.plain_result(self._atlas_text(board)))

    @staticmethod
    def _atlas_text(board: AtlasBoard) -> str:
        """文字降级图鉴：解锁进度、最近解锁名称与页码。"""
        recent = "、".join(entry.name for entry in board.recent_entries)
        page_hint = (
            f"\n第 {board.page} / {board.total_pages} 页（图鉴指令加页码翻页）"
            if board.total_pages > 1
            else ""
        )
        return ATLAS_FALLBACK_TEMPLATE.format(
            nickname=board.nickname,
            unlocked=board.unlocked,
            total=board.total,
            progress=board.progress * 100,
            recent=recent or ATLAS_EMPTY_RECENT,
            page_hint=page_hint,
        )

    def _remove_temp_file(self, path: Path) -> None:
        """清理渲染产生的临时文件。"""
        try:
            path.unlink(missing_ok=True)
        except Exception as exc:
            self.logger.warning("清理临时图片失败：%s", exc)

    async def terminate(self):
        """插件卸载清理"""
        self.db.close()
        self.logger.info("今日小猪插件已卸载")
