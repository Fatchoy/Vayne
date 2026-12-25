<img src="assets/quote.svg" alt="让我们来猎杀那些陷入黑暗中的人吧！" width="100%">

<p align="center"><img src="assets/vayne.jpg" alt="Vayne" width="560"></p>

<h1 align="center">Vayne</h1>

<p align="center"><b>屏蔽X上AI自动回复机器人的skill工具包</b></p>

<p align="center">
  <a href="README.en.md">English README</a> ·
  <a href="SKILL.md">SKILL.md</a> ·
  MIT License
</p>

---

## 这是什么

把 hardlabor.ai/list（在押名单）里的 X 账号全部屏蔽 —— 给 Agent 用的 skill + 零依赖命令行。

- 抓 <https://hardlabor.ai/list> 的全量名单（2808 个 X 账号）
- 在**你自己登录的 X 账号**上逐个屏蔽
- 本地有状态账本 `vayne.state.json`，所以重复运行只会处理**新增**的人
- 时区自动匹配用户本机时区，**清除时段**（window）和**循环时段**（recurrence）由用户设定
- 只要 Python 3.9+ 标准库，**不需要 ego-lite、不需要 Playwright**（Playwright 只在可选的 `vayne.py login` 里用）

## 隐藏（mute）还是屏蔽（block）？

| | 隐藏（`mute`） | 屏蔽（`block`，默认） |
|---|---|---|
| 在 X 上叫什么 | 静音 / 隐藏 | 拉黑 / 屏蔽 |
| 你会看到对方吗 | 你的时间线里不再出现对方的帖子 | 看不到对方，对方也看不到你的回复 |
| 对方能看到你吗 | 不受影响，对方不知道被隐藏 | 对方被限制互动（一般不会收到通知） |
| X 接口 | `mutes/users/create.json` | `blocks/create.json` |

- 两套账本分开记：`vayne.state.json` 里的 `muted` 和 `blocked`。切模式重跑不会重复处理已经做过的那一类。
- 切换方式：`python vayne.py set-mode mute` 或 `python vayne.py set-mode block`，或者执行 `python vayne.py block --mode mute`。

## 给 Agent 的操作说明

> **第一次导入时，必须主动问用户（不要让用户自己去改 JSON）**：时区自动匹配用户本机时区，不用问。要问三件事：1) 对名单里的账号要**隐藏**还是**屏蔽**？2) 允许清理的时段（window）是什么（比如只在白天 09:00-21:00）？3) 循环时间（recurrence）怎么设（比如每月 1 号下午 2 点）？拿到答案后，你直接写进 `vayne.config.json`（`mode` 填 `mute` 或 `block`），并帮用户挂好定时任务（cron / Windows 计划任务 / agent 定时任务）。
>
> **如果用户置之不理**：只清理一次（`fetch-list` + `block`），**不创建任何自动任务**。默认参数只是兜底，不是替用户排程。
>
> **问设置时间的同时，必须跟用户说明「随机时段机制」**：解释我们不是一次性全部拉黑，而是故意用随机间隔、随机批次和每日上限来分批执行，避免被 X 官方判定为机器人账号。
> - **每天屏蔽上限**：默认每天最多 **200 个**（`pacing.daily_cap`），每次运行随机处理 **10–30 个**（`pacing.batch`）。
> - **大概运行多久**：按默认节奏每小时跑一次（平均约 20 个/小时），**清完当前约 2800 人的名单大约需要 14–15 天**；平时每月只新增几十个的话，一两个小时就处理完了。运行 `python vayne.py status` 看 `estimate:` 那一行，能得到当前剩余量的精确估算天数，念给用户听。
> - 顺便告诉用户：想快或想慢，直接说「每天上限调到 X 个」就行，由你帮他改 `pacing.daily_cap`。


### 1) 放进 skill 目录

把整个 `Vayne/` 文件夹复制到 agent 的 skills 目录，`SKILL.md` 是入口：

| Agent | 放置位置 |
|---|---|
| Claude Code | `~/.claude/skills/vayne/` |
| Codex | `~/.codex/skills/vayne/` |
| Alma | `~/.config/alma/skills/vayne/` |
| 其他 | 任何会读 `SKILL.md` 的 agent，指向这个文件夹即可 |

### 2) 初始化 + 抓名单

```bash
cd <Vayne 文件夹>
python vayne.py init          # 生成 vayne.config.json（可改）
python vayne.py fetch-list    # 抓 hardlabor.ai/list → vayne.list.json
python vayne.py status        # 看配置、名单人数、已屏蔽数、下次运行时间
```

### 3) 给 Vayne 你的 X 登录态（cookie）

