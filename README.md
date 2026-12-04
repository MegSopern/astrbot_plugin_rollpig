<div align="center">

![astrbot_plugin_rollpig](https://raw.githubusercontent.com/MegSopern/astrbot_plugin_rollpig/main/logo.png)

# astrbot_plugin_rollpig
_✨ [astrbot](https://github.com/AstrBotDevs/AstrBot) 今日小猪 ✨_ 

[![Version](https://img.shields.io/badge/Version-1.7.0-red.svg)](https://github.com/MegSopern/astrbot_plugin_rollpig/releases)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](https://opensource.org/licenses/MIT)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://www.python.org/)
[![AstrBot](https://img.shields.io/badge/AstrBot-4.24%2B-orange.svg)](https://github.com/Soulter/AstrBot)
[![GitHub](https://img.shields.io/badge/作者-MegSopern-pink)](https://github.com/MegSopern)

<img src="https://count.getloli.com/@astrbot_plugin_rollpig?theme=booru-lewd&padding=7&offset=0&align=top&scale=1.0&pixelated=1&darkmode=auto" alt="访客统计" width="90%">

</div>

## 🌟 项目介绍
每日用户可随机抽取专属“今日小猪”，并生成配图展示名称、描述和性格。无需繁琐配置，支持自定义猪猪库和素材。抽取历史持久化到 SQLite，排行榜与图鉴按收集到的不同小猪种类实时统计，适合群聊互动或签到，增添聊天趣味。

## 📦 安装：

```bash
# 克隆仓库到插件目录
cd /AstrBot/data/plugins
git clone https://github.com/MegSopern/astrbot_plugin_rollpig

# 控制台重启AstrBot
```

## 🐷 使用 🐷

所有指令均可用唤醒前缀 `/` 或 `@机器人` 触发；开启 `wake_free_trigger` 后，触发词还能免唤醒使用。

### 指令一览

| 指令 | 用途 |
| :--- | :--- |
| `今日小猪` / `抽小猪` | 抽取当天的小猪 |
| `小猪排行` / `猪排行` | 查看全局收集排行榜 🏆 |
| `小猪群排行` / `猪群排行` | 查看当前群的收集排行 🏅 |
| `小猪图鉴` / `猪图鉴` | 查看收集图鉴，后接数字可翻页（如 `小猪图鉴 2`）📖 |

### 功能说明

**今日小猪** - 抽取今天属于你的小猪类型 🐖

- 抽取结果以 9:16 竖版卡片展示名称、描述与性格解析
- 默认每天每用户 1 次（可通过 `daily_draw_limit` 调整）
- 每天 0 点自动重置，达到上限后重复抽取展示当天最后一次结果
- 开启 `at_view_pig` 后，可使用 `今日小猪@用户` 查看指定用户的小猪 🐷

**小猪排行** - 查看小猪收集排行榜 🏆

- 按用户收集到的**不同小猪种类数**排名，重复抽到同一种不会增加计数 🐖
- 全局榜，群聊与私聊均可查看
- 以 9:16 竖版图片展示前三名领奖台 + 双列榜单，头像取用户 QQ 头像（下载失败时回退为代表小猪图）
- 排行昵称取用户抽猪时记录的昵称；开启 `at_view_pig` 后 @他人代抽会实时查对方群名片 / QQ 昵称并存入记录

**小猪群排行** - 查看当前群内的小猪收集排行 🏅

- 仅群聊可用，统计范围限于当前群，排名口径与全局榜一致

**小猪图鉴** - 查看小猪收集图鉴 📖

- 展示已解锁种类与进度、最近解锁的小猪，未解锁以剪影显示；已解锁小猪排在网格前面
- 收集网格每页最多 99 只，超过时自动分页，页脚 / 文字降级会提示当前页码；页码越界自动钳制到首页或末页
- 只有 bot 管理员可以 `@他人` 查看对方图鉴，普通用户只能查看自己的

### 每日抽取次数

- 通过 `daily_draw_limit` 配置每个用户每天可抽取的次数，默认 1 次
- 当天达到上限后再抽取，将展示当天最后一次抽到的小猪，不会新增记录

### 图鉴保底机制

为降低集齐所有小猪的难度，内置可配置保底：

- **硬保底**：连续抽到已收集小猪达到设定次数（默认 3 次）时，下一次必出新种类
- **软加权**：连续重复次数越多，未收集小猪的抽取权重越高，越容易抽到新种类
- 相关配置：`pity_streak`（保底次数，设为 0 可关闭保底机制，默认 3）、`pity_weight_factor`（加权系数，设为 0 可关闭软加权）、`rank_limit`（榜单条数，默认 26）

### 免唤醒词触发（`wake_free_trigger`，默认关闭）

开启后，在群聊中发送**以触发词开头或结尾的消息**即可，不需要唤醒前缀（默认 `/`），也不需要艾特机器人：

```
pig          → 正常触发
PIG          → 正常触发（匹配不区分大小写）
🐖           → 正常触发（emoji 触发词）
你好 pig     → 正常触发（触发词位于消息末尾）
pig 你好     → 正常触发（触发词位于消息开头）
你好 pig 你好 → 不触发（触发词位于消息中间）
今日小猪呀   → 正常触发（触发词位于消息开头）
```

- 默认关闭：不开时只能 `/pig` 或 `@机器人 pig` 触发，与之前版本保持一致。
- 开启后原有方式仍然有效，且不会重复回复。
- `㊗️` 含变体选择符（U+FE0F），若客户端发来的是不带变体符的 `㊗`，不会命中。
- 私聊无需前缀即可触发是 AstrBot 的既有行为，与本开关无关。

---

## 🐖 新增小猪 🐖

插件资源路径：

```
astrbot_plugin_rollpig/resource
```

- **pig.json** 小猪信息，例如：

```json
[
    {
        "id": "pig",
        "name": "猪",
        "description": "普通小猪",
        "analysis": "你性格温和，喜欢简单的生活，容易满足。在别人眼中可能有些慵懒，但你知道如何享受生活的美好。"
    }
]
```

- **image/** 小猪图片  
    - 图片命名需和信息中的 `id` 一致  
    - 支持图片类型：`["png", "jpg", "jpeg", "webp", "gif"]`

---

### 🐽 目录结构示例 🐽

```
astrbot_plugin_rollpig/
├─ main.py               # 插件入口（依赖装配 + 指令声明）
├─ rollpig/              # 业务实现
│  ├─ database.py        # SQLite 持久化（抽取记录 / 保底状态 / 排行聚合）
│  ├─ config.py          # 配置对象与默认值兜底
│  ├─ avatar.py          # QQ 头像异步预取与本地缓存
│  ├─ nickname.py        # @他人代抽时查群名片 / QQ 昵称
│  ├─ service.py         # 抽取用例（每日次数 / 保底决策）
│  ├─ ranking.py         # 排行榜聚合
│  ├─ atlas.py           # 图鉴聚合与分页
│  ├─ repository.py      # 小猪档案与图片检索
│  ├─ renderer.py        # 抽卡卡片渲染
│  ├─ rank_renderer.py   # 排行榜 9:16 出图
│  ├─ atlas_renderer.py  # 图鉴 9:16 出图
│  ├─ text.py            # 字体加载与文字度量
│  ├─ adapter.py         # @ 目标解析与消息链组装
│  └─ ...
└─ resource/
    ├─ pig.json          # 小猪信息数据
    └─ image/
        └─ pig.png       # 小猪图片（与id对应）
```

---

## 🐖 注意事项 🐖

- 新增小猪时只需在 `pig.json` 添加对象，并将对应图片放到 `image/` 文件夹即可 🐷  
- 图片自动按 id 匹配，无需在 JSON 中写图片后缀 🐖  

## 🩺 常见问题 🩺

- **安装或重载时提示 `'RollPigPlugin' object has no attribute 'logger'`，插件加载失败**
  1.6.7 及更早版本在 AstrBot **4.24.0 – 4.26.x** 上会出现：这些版本的 `Star` 基类只注入 `context`，不提供 `self.logger`。升级到 **1.6.8** 即可解决；1.6.8 同时兼容 AstrBot 4.27.0+，在这些版本上仍使用框架注入的插件专属 logger。详见 [CHANGELOG](CHANGELOG.md)。

## 🎖️ 致谢
- 本插件基于[nonebot-plugin-rollpig](https://github.com/Bearlele/nonebot-plugin-rollpig)的核心逻辑进行改造。
- 欢迎前往原仓库为作者的辛苦付出点亮 ⭐ Star 支持！

## 📜 许可证

本项目采用 [MIT 许可证](LICENSE) 开源，详情请查阅许可证文件

![Star History Chart](https://api.star-history.com/svg?repos=MegSopern/astrbot_plugin_rollpig&type)
