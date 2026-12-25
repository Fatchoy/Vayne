---
name: vayne
description: "Vayne - block every account on the hardlabor.ai list (在押名单) on X/Twitter. Use when the user asks to block a list of X accounts, mentions Vayne / hardlabor / 在押名单 / 屏蔽名单, or wants recurring blocking on a schedule. Runs as a zero-dependency Python CLI (vayne.py); no browser automation required once X cookies are configured."
---

# Vayne

`vayne.py` 抓取 hardlabor.ai/list（“在押名单”）的全部 handle，在 X 上用 `blocks/create.json` 接口批量屏蔽；带本地状态账本，所以重复运行只会屏蔽新增的人。时区自动匹配用户本机时区（timezone = auto），清除时段（window）、循环时段（recurrence）由用户设定。

## First import: ask about scheduling (mandatory)

Before running on a fresh install, **ask the user** (never tell them to edit JSON by hand). Timezone is auto-matched (`"timezone": "auto"`), so never ask for timezone. Ask only these three things:
1. **Action mode: hide (隐藏) or block (屏蔽)?**
   - `mute` (**隐藏/静音**): their posts stop showing in the user's timeline, and they do not know. Endpoint `mutes/users/create.json`.
   - `block` (**屏蔽/拉黑**, default): full X block (`blocks/create.json`).
2. The clearing window (`window`, e.g. `09:00-21:00` local time, crossing midnight allowed).
3. The recurrence (`recurrence`, e.g. monthly on the 1st at `14:00`, weekly on Monday, or daily).

