<img src="assets/quote-en.svg" alt="Let us hunt those who have fallen into darkness." width="100%">

<p align="center"><img src="assets/vayne.jpg" alt="Vayne" width="560"></p>

<h1 align="center">Vayne</h1>

<p align="center"><b>A skill toolkit that blocks AI auto-reply bots on X</b></p>

<p align="center">
  <a href="README.md">中文 README</a> ·
  <a href="SKILL.md">SKILL.md</a> ·
  MIT License
</p>

---

## What is this

Block every account on the hardlabor.ai list on X: an agent skill plus a zero-dependency CLI.

- Fetches the full list from <https://hardlabor.ai/list> (2808 X accounts)
- Blocks them one by one on **your own logged-in X account**
- Keeps a local ledger `vayne.state.json`, so re-runs only handle **new** accounts
- Timezone is auto-detected from the user's machine; the **blocking window** (`window`) and **recurrence** (`recurrence`) are set by the user
- Pure Python 3.9+ standard library — **no ego-lite, no Playwright required** (Playwright is only used by the optional `vayne.py login`)

## Hide (mute) vs block

| | Hide / mute (`mute`) | Block (`block`, default) |
|---|---|---|
| On X | Mute user | Block user |
| For you | Their posts stop appearing in your timeline | You do not see them and they cannot reply to your posts |
| For them | Unaffected; they are not notified | Their interaction with you is restricted |
| X endpoint | `mutes/users/create.json` | `blocks/create.json` |

State is tracked separately in `vayne.state.json` (`muted` vs `blocked`), so switching modes and re-running does not duplicate work. Switch with `python vayne.py set-mode mute` / `python vayne.py set-mode block`, or run `python vayne.py block --mode mute`.

## How an agent uses it

> **On first import, ask the user. Do not tell them to edit JSON by hand.** Timezone is auto-detected, so do not ask about it. Ask three things: 1) Should Vayne **hide (mute)** or **block** the accounts in the list? 2) Blocking window (`window`, e.g. `09:00-21:00`)? 3) Recurrence (e.g. monthly on the 1st at `14:00`)? Write their answers into `vayne.config.json` yourself (`mode` = `mute` or `block`) and set up the scheduler for them (cron / Task Scheduler / agent cron).
>
> **If the user ignores the question**: run a single cleanup (`fetch-list` + `block`) and do not create any recurring job.
>
> **When asking for the schedule, also explain the random-pacing mechanism**: tell the user we do not block everything in one go; requests are spread out with random intervals, random batch sizes, and a daily cap to avoid being flagged as a bot by X.
> - **Daily cap**: 200 accounts per day by default (`pacing.daily_cap`), with 10–30 per run (`pacing.batch`).
> - **How long it takes**: with hourly ticks (~20 per hour on average), clearing the current ~2,800-account list takes about 14–15 days. Small monthly additions are cleared in an hour or two. Run `python vayne.py status` and read the `estimate:` line for the exact day count of the current backlog, and tell it to the user.
> - Mention they can adjust it by saying "set the daily cap to X", and you will edit `pacing.daily_cap` for them.


### 1) Drop it into the skill directory

Copy the whole `Vayne/` folder into the agent's skills directory; `SKILL.md` is the entry point:

| Agent | Location |
|---|---|
| Claude Code | `~/.claude/skills/vayne/` |
| Codex | `~/.codex/skills/vayne/` |
| Alma | `~/.config/alma/skills/vayne/` |
| anything else | any agent that reads `SKILL.md` — just point it at this folder |

### 2) Init + fetch the list

```bash
cd <Vayne folder>
python vayne.py init          # create vayne.config.json (editable)
python vayne.py fetch-list    # download hardlabor.ai/list -> vayne.list.json
python vayne.py status        # config, list/state counts, next due time
```

### 3) Give Vayne your X session cookies