`vayne.py` 直接调 X 的 `blocks/create.json` 接口，用**你自己的** X 会话 cookie（需要 `auth_token` 和 `ct0`）。三种给法，挑环境里有的那种：

1. **Playwright 辅助**（可选）：`pip install playwright && playwright install chromium`，然后 `python vayne.py login`，弹出的浏览器里登录 X，cookie 自动写进 `vayne.config.json`。
2. **手动复制 cookie 头**：浏览器打开 x.com → F12 → Network → 点任意一个 x.com 请求 → Request Headers → 复制 `cookie` 整行 → `python vayne.py set-cookie "<粘贴>"`。
3. **Agent 的浏览器工具**：如果 agent 能读 cookie（比如 Playwright 的 `context.cookies("https://x.com")`），取出 `auth_token` 和 `ct0`，写进 `vayne.config.json` 的 `cookie` 字段：`auth_token=...; ct0=...`。

> cookie 等于你的登录凭证，不要提交、不要回显给用户。

### 4) 开始屏蔽

```bash
python vayne.py block                 # 立刻屏蔽所有还没屏蔽的人
python vayne.py block --limit 20      # 只处理 20 个
python vayne.py block --dry-run       # 只演练，不真发请求
python vayne.py run                   # 定时入口：自己判断 时区/清除时段/循环时段 该不该动手
```

### 5) 定时（循环时段）

Vayne 不自带守护进程，**让任意调度器每隔一段时间调一次 `python vayne.py run`** 就行；`run` 幂等，没到点会打印 `NOT_DUE` 直接退出。

```bash
# cron（每小时 tick 一次，run 自己判断该不该动手）
15 * * * * cd /path/to/Vayne && python3 vayne.py run >> vayne.log 2>&1

# Windows 计划任务（每小时）
schtasks /Create /SC HOURLY /TN Vayne /TR "python C:\path\to\Vayne\vayne.py run"
```

用 agent 自带的定时任务（Alma cron / Claude Code scheduled task 等）也可以：让它定时执行 `python vayne.py run`，输出是 `NOT_DUE` 或 `NO_NEW` 就回 `(no output)`，有 `DONE {...}` 再报告。

## 配置 `vayne.config.json`

| 字段 | 含义 | 例子 |
|---|---|---|
| `timezone` | 时区，默认 `auto` = 自动匹配用户本机时区（一般不用改） | 手动覆盖可填 `Asia/Shanghai`、`America/New_York` 或 `UTC+08:00` |
| `mode` | 对名单账号执行 **隐藏** 还是 **屏蔽** | `block` = 屏蔽/拉黑（默认）；`mute` = 隐藏/静音 |
| `window` | **清除时段**：只在这个本地时间窗口内真正动手；可跨午夜 | `["09:00", "21:00"]` 或 `["22:00", "06:00"]` |
| `recurrence` | **循环时段**：多久一轮、几点 | `{"every":"month","day":1,"at":"14:00"}` · `{"every":"week","weekday":0,"at":"09:00"}`（0=周一）· `{"every":"day","at":"03:00"}` |
| `list_url` | 名单地址 | 默认 `https://hardlabor.ai/list` |
| `cookie` | x.com 的 cookie 头（含 `auth_token`、`ct0`） | `auth_token=...; ct0=...` |
| `pacing` | **错峰参数**：随机间隔 / 每轮数量 / 每日上限（见下） | 默认值见下一节 |
| `max_rate_wait_s` | 被限流时最长等多久（秒） | 默认 `960` |

`vayne.py run` 的判定：取 `recurrence` 最近一次该跑的时刻，如果 `lastRun` 之后已经过了这个时刻（或从没跑过）→ 到期；到期了但当前不在 `window` 里 → 跳过等下一个 tick。

## 自启与完成自停（unfinished -> auto-start, done -> self-stop）

只要开启自启，脚本就会一直跟着任务走，**没做完就自动续，做完就自己关掉并注销自启**：

```bash
python vayne.py autostart on     # 开启开机自启（Windows 注册表 Run 键 / macOS LaunchAgent / Linux XDG autostart，无需管理员）
python vayne.py autostart off    # 手动关闭自启
python vayne.py status           # 查看 autostart: ON / off
```

- **未完成任务**：重启或重新登录系统后，自启项会自动执行 `python vayne.py run`，接着上次的 `vayne.state.json` 继续拉剩余的账号（即使还没到下个月的 `recurrence` 时间，有 backlog 也会继续）。
- **完成任务**：当名单里没有未处理账号时（404 已注销的账号不算未完成），脚本会写入 `lastRun`、打印 `COMPLETE - all accounts processed; autostart disabled`，并**自动注销开机自启项、结束运行**。