Take their answers, write them into `vayne.config.json` yourself (`mode`, `window`, `recurrence`; leave `timezone` as `auto` or omit it), and register the scheduler for them (OS cron / Task Scheduler, or your agent's scheduler). You can also switch anytime with `python vayne.py set-mode mute` / `set-mode block`, or pass `--mode mute|block` to `block`. State is tracked separately (`muted` and `blocked` in `vayne.state.json`).

**When asking about the schedule, also explain the random-pacing mechanism to the user (required):**
- **Why**: we do not block everything at once. Requests use random intervals (2–8s between calls, 30–180s rests every 10–25 blocks), random batch sizes, and a daily cap, so X does not flag the account as a bot.
- **Daily cap & batch**: 200 accounts per day by default (`pacing.daily_cap`); 10–30 per run (`pacing.batch`).
- **Estimated duration**: at hourly ticks (~20 per hour average), clearing the full ~2,800-account list takes **about 14–15 days**. Small monthly additions clear within an hour or two. Run `python vayne.py status` and quote the `estimate:` line for the exact day estimate.
- Tell the user they can change it by simply saying "set daily cap to X", and you edit `pacing.daily_cap` for them.

**If the user ignores the question or does not answer**: do only a one-off cleanup (`fetch-list` + `block`). **Do not create a recurring job.**

## Quick start (for the agent)

```bash
cd <this skill folder>
python vayne.py init              # create vayne.config.json (optional, defaults are fine)
python vayne.py status            # show config, list/state counts, next due time
python vayne.py fetch-list        # download hardlabor.ai/list -> vayne.list.json
python vayne.py block             # block pending accounts now
python vayne.py run               # scheduled entry: respects timezone/window/recurrence
```

### 1. X cookies (required before blocking)

`vayne.py` calls `POST https://x.com/i/api/1.1/blocks/create.json` directly with the user's own X session cookies. It needs the `auth_token` and `ct0` cookies (send the whole x.com cookie header).

Three ways to give it to the script — pick whichever your environment supports:

1. **Playwright helper** (optional): `pip install playwright && playwright install chromium`, then `python vayne.py login` — opens a browser, the user logs in to X, cookies are saved to `vayne.config.json`.
2. **Copy the cookie header by hand**: on x.com in a browser → DevTools → Network → click any request to x.com → Request Headers → `cookie` → copy the value → `python vayne.py set-cookie "<paste>"`.
3. **Browser automation**: if the agent has a browser tool that can read cookies (e.g. Playwright `context.cookies("https://x.com")`), take `auth_token` and `ct0` from there and write:
   `"cookie": "<your x.com cookie header>"` into `vayne.config.json`.

Never print the cookie value back to the user.

### 2. Configure the schedule (user-defined)

`vayne.config.json` (see `config.example.json`):

| key | meaning |
|---|---|
| `mode` | `block` (屏蔽, default) or `mute` (隐藏/静音). Separate state maps `blocked` and `muted` in `vayne.state.json`. |
| `timezone` | Default `"auto"` = automatically matches the user's local machine timezone (do not ask the user). Override only if requested: `Asia/Shanghai`, `America/New_York`, or `UTC+08:00`. |
| `window` | 清除时段 / allowed run window, local time `["HH:MM","HH:MM"]`. `run` refuses to block outside this window. Crossing midnight is fine: `["22:00","06:00"]`. |
| `recurrence` | 循环时段: `{"every":"month","day":1,"at":"14:00"}`, or `{"every":"week","weekday":0,"at":"09:00"}`, or `{"every":"day","at":"03:00"}`. `weekday` 0=Monday. |
| `list_url` | default `https://hardlabor.ai/list` |
| `pacing` | anti-bot pacing: `delay_s` [2,8], `batch` [10,30], `daily_cap` 200, `rest_every` [10,25], `rest_s` [30,180] |
| `max_rate_wait_s` | max wait on rate limit (default 960) |

`vayne.py run` decides by itself whether it is due and inside `window`:

- prints `NOT_DUE next ...` → nothing to do, reply `(no output)` to the user.
- prints `DUE but outside window ...` → wait for next tick.
- otherwise it blocks pending handles, updates `vayne.state.json`, prints `DONE {...}`.

Pacing: each run blocks a random `batch` (10-30 by default) with random delays and rests, and stops at `daily_cap` per local day. When work remains it prints `BACKLOG N left` and the next tick continues. The script never calls a model, so a cron tick costs zero LLM tokens.

### Self-start until done, self-stop when complete

Whenever you register a scheduler for the user, also run `python vayne.py autostart on` (no admin needed). With it enabled:
- If a reboot interrupts the run, Vayne resumes from `vayne.state.json` at next login even before `recurrence` is due.
- When the list is fully processed (404 accounts excluded), `vayne.py run` removes its own autostart entry, prints `COMPLETE ... autostart disabled`, and stops.
- Users can toggle it manually with `python vayne.py autostart off`.

### 3. Schedule the ticks

Vayne does not install its own daemon. Point ANY scheduler at `python vayne.py run` (it is idempotent and cheap when not due):

- **cron / crontab** (Linux/macOS/WSL):
  ```
  15 * * * * cd /path/to/Vayne && python3 vayne.py run >> vayne.log 2>&1
  ```
- **Windows Task Scheduler** (hourly):
  ```
  schtasks /Create /SC HOURLY /TN Vayne /TR "python C:\path\to\Vayne\vayne.py run"
  ```
- **Alma / Claude Code / Codex scheduled task**: works, but each agent turn costs tokens. Prefer OS cron / Task Scheduler when you can: the script needs no model.

Hourly ticks are fine: `run` is a no-op until the recurrence + window line up.

### 4. Output cheat sheet

| output | meaning |
|---|---|
| `NO_NEW` | every handle already blocked / list empty |
| `DONE {"pending":N,"ok":N,"fail":N,"rateWaits":N,"totalBlocked":N}` | done |
| `NOT_DUE next ...` | recurrence not reached yet |
| `DUE but outside window ...` | due, but outside 清除时段 |
| `BACKLOG N left` | pacing budget used up; next tick continues |
| `DAILY_CAP ...` | daily cap reached for today |
| `!! missing X cookies ...` | run `set-cookie` or `login` first |

Errors: HTTP 404 `{"code":50,"message":"User not found."}` = account deleted/suspended → recorded in `failed`, skipped next time. 429 / `x-rate-limit-remaining: 0` → waits for `x-rate-limit-reset`.

### 5. State files (git-ignored)

- `vayne.state.json` — `blocked` (handle → UTC time), `failed`, `lastRun`
- `vayne.list.json` — last fetched list
- `vayne.config.json` — config + cookie (keep private)

## Installing as a skill

Copy this folder into the agent's skill directory, e.g.:

- Claude Code: `~/.claude/skills/vayne/`
- Codex: `~/.codex/skills/vayne/`
- Alma: `~/.config/alma/skills/vayne/`

`SKILL.md` is the entry point. `vayne.py` must stay next to it.

## Contributors

- [@yetone](https://github.com/yetone)

## License

MIT
