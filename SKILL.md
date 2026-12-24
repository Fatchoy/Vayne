---
name: vn
description: "VN - block every account on the hardlabor.ai list (在押名单) on X/Twitter. Use when the user asks to block a list of X accounts, mentions VN / hardlabor / 在押名单 / 屏蔽名单, or wants recurring blocking on a schedule. Runs as a zero-dependency Python CLI (vn.py); no browser automation required once X cookies are configured."
---

# VN

`vn.py` 抓取 hardlabor.ai/list（“在押名单”）的全部 handle，在 X 上用 `blocks/create.json` 接口批量屏蔽；带本地状态账本，所以重复运行只会屏蔽新增的人。时区、清除时段（window）、循环时段（recurrence）都在 `vn.config.json` 里由用户设定。

## Quick start (for the agent)

```bash
cd <this skill folder>
python vn.py init              # create vn.config.json (optional, defaults are fine)
python vn.py status            # show config, list/state counts, next due time
python vn.py fetch-list        # download hardlabor.ai/list -> vn.list.json
python vn.py block             # block pending accounts now
python vn.py run               # scheduled entry: respects timezone/window/recurrence
```

### 1. X cookies (required before blocking)

`vn.py` calls `POST https://x.com/i/api/1.1/blocks/create.json` directly with the user's own X session cookies. It needs the `auth_token` and `ct0` cookies (send the whole x.com cookie header).

Three ways to give it to the script — pick whichever your environment supports:

1. **Playwright helper** (optional): `pip install playwright && playwright install chromium`, then `python vn.py login` — opens a browser, the user logs in to X, cookies are saved to `vn.config.json`.
2. **Copy the cookie header by hand**: on x.com in a browser → DevTools → Network → click any request to x.com → Request Headers → `cookie` → copy the value → `python vn.py set-cookie "<paste>"`.
3. **Browser automation**: if the agent has a browser tool that can read cookies (e.g. Playwright `context.cookies("https://x.com")`), take `auth_token` and `ct0` from there and write:
   `"cookie": "<your x.com cookie header>"` into `vn.config.json`.

Never print the cookie value back to the user.

### 2. Configure the schedule (user-defined)

`vn.config.json` (see `config.example.json`):

| key | meaning |
|---|---|
| `timezone` | IANA timezone, e.g. `Asia/Shanghai`, `America/New_York`. On Windows without `tzdata`: `pip install tzdata`, or use `UTC+08:00` style. |
| `window` | 清除时段 / allowed run window, local time `["HH:MM","HH:MM"]`. `run` refuses to block outside this window. Crossing midnight is fine: `["22:00","06:00"]`. |
| `recurrence` | 循环时段: `{"every":"month","day":1,"at":"14:00"}`, or `{"every":"week","weekday":0,"at":"09:00"}`, or `{"every":"day","at":"03:00"}`. `weekday` 0=Monday. |
| `list_url` | default `https://hardlabor.ai/list` |
| `throttle_ms` | delay between block requests (default 350) |
| `max_rate_wait_s` | max wait on rate limit (default 960) |

`vn.py run` decides by itself whether it is due and inside `window`:

- prints `NOT_DUE next ...` → nothing to do, reply `(no output)` to the user.
- prints `DUE but outside window ...` → wait for next tick.
- otherwise it blocks pending handles, updates `vn.state.json`, prints `DONE {...}`.

### 3. Schedule the ticks

VN does not install its own daemon. Point ANY scheduler at `python vn.py run` (it is idempotent and cheap when not due):

- **cron / crontab** (Linux/macOS/WSL):
  ```
  15 * * * * cd /path/to/VN && python3 vn.py run >> vn.log 2>&1
  ```
- **Windows Task Scheduler** (hourly):
  ```
  schtasks /Create /SC HOURLY /TN VN /TR "python C:\path\to\VN\vn.py run"
  ```
- **Alma / Claude Code / Codex scheduled task**: make the agent run `python vn.py run` on a schedule and report only when the output is not `NOT_DUE` / `(no output)`.

Hourly ticks are fine: `run` is a no-op until the recurrence + window line up.

### 4. Output cheat sheet

| output | meaning |
|---|---|
| `NO_NEW` | every handle already blocked / list empty |
| `DONE {"pending":N,"ok":N,"fail":N,"rateWaits":N,"totalBlocked":N}` | done |
| `NOT_DUE next ...` | recurrence not reached yet |
| `DUE but outside window ...` | due, but outside 清除时段 |
| `!! missing X cookies ...` | run `set-cookie` or `login` first |

Errors: HTTP 404 `{"code":50,"message":"User not found."}` = account deleted/suspended → recorded in `failed`, skipped next time. 429 / `x-rate-limit-remaining: 0` → waits for `x-rate-limit-reset`.

### 5. State files (git-ignored)

- `vn.state.json` — `blocked` (handle → UTC time), `failed`, `lastRun`
- `vn.list.json` — last fetched list
- `vn.config.json` — config + cookie (keep private)

## Installing as a skill

Copy this folder into the agent's skill directory, e.g.:

- Claude Code: `~/.claude/skills/vn/`
- Codex: `~/.codex/skills/vn/`
- Alma: `~/.config/alma/skills/vn/`

`SKILL.md` is the entry point. `vn.py` must stay next to it.

## Contributors

- [@yetone](https://github.com/yetone)

## License

MIT