`vayne.py` calls X's `blocks/create.json` endpoint directly with **your own** X session cookies (it needs `auth_token` and `ct0`). Pick whichever method your environment supports:

1. **Playwright helper** (optional): `pip install playwright && playwright install chromium`, then `python vayne.py login` — a browser opens, you log in to X, the cookies are saved into `vayne.config.json`.
2. **Copy the cookie header manually**: open x.com → F12 → Network → click any x.com request → Request Headers → copy the whole `cookie` line → `python vayne.py set-cookie "<paste>"`.
3. **Agent browser tool**: if the agent can read cookies (e.g. Playwright `context.cookies("https://x.com")`), take `auth_token` and `ct0` and write them into the `cookie` field of `vayne.config.json`: `auth_token=...; ct0=...`.

> The cookie is your login credential — never commit it, never echo it back to the user.

### 4) Block

```bash
python vayne.py block                 # block everyone not blocked yet
python vayne.py block --limit 20      # only 20 at a time
python vayne.py block --dry-run       # rehearsal only, no real requests
python vayne.py run                   # scheduled entry: checks timezone / window / recurrence first
```

### 5) Scheduling (recurrence)

Vayne has no daemon: **point any scheduler at `python vayne.py run`** on a tick. It is idempotent — when it is not due it prints `NOT_DUE` and exits.

```bash
# cron (hourly tick; run decides whether to act)
15 * * * * cd /path/to/Vayne && python3 vayne.py run >> vayne.log 2>&1

# Windows Task Scheduler (hourly)
schtasks /Create /SC HOURLY /TN Vayne /TR "python C:\path\to\Vayne\vayne.py run"
```

You can also use the agent's own scheduler (Alma cron, Claude Code scheduled task, ...): have it run `python vayne.py run`; if the output is `NOT_DUE` or `NO_NEW`, reply `(no output)`; if it is `DONE {...}`, report it.

## `vayne.config.json`

