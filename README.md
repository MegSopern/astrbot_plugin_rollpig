<div align="center">

![astrbot_plugin_rollpig](https://raw.githubusercontent.com/MegSopern/astrbot_plugin_rollpig/main/logo.png)

# astrbot_plugin_rollpig
_✨ [astrbot](https://github.com/AstrBotDevs/AstrBot) 今日小猪 ✨_ 

[![Version](https://img.shields.io/badge/Version-1.8.1-red.svg)](https://github.com/MegSopern/astrbot_plugin_rollpig/releases)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](https://opensource.org/licenses/MIT)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://www.python.org/)
[![AstrBot](https://img.shields.io/badge/AstrBot-4.24%2B-orange.svg)](https://github.com/Soulter/AstrBot)
[![GitHub](https://img.shields.io/badge/作者-MegSopern-pink)](https://github.com/MegSopern)
[![QQ交流群](https://img.shields.io/badge/QQ交流群-813477109-12B7F5.svg?logo=tencentqq&logoColor=white)](https://qm.qq.com/q/KvADd6P6sU)

<img src="https://count.getloli.com/@astrbot_plugin_rollpig?theme=booru-lewd&padding=7&offset=0&align=top&scale=1.0&pixelated=1&darkmode=auto" alt="访客统计" width="90%">

</div>

> [!WARNING]
> **从低于 1.8.0 的版本升级前，请先备份自定义小猪数据。** 1.8.0 起自定义小猪改存放在插件数据目录；此前若有放在插件安装目录 `resource/` 内的自定义小猪档案与图片，在覆盖式升级时会被清除且无法恢复。升级前请将 `resource/pig.json` 和 `resource/image/` 中你自己添加或修改的那一部分内容另行保存，升级后按下方「自定义小猪」重新放入数据目录。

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
- 相关配置：`pity_streak`（保底次数，设为 0 可关闭保底机制，默认 3）、`pity_weight_factor`（加权系数，设为 0 可关闭软加权）、`rank_limit`（榜单条数，默认 26，上限 43；超过按 43 处理）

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

## 🐽 目录结构示例 🐽

```
plugins/astrbot_plugin_rollpig/                          # 插件安装目录（升级会被覆盖）
├─ main.py               # 插件入口（依赖装配 + 指令声明）
├─ rollpig/              # 业务实现
│  ├─ database.py        # SQLite 持久化（抽取记录 / 保底状态 / 排行聚合）
│  ├─ config.py          # 配置对象与默认值兜底
│  ├─ avatar.py          # QQ 头像异步预取与本地缓存
│  ├─ nickname.py        # @他人代抽时查群名片 / QQ 昵称
│  ├─ service.py         # 抽取用例（每日次数 / 保底决策）
│  ├─ ranking.py         # 排行榜聚合
│  ├─ atlas.py           # 图鉴聚合与分页
│  ├─ repository.py      # 内置 + 用户档案合并与图片检索
│  ├─ renderer.py        # 抽卡卡片渲染
│  ├─ rank_renderer.py   # 排行榜 9:16 出图
│  ├─ atlas_renderer.py  # 图鉴 9:16 出图
│  ├─ text.py            # 字体加载与文字度量
│  ├─ adapter.py         # @ 目标解析与消息链组装
│  └─ ...
└─ resource/
    ├─ pig.json          # 内置小猪档案
    └─ image/
        └─ pig.png       # 内置小猪图片（与id对应）

plugin_data/astrbot_plugin_rollpig/  # 数据目录（升级不会覆盖）
├─ rollpig.db            # 抽取历史 / 保底状态
├─ avatar_cache/         # QQ 头像缓存
└─ user_pigs/            # 自定义小猪（1.8.0+）
    ├─ pig.json          # 自定义 / 覆盖的档案
    └─ image/
        └─ my_lucky_pig.png
```

---

## 🐖 自定义小猪 🐖

从 1.8.0 起，自定义小猪统一放在**插件数据目录**，与插件安装目录分离。升级插件（覆盖安装 / git pull）只会更新插件安装目录，不会触碰数据目录，因此你的自定义内容会一直保留。

数据目录路径：

```
plugin_data/astrbot_plugin_rollpig/user_pigs/
├─ pig.json      # 自定义档案（可选）
└─ image/        # 自定义图片（可选）
```

`pig.json` 为空时只使用内置小猪，除 `disabled_pig_ids` 黑名单外无其他变化。修改 `pig.json` 后需重载插件（或重启 AstrBot）生效。

### 档案规则

`pig.json` 是一个数组，每一项格式与内置小猪档案一致：

```json
[
    {
        "id": "my_lucky_pig",
        "name": "锦鲤猪",
        "description": "幸运爆棚",
        "analysis": "你总是能在关键时刻抽到想要的小猪。"
    }
]
```

按 `id` 与内置小猪档案合并，规则如下：

| 情况 | 结果 |
| :--- | :--- |
| 新 id | 追加到抽取池末尾，内置小猪的相对顺序不变 |
| 与内置相同的 id | 用这一项整条覆盖内置小猪档案（四项都会替换） |
| 缺字段 | 缺失的名称 / 描述 / 解析会用占位文案补齐 |

- **图片**：放在 `image/`，文件名与 `id` 一致，无需在 JSON 中写后缀；支持 `png`、`jpg`、`jpeg`、`webp`、`gif`。查找时先找数据目录，找不到再回退到内置 `resource/image/`，所以覆盖内置小猪档案时也可以不重传它的图片。
- **id 命名建议**：内置小猪使用 `pig`、`human` 这类固定 id；自定义小猪建议用 `my_` 开头（如 `my_lucky_pig`），避免与以后新增的内置 id 撞车。此项仅为建议，不强制。
- **移除小猪**：配置项 `disabled_pig_ids`（小猪黑名单）填入要移除的小猪id，保存后重载插件生效。黑名单会把 id 从抽取池和图鉴中移除；排行榜按历史抽取记录统计，不受黑名单影响。

## 🐖 注意事项 🐖
- 图片按 id 匹配文件名，无需在 JSON 中写后缀；用户图片优先于内置图片 🐖
- 修改档案或黑名单后需重载插件才生效 🐷  

## 🩺 常见问题 🩺

- **安装或重载时提示 `'RollPigPlugin' object has no attribute 'logger'`，插件加载失败**
  1.6.7 及更早版本在 AstrBot **4.24.0 – 4.26.x** 上会出现：这些版本的 `Star` 基类只注入 `context`，不提供 `self.logger`。升级到 **1.6.8** 即可解决；1.6.8 同时兼容 AstrBot 4.27.0+，在这些版本上仍使用框架注入的插件专属 logger。详见 [CHANGELOG](CHANGELOG.md)。

## 💬 QQ 交流群

欢迎加入 [QQ 交流群](https://qm.qq.com/q/KvADd6P6sU)（群号：**813477109**）进行交流和反馈问题与建议。（不点⭐ Star不给进）

## 🎖️ 致谢
- 本插件基于[nonebot-plugin-rollpig](https://github.com/Bearlele/nonebot-plugin-rollpig)的核心逻辑进行改造。
- 欢迎前往原仓库为作者的辛苦付出点亮 ⭐ Star 支持！

## 📜 许可证

本项目采用 [MIT 许可证](LICENSE) 开源，详情请查阅许可证文件

![Star History Chart](https://api.star-history.com/svg?repos=MegSopern/astrbot_plugin_rollpig&type)