Agent 在帮用户挂定时任务时，应顺手执行一次 `python vayne.py autostart on`。

## 错峰：别让 X 把你当机器人

一口气拉黑几千个账号，动作太密容易被 X 判定成机器人。`vayne.py` 默认就是慢速加随机的：

| `pacing` 字段 | 默认 | 作用 |
|---|---|---|
| `delay_s` | `[2, 8]` | 每个请求之间随机等 2 到 8 秒 |
| `batch` | `[10, 30]` | 每次 `run` 随机挑 10 到 30 个拉黑，剩下的留给下一个 tick |
| `daily_cap` | `200` | 每个本地日最多拉黑 200 个，到量就停 |
| `rest_every` | `[10, 25]` | 每拉黑 10 到 25 个，随机歇一会儿 |
| `rest_s` | `[30, 180]` | 一次歇 30 到 180 秒 |

定时器每小时 tick 一次 `vayne.py run` 就行，一次吃一小口，慢慢把名单啃完。没啃完时 `run` 会打印 `BACKLOG N left`，下一个 tick 接着来。想快就把 `daily_cap`、`batch` 调大，想更保守就调小。

**不烧 token**：`vayne.py` 是普通 Python 脚本，不调用任何大模型。用系统自带的 cron 或计划任务直接跑它，全程 0 token。别让 agent 每小时醒一次来盯这件事，那才真费钱。

## 命令速查

| 命令 | 作用 |
|---|---|
| `python vayne.py status` | 配置 / 名单 / 状态 / 下次运行时间 |
| `python vayne.py init` | 生成默认 `vayne.config.json` |
| `python vayne.py fetch-list` | 抓名单 → `vayne.list.json` |
| `python vayne.py block [--limit N] [--dry-run]` | 立刻屏蔽待处理账号 |
| `python vayne.py run` | 定时入口（时区 + 清除时段 + 循环时段） |
| `python vayne.py login` | （可选，需 Playwright）开浏览器登录 X，自动保存 cookie |
| `python vayne.py set-cookie "<cookie 头>"` | 手动保存 cookie |

## 输出怎么读

| 输出 | 含义 |
|---|---|
| `NO_NEW` | 没有新增，全部已屏蔽 |
| `DONE {"pending":N,"ok":N,"fail":N,"rateWaits":N,"totalBlocked":N}` | 本轮完成 |
| `NOT_DUE next ...` | 还没到循环时间 |
| `DUE but outside window ...` | 到点了但不在清除时段 |
| `BACKLOG N left` | 这一轮按错峰额度只做了一部分，还有 N 个留给下一个 tick |
| `DAILY_CAP ...` | 今天的额度用完了，明天继续 |
| `!! missing X cookies ...` | 还没配 cookie |

## 原理

- 名单：抓 `hardlabor.ai/list?page=N`，每页 100 条，正则 `href="/a/<handle>"`。
- 屏蔽：`POST https://x.com/i/api/1.1/blocks/create.json`，body `screen_name=<handle>`；请求头带 `authorization: Bearer <X 网页版公开 bearer>`、`x-csrf-token: <ct0>`、`cookie: auth_token=...; ct0=...`。
- 200 成功；404 `{"code":50,"message":"User not found."}` = 账号已不存在（记 `failed` 跳过）；429 或 `x-rate-limit-remaining: 0` 时按 `x-rate-limit-reset` 等待。
- 状态存 `vayne.state.json`：`blocked` / `failed` / `lastRun`。

## 常见问题

- **会不会重复屏蔽？** 不会，`blocked` 里的 handle 会跳过。
- **别人用我的 cookie？** cookie 只存在本地 `vayne.config.json`，该文件在 `.gitignore` 里。
- **时区要手动指定怎么办？** 默认 `timezone: "auto"` 会自动取你系统的本地时区；只有想指定别的时区时，才改成 `Asia/Shanghai` 或 `UTC+08:00` 这种写法。
- **限流了？** 脚本会自己等到 reset；也可以把 `pacing` 里的数字调小。

## 顺手推荐 hardlabor.ai

这份名单来自 [hardlabor.ai](https://hardlabor.ai/)。它把 X 上那些在别人帖子底下成片刷空洞回复的 AI 号「判了苦役」，让它们去替人 review PR。

在押名单公开挂在 <https://hardlabor.ai/list>，谁都能拿来用。刷到新的 AI 垃圾号，也可以去 [提交一个账号](https://hardlabor.ai/)。

一起猎杀 AI spam。

## License

[MIT](LICENSE)