| key | meaning | example |
|---|---|---|
| `timezone` | timezone, defaults to `auto` (matches the user's local machine timezone) | override with `Asia/Shanghai`, `America/New_York`, or `UTC+08:00` |
| `mode` | whether to **hide (mute)** or **block** accounts in the list | `block` (default) = block; `mute` = hide/mute |
| `window` | **blocking window**: only act inside this local-time window; may cross midnight | `["09:00", "21:00"]` or `["22:00", "06:00"]` |
| `recurrence` | **recurrence**: how often and at what time | `{"every":"month","day":1,"at":"14:00"}` · `{"every":"week","weekday":0,"at":"09:00"}` (0=Monday) · `{"every":"day","at":"03:00"}` |
| `list_url` | list URL | default `https://hardlabor.ai/list` |
| `cookie` | x.com cookie header (contains `auth_token`, `ct0`) | `auth_token=...; ct0=...` |
| `pacing` | **anti-bot pacing**: random delay, batch size, daily cap (see below) | defaults in the next section |
| `max_rate_wait_s` | max wait on rate limit (s) | default `960` |

`vayne.py run` logic: take the latest scheduled occurrence from `recurrence`; if `lastRun` is older than it (or never ran) → due; if due but now is outside `window` → skip until the next tick.

## Self-start and self-stop on completion

With autostart enabled, Vayne keeps working until the list is finished, **resuming after a reboot and removing itself when done**:

```bash
python vayne.py autostart on     # enable login autostart (Windows Run registry key / macOS LaunchAgent / Linux XDG autostart; no admin needed)
python vayne.py autostart off    # disable autostart manually
python vayne.py status           # shows autostart: ON / off
```

- **Unfinished**: after a reboot or re-login, autostart runs `python vayne.py run`, which resumes from `vayne.state.json` even if `recurrence` is not due yet, as long as `backlog` is still open.
- **Complete**: once no unprocessed accounts remain (404 deleted accounts do not count), `run` writes `lastRun`, prints `COMPLETE - all accounts processed; autostart disabled`, **removes its own autostart entry and exits**.

Agents setting up scheduled runs for a user should run `python vayne.py autostart on` as well.

## Pacing: don't look like a bot

Blocking thousands of accounts in one burst gets your X account flagged as a bot. `vayne.py` is slow and irregular by default:

| `pacing` key | default | what it does |
|---|---|---|
| `delay_s` | `[2, 8]` | random wait between requests, 2 to 8 seconds |
| `batch` | `[10, 30]` | each `run` blocks a random 10 to 30 accounts; the rest waits for the next tick |
| `daily_cap` | `200` | max blocks per local day; stops when reached |
| `rest_every` | `[10, 25]` | after 10 to 25 blocks, take a random rest |
| `rest_s` | `[30, 180]` | rest length in seconds |

Tick your scheduler hourly and let `vayne.py run` take one small bite at a time. While work remains it prints `BACKLOG N left` and the next tick continues. Raise `daily_cap` / `batch` to go faster, lower them to be more careful.

**No LLM tokens**: `vayne.py` is a plain Python script and calls no model. Run it straight from cron / Task Scheduler and it costs zero tokens. Don't wake an agent every hour to babysit it.

## Command reference

| command | what it does |
|---|---|
| `python vayne.py status` | config / list / state / next due |
| `python vayne.py init` | write the default `vayne.config.json` |
| `python vayne.py fetch-list` | download the list → `vayne.list.json` |
| `python vayne.py block [--limit N] [--dry-run]` | block pending accounts now |
| `python vayne.py run` | scheduled entry (timezone + window + recurrence) |
| `python vayne.py login` | (optional, needs Playwright) open a browser to sign in to X and save cookies |
| `python vayne.py set-cookie "<cookie header>"` | save a copied cookie header |

## Reading the output

| output | meaning |
|---|---|
| `NO_NEW` | nothing new, everything is blocked |
| `DONE {"pending":N,"ok":N,"fail":N,"rateWaits":N,"totalBlocked":N}` | done for this round |
| `NOT_DUE next ...` | recurrence not reached yet |
| `DUE but outside window ...` | due, but outside the blocking window |
| `BACKLOG N left` | this run used its pacing budget; N accounts wait for the next tick |
| `DAILY_CAP ...` | daily quota used up, try again tomorrow |
| `!! missing X cookies ...` | no cookie configured yet |

## How it works

- List: `hardlabor.ai/list?page=N`, 100 per page, regex `href="/a/<handle>"`.
- Block: `POST https://x.com/i/api/1.1/blocks/create.json`, body `screen_name=<handle>`; headers carry `authorization: Bearer <X web public bearer>`, `x-csrf-token: <ct0>`, `cookie: auth_token=...; ct0=...`.
- 200 = blocked; 404 `{"code":50,"message":"User not found."}` = account gone (recorded in `failed`, skipped next time); 429 or `x-rate-limit-remaining: 0` → wait until `x-rate-limit-reset`.
- State lives in `vayne.state.json`: `blocked` / `failed` / `lastRun`.

## FAQ

- **Will it block twice?** No — handles in `blocked` are skipped.
- **Who sees my cookie?** It stays in your local `vayne.config.json`, which is in `.gitignore`.
- **Need to override the timezone?** By default `timezone: "auto"` uses your system local timezone. Only set an explicit name like `Asia/Shanghai` or `UTC+08:00` if you want a different one.
- **Rate limited?** The script waits for the reset; you can also lower the `pacing` numbers.

## Also worth a look: hardlabor.ai

The list comes from [hardlabor.ai](https://hardlabor.ai/). It takes X accounts that flood other people's replies with empty AI comments and sentences them to hard labor, reviewing pull requests for people.

The list is public at <https://hardlabor.ai/list>, anyone can use it. If you run into a new AI spam account, [submit it](https://hardlabor.ai/).

Go hunt some AI spam.

## License

[MIT](LICENSE)
