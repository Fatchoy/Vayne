<img src="assets/quote-en.svg" alt="Let us hunt those who have fallen into darkness." width="100%">

<p align="center"><img src="assets/vayne.jpg" alt="Vayne" width="560"></p>

<h1 align="center">VN</h1>

<p align="center"><b>Block every account on the hardlabor.ai list on X — an agent skill + a zero-dependency CLI.</b></p>

<p align="center">
  <a href="README.md">中文 README</a> ·
  <a href="SKILL.md">SKILL.md</a> ·
  MIT License
</p>

---

## What is this

- Fetches the full list from <https://hardlabor.ai/list> (2808 X accounts)
- Blocks them one by one on **your own logged-in X account**
- Keeps a local ledger `vn.state.json`, so re-runs only handle **new** accounts
- Timezone, the **blocking window** (`window`) and the **recurrence** (`recurrence`) are all set by the user in `vn.config.json`
- Pure Python 3.9+ standard library — **no ego-lite, no Playwright required** (Playwright is only used by the optional `vn.py login`)

## How an agent uses it

### 1) Drop it into the skill directory

Copy the whole `VN/` folder into the agent's skills directory; `SKILL.md` is the entry point:

| Agent | Location |
|---|---|
| Claude Code | `~/.claude/skills/vn/` |
| Codex | `~/.codex/skills/vn/` |
| Alma | `~/.config/alma/skills/vn/` |
| anything else | any agent that reads `SKILL.md` — just point it at this folder |

### 2) Init + fetch the list

```bash
cd <VN folder>
python vn.py init          # create vn.config.json (editable)
python vn.py fetch-list    # download hardlabor.ai/list -> vn.list.json
python vn.py status        # config, list/state counts, next due time
```

### 3) Give VN your X session cookies

`vn.py` calls X's `blocks/create.json` endpoint directly with **your own** X session cookies (it needs `auth_token` and `ct0`). Pick whichever method your environment supports:

1. **Playwright helper** (optional): `pip install playwright && playwright install chromium`, then `python vn.py login` — a browser opens, you log in to X, the cookies are saved into `vn.config.json`.
2. **Copy the cookie header manually**: open x.com → F12 → Network → click any x.com request → Request Headers → copy the whole `cookie` line → `python vn.py set-cookie "<paste>"`.
3. **Agent browser tool**: if the agent can read cookies (e.g. Playwright `context.cookies("https://x.com")`), take `auth_token` and `ct0` and write them into the `cookie` field of `vn.config.json`: `auth_token=...; ct0=...`.

> The cookie is your login credential — never commit it, never echo it back to the user.

### 4) Block

```bash
python vn.py block                 # block everyone not blocked yet
python vn.py block --limit 20      # only 20 at a time
python vn.py block --dry-run       # rehearsal only, no real requests
python vn.py run                   # scheduled entry: checks timezone / window / recurrence first
```

### 5) Scheduling (recurrence)

VN has no daemon: **point any scheduler at `python vn.py run`** on a tick. It is idempotent — when it is not due it prints `NOT_DUE` and exits.

```bash
# cron (hourly tick; run decides whether to act)
15 * * * * cd /path/to/VN && python3 vn.py run >> vn.log 2>&1

# Windows Task Scheduler (hourly)
schtasks /Create /SC HOURLY /TN VN /TR "python C:\path\to\VN\vn.py run"
```

You can also use the agent's own scheduler (Alma cron, Claude Code scheduled task, ...): have it run `python vn.py run`; if the output is `NOT_DUE` or `NO_NEW`, reply `(no output)`; if it is `DONE {...}`, report it.

## `vn.config.json`

| key | meaning | example |
|---|---|---|
| `timezone` | IANA timezone | `Asia/Shanghai`, `America/New_York`; on Windows without tzdata run `pip install tzdata`, or write `UTC+08:00` |
| `window` | **blocking window**: only act inside this local-time window; may cross midnight | `["09:00", "21:00"]` or `["22:00", "06:00"]` |
| `recurrence` | **recurrence**: how often and at what time | `{"every":"month","day":1,"at":"14:00"}` · `{"every":"week","weekday":0,"at":"09:00"}` (0=Monday) · `{"every":"day","at":"03:00"}` |
| `list_url` | list URL | default `https://hardlabor.ai/list` |
| `cookie` | x.com cookie header (contains `auth_token`, `ct0`) | `auth_token=...; ct0=...` |
| `throttle_ms` | delay between requests (ms) | default `350` |
| `max_rate_wait_s` | max wait on rate limit (s) | default `960` |

`vn.py run` logic: take the latest scheduled occurrence from `recurrence`; if `lastRun` is older than it (or never ran) → due; if due but now is outside `window` → skip until the next tick.

## Command reference

| command | what it does |
|---|---|
| `python vn.py status` | config / list / state / next due |
| `python vn.py init` | write the default `vn.config.json` |
| `python vn.py fetch-list` | download the list → `vn.list.json` |
| `python vn.py block [--limit N] [--dry-run]` | block pending accounts now |
| `python vn.py run` | scheduled entry (timezone + window + recurrence) |
| `python vn.py login` | (optional, needs Playwright) open a browser to sign in to X and save cookies |
| `python vn.py set-cookie "<cookie header>"` | save a copied cookie header |

## Reading the output

| output | meaning |
|---|---|
| `NO_NEW` | nothing new, everything is blocked |
| `DONE {"pending":N,"ok":N,"fail":N,"rateWaits":N,"totalBlocked":N}` | done for this round |
| `NOT_DUE next ...` | recurrence not reached yet |
| `DUE but outside window ...` | due, but outside the blocking window |
| `!! missing X cookies ...` | no cookie configured yet |

## How it works

- List: `hardlabor.ai/list?page=N`, 100 per page, regex `href="/a/<handle>"`.
- Block: `POST https://x.com/i/api/1.1/blocks/create.json`, body `screen_name=<handle>`; headers carry `authorization: Bearer <X web public bearer>`, `x-csrf-token: <ct0>`, `cookie: auth_token=...; ct0=...`.
- 200 = blocked; 404 `{"code":50,"message":"User not found."}` = account gone (recorded in `failed`, skipped next time); 429 or `x-rate-limit-remaining: 0` → wait until `x-rate-limit-reset`.
- State lives in `vn.state.json`: `blocked` / `failed` / `lastRun`.

## FAQ

- **Will it block twice?** No — handles in `blocked` are skipped.
- **Who sees my cookie?** It stays in your local `vn.config.json`, which is in `.gitignore`.
- **Windows can't find the timezone?** `pip install tzdata`, or write `timezone` as `UTC+08:00`.
- **Rate limited?** The script waits for the reset; you can also raise `throttle_ms`.

## Also worth a look: hardlabor.ai

The list comes from [hardlabor.ai](https://hardlabor.ai/). It takes X accounts that flood other people's replies with empty AI comments and sentences them to hard labor, reviewing pull requests for people.

The list is public at <https://hardlabor.ai/list>, anyone can use it. If you run into a new AI spam account, [submit it](https://hardlabor.ai/).

Go hunt some AI spam.

## Contributors

- [@yetone](https://github.com/yetone)

## License

[MIT](LICENSE)
