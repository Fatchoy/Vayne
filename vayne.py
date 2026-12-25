#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Vayne - block every account on the hardlabor.ai list on X (Twitter).

Pure standard library (Python 3.9+). No browser, no third-party packages
needed for blocking. Optional: `pip install playwright` only for `vayne.py login`.

Commands
  python vayne.py status                 show config + list/state summary + next due
  python vayne.py init                   write vayne.config.json from defaults
  python vayne.py fetch-list             download the list to vayne.list.json
  python vayne.py block [--limit N] [--dry-run]   block pending handles now
  python vayne.py run                    scheduled entry: check timezone/window/recurrence, then block
  python vayne.py login                  optional Playwright helper to capture X cookies
  python vayne.py set-cookie "<string>"  save a copied x.com cookie header into vayne.config.json
"""
from __future__ import annotations

import argparse
import json
import math
import os
import random
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
CONFIG_PATH = HERE / "vayne.config.json"
STATE_PATH = HERE / "vayne.state.json"
LIST_PATH = HERE / "vayne.list.json"

LIST_URL = "https://hardlabor.ai/list"
BLOCK_URL = "https://x.com/i/api/1.1/blocks/create.json"
MUTE_URL = "https://x.com/i/api/1.1/mutes/users/create.json"
MODES = ("block", "mute")  # block = 屏蔽(拉黑); mute = 隐藏(静音)
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")
# Public bearer token embedded in X's web client JS (same for everyone, not a secret).
DEFAULT_BEARER = "AAAAAAAAAAAAAAAAAAAAANRILgAAAAAAnNwIzUejRCOuH5E6I8xnZz4puTs%3D1Zv7ttfk8LF81IUq16cHjhLTvJu4FA33AGWWjCpTnA"

DEFAULTS = {
    "mode": "block",                           # block = 屏蔽（拉黑）; mute = 隐藏（静音，只收起帖子，对方不知道）
    "timezone": "auto",                       # "auto" = match system local timezone; or set an IANA name / "UTC+08:00"
    "window": ["00:00", "23:59"],              # 清除时段: only block inside this local-time window (can cross midnight)
    "recurrence": {"every": "month", "day": 1, "at": "14:00"},  # 循环时段
    "list_url": LIST_URL,
    "cookie": "",                              # x.com cookie header: auth_token=...; ct0=...
    "bearer": DEFAULT_BEARER,
    "pacing": {                                 # anti-bot pacing: keep it slow and irregular
        "delay_s": [2, 8],                      # random wait between block requests (seconds)
        "batch": [10, 30],                      # random number of blocks per run
        "daily_cap": 200,                       # max blocks per local day
        "rest_every": [10, 25],                 # after this many blocks take a rest
        "rest_s": [30, 180],                    # rest duration (seconds)
    },
    "max_rate_wait_s": 960,
}


def out(*a):
    try:
        print(*a)
    except UnicodeEncodeError:
        print(*a, file=sys.stderr)


# ------------------------------------------------------------------ config / state

def load_config():
    cfg = dict(DEFAULTS)
    if CONFIG_PATH.exists():
        try:
            user = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            cfg.update(user)
        except Exception as e:
            out(f"!! cannot parse {CONFIG_PATH}: {e}")
    return cfg


def save_config(cfg):
    CONFIG_PATH.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")


def load_state():
    if STATE_PATH.exists():
        try:
            s = json.loads(STATE_PATH.read_text(encoding="utf-8"))
            s.setdefault("blocked", {})
            s.setdefault("muted", {})
            s.setdefault("failed", {})
            s.setdefault("lastRun", None)
            return s
        except Exception as e:
            out(f"!! cannot parse {STATE_PATH}: {e}")
    return {"blocked": {}, "muted": {}, "failed": {}, "lastRun": None}


def save_state(state):
    STATE_PATH.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")


def load_list():
    if LIST_PATH.exists():
        try:
            d = json.loads(LIST_PATH.read_text(encoding="utf-8"))
            return d.get("handles") or []
        except Exception:
            pass
    return []


# ------------------------------------------------------------------ time helpers

WINDOWS_TZ_TO_IANA = {
    "China Standard Time": "Asia/Shanghai", "Taipei Standard Time": "Asia/Taipei",
    "Hong Kong Standard Time": "Asia/Hong_Kong", "Singapore Standard Time": "Asia/Singapore",
    "Japan Standard Time": "Asia/Tokyo", "Korea Standard Time": "Asia/Seoul",
    "Eastern Standard Time": "America/New_York", "Central Standard Time": "America/Chicago",
    "Mountain Standard Time": "America/Denver", "Pacific Standard Time": "America/Los_Angeles",
    "GMT Standard Time": "Europe/London", "W. Europe Standard Time": "Europe/Berlin",
    "Central Europe Standard Time": "Europe/Paris", "Romance Standard Time": "Europe/Paris",
    "AUS Eastern Standard Time": "Australia/Sydney",
}


def local_tz():
    """Auto-detect the machine's local timezone as a tzinfo."""
    import subprocess
    try:
        link = Path("/etc/localtime").resolve()
        m = str(link).split("zoneinfo/")[-1]
        if m and m != str(link):
            try:
                from zoneinfo import ZoneInfo
                return ZoneInfo(m)
            except Exception:
                pass
    except Exception:
        pass
    try:
        r = subprocess.run(["tzutil", "/g"], capture_output=True, text=True, timeout=5)
        win_name = (r.stdout or "").strip()
        iana = WINDOWS_TZ_TO_IANA.get(win_name)
        if iana:
            try:
                from zoneinfo import ZoneInfo
                return ZoneInfo(iana)
            except Exception:
                pass
    except Exception:
        pass
    return datetime.now().astimezone().tzinfo


def get_tz(name):
    if not name or name == "auto":
        return local_tz()
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo(name)
    except Exception:
        m = re.match(r"^(?:UTC)?\s*([+-])(\d{1,2})(?::?(\d{2}))?$", (name or "").strip())
        if m:
            sign = 1 if m.group(1) == "+" else -1
            return timezone(sign * timedelta(hours=int(m.group(2)), minutes=int(m.group(3) or 0)))
        return timezone.utc


def parse_hhmm(s):
    h, m = (s or "00:00").split(":")
    return int(h), int(m)


def in_window(now_local, window):
    """window = ["HH:MM","HH:MM"]; may cross midnight (e.g. 22:00 -> 06:00)."""
    if not window:
        return True
    start = now_local.replace(hour=parse_hhmm(window[0])[0], minute=parse_hhmm(window[0])[1], second=0, microsecond=0)
    end = now_local.replace(hour=parse_hhmm(window[1])[0], minute=parse_hhmm(window[1])[1], second=0, microsecond=0)
    if start <= end:
        return start <= now_local <= end
    return now_local >= start or now_local <= end


def last_occurrence(now_local, rec):
    every = (rec or {}).get("every", "month")
    at = (rec or {}).get("at", "00:00")
    h, m = parse_hhmm(at)

    def at_time(d):
        return d.replace(hour=h, minute=m, second=0, microsecond=0)

    if every == "day":
        occ = at_time(now_local)
        return occ if occ <= now_local else occ - timedelta(days=1)

    if every == "week":
        wd = int(rec.get("weekday", 0))  # 0 = Monday ... 6 = Sunday
        occ = at_time(now_local) - timedelta(days=(now_local.weekday() - wd) % 7)
        return occ if occ <= now_local else occ - timedelta(days=7)

    # month
    day = max(1, min(28, int(rec.get("day", 1))))
    occ = at_time(now_local).replace(day=day)
    if occ > now_local:
        first = now_local.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        prev = first - timedelta(days=1)
        occ = at_time(prev).replace(day=min(day, 28))
    return occ


def next_occurrence(now_local, rec):
    every = (rec or {}).get("every", "month")
    at = (rec or {}).get("at", "00:00")
    h, m = parse_hhmm(at)
    occ = last_occurrence(now_local, rec)
    if every == "day":
        nxt = occ + timedelta(days=1)
    elif every == "week":
        nxt = occ + timedelta(days=7)
    else:
        y, mo = occ.year, occ.month + 1
        if mo > 12:
            y, mo = y + 1, 1
        nxt = occ.replace(year=y, month=mo, day=min(28, int(rec.get("day", 1))))
    return nxt.replace(hour=h, minute=m, second=0, microsecond=0)


# ------------------------------------------------------------------ HTTP

def http_get_text(url, tries=5, timeout=60):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"user-agent": UA, "accept-language": "en"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode("utf-8", "replace")
        except Exception as e:
            last = e
            time.sleep(1.5 + i * 2)
    raise last


def fetch_list(list_url):
    handles, seen = [], set()
    page = 1
    while page <= 200:
        sep = "&" if "?" in list_url else "?"
        html = http_get_text(f"{list_url}{sep}page={page}")
        hs = []
        for m in re.finditer(r'href="/a/([A-Za-z0-9_]+)"', html):
            h = m.group(1)
            if h not in hs:
                hs.append(h)
        if not hs:
            break
        for h in hs:
            if h not in seen:
                seen.add(h)
                handles.append(h)
        if len(hs) < 100:
            break
        page += 1
        time.sleep(0.3)
    return handles


def extract_ct0(cookie):
    m = re.search(r"(?:^|;\s*)ct0=([^;]+)", cookie or "")
    return m.group(1) if m else ""


def x_block(handle, cookie, ct0, bearer, timeout=30, url=BLOCK_URL):
    body = urllib.parse.urlencode({"screen_name": handle}).encode()
    headers = {
        "authorization": "Bearer " + bearer,
        "x-csrf-token": ct0,
        "x-twitter-auth-type": "OAuth2Session",
        "x-twitter-active-user": "yes",
        "x-twitter-client-language": "en",
        "content-type": "application/x-www-form-urlencoded",
        "cookie": cookie,
        "user-agent": UA,
        "referer": "https://x.com/",
        "origin": "https://x.com",
    }
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode("utf-8", "replace"), {k.lower(): v for k, v in r.headers.items()}
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace"), {k.lower(): v for k, v in e.headers.items()}
    except Exception as e:
        return -1, str(e), {}


# ------------------------------------------------------------------ blocking

def block_pending(cfg, state, handles, limit=None, dry_run=False, mode=None):
    cookie = (cfg.get("cookie") or "").strip()
    ct0 = extract_ct0(cookie)
    if (not cookie or not ct0 or "auth_token=" not in cookie) and not dry_run:
        out("!! missing X cookies. Put your x.com cookie header into vayne.config.json (key: cookie),")
        out("   or run `python vayne.py set-cookie \"<cookie header>\"` / `python vayne.py login`.")
        return 2

    mode = (mode or cfg.get("mode") or "block").lower()
    if mode not in MODES:
        out(f"!! unknown mode {mode!r}; use 'block' (屏蔽) or 'mute' (隐藏)")
        return 2
    verb = "mute" if mode == "mute" else "block"
    endpoint = MUTE_URL if mode == "mute" else BLOCK_URL
    done_map = state.setdefault("muted" if mode == "mute" else "blocked", {})

    bearer = cfg.get("bearer") or DEFAULT_BEARER
    max_wait = int(cfg.get("max_rate_wait_s", 960))
    pacing = cfg.get("pacing") or {}
    delay_lo, delay_hi = (pacing.get("delay_s") or [2, 8])[:2]
    batch_lo, batch_hi = (pacing.get("batch") or [10, 30])[:2]
    daily_cap = int(pacing.get("daily_cap", 200))
    rest_lo, rest_hi = (pacing.get("rest_every") or [10, 25])[:2]
    rest_s_lo, rest_s_hi = (pacing.get("rest_s") or [30, 180])[:2]

    failed = state["failed"]
    pending = [h for h in handles if h not in done_map]
    if not pending:
        out("NO_NEW")
        return 0

    tz = get_tz(cfg.get("timezone", "auto"))
    today = datetime.now(tz).strftime("%Y-%m-%d")
    daily = state.get("daily") or {}
    if daily.get("date") != today:
        daily = {"date": today, "count": 0}
    state["daily"] = daily
    left_today = daily_cap - int(daily.get("count", 0))
    if left_today <= 0:
        out(f"DAILY_CAP {daily_cap} reached for {today}; waiting for tomorrow")
        return 0

    if limit:
        budget = int(limit)
    else:
        budget = random.randint(int(batch_lo), int(batch_hi))
    budget = max(0, min(budget, left_today, len(pending)))
    if budget == 0:
        out("NO_NEW")
        return 0

    out(f"mode {mode} ({verb}) pending {len(pending)} this_run {budget} daily {daily.get('count', 0)}/{daily_cap}")
    ok = fail = waits = 0
    next_rest_at = random.randint(int(rest_lo), int(rest_hi))

    for i, h in enumerate(pending[:budget], 1):
        time.sleep(random.uniform(float(delay_lo), float(delay_hi)))
        status, body, hdr = 0, "", {}
        for attempt in range(4 if not dry_run else 0):
            status, body, hdr = x_block(h, cookie, ct0, bearer, url=endpoint)
            if status == 200:
                break
            remaining = int(hdr.get("x-rate-limit-remaining", "999") or 999)
            reset = int(hdr.get("x-rate-limit-reset", "0") or 0)
            if status == 429 or remaining <= 0:
                wait = max(5, min(reset - time.time() + 5, max_wait)) if reset else 60
                waits += 1
                out(f"rate limit, waiting {int(wait)}s ...")
                time.sleep(wait)
                continue
            if '"code":160' in body or "already" in body.lower():
                status = 200
            break

        if dry_run:
            status = 200
        if status == 200:
            if dry_run:
                out(f"[dry-run] would {mode} {h}")
            else:
                done_map[h] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                failed.pop(h, None)
                daily["count"] = int(daily.get("count", 0)) + 1
            ok += 1
        else:
            failed[h] = {"status": status, "at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                         "body": (body or "")[:160]}
            fail += 1
            if fail <= 5:
                out(f"FAIL {h} {status} {body[:100]}")

        if i % 25 == 0:
            if not dry_run:
                save_state(state)
            out(f"progress {i}/{budget} ok {ok} fail {fail} waits {waits}")

        if i < budget and i >= next_rest_at:
            rs = random.uniform(float(rest_s_lo), float(rest_s_hi))
            out(f"rest {int(rs)}s ...")
            time.sleep(rs)
            next_rest_at = i + random.randint(int(rest_lo), int(rest_hi))

    if not dry_run:
        save_state(state)
    remaining = len([x for x in handles if x not in done_map])
    out(f"DONE {json.dumps({'mode': mode, 'pending': len(pending), 'this_run': budget, 'ok': ok, 'fail': fail, 'rateWaits': waits, 'remaining': remaining, 'totalDone': len(done_map)})}")
    return 0


# ------------------------------------------------------------------ autostart

AUTOSTART_NAME = "Vayne"


def _launch_cmd():
    script = str(Path(__file__).resolve())
    if os.name == "nt":
        pyw = Path(sys.executable).with_name("pythonw.exe")
        exe = str(pyw) if pyw.exists() else sys.executable
        return f'"{exe}" "{script}" run'
    return f'"{sys.executable}" "{script}" run'


def is_autostart_enabled() -> bool:
    try:
        if os.name == "nt":
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run") as k:
                winreg.QueryValueEx(k, AUTOSTART_NAME)
                return True
        elif sys.platform == "darwin":
            return (Path.home() / "Library" / "LaunchAgents" / f"com.{AUTOSTART_NAME.lower()}.plist").exists()
        else:
            return (Path.home() / ".config" / "autostart" / f"{AUTOSTART_NAME.lower()}.desktop").exists()
    except Exception:
        return False
    return False


def set_autostart(enable: bool) -> bool:
    """Register or remove OS login autostart. Returns True on success."""
    cmd = _launch_cmd()
    try:
        if os.name == "nt":
            import winreg
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run") as k:
                if enable:
                    winreg.SetValueEx(k, AUTOSTART_NAME, 0, winreg.REG_SZ, cmd)
                else:
                    try:
                        winreg.DeleteValue(k, AUTOSTART_NAME)
                    except FileNotFoundError:
                        pass
            return True
        if sys.platform == "darwin":
            pl = Path.home() / "Library" / "LaunchAgents" / f"com.{AUTOSTART_NAME.lower()}.plist"
            if enable:
                pl.parent.mkdir(parents=True, exist_ok=True)
                plist = (
                    '<?xml version="1.0" encoding="UTF-8"?>\n'
                    '<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">\n'
                    '<plist version="1.0"><dict>\n'
                    f'  <key>Label</key><string>com.{AUTOSTART_NAME.lower()}</string>\n'
                    f'  <key>ProgramArguments</key><array><string>{sys.executable}</string><string>{Path(__file__).resolve()}</string><string>run</string></array>\n'
                    '  <key>RunAtLoad</key><true/>\n'
                    '</dict></plist>\n'
                )
                pl.write_text(plist, encoding="utf-8")
            elif pl.exists():
                pl.unlink()
            return True
        d = Path.home() / ".config" / "autostart" / f"{AUTOSTART_NAME.lower()}.desktop"
        if enable:
            d.parent.mkdir(parents=True, exist_ok=True)
            d.write_text(f"[Desktop Entry]\nType=Application\nName=Vayne\nExec={cmd}\nX-GNOME-Autostart-enabled=true\n", encoding="utf-8")
        elif d.exists():
            d.unlink()
        return True
    except Exception as e:
        out(f"!! failed to set autostart: {e}")
        return False


def _finish_if_complete(state, left_count):
    """When the backlog is completely cleared, turn off autostart (self-stop)."""
    if left_count == 0:
        was = is_autostart_enabled()
        if was:
            set_autostart(False)
        state["autostart"] = False
        out(f"COMPLETE - all accounts processed; autostart {'disabled' if was else 'already off'}")


# ------------------------------------------------------------------ commands

def cmd_status(_args):
    cfg = load_config()
    state = load_state()
    handles = load_list()
    tz = get_tz(cfg.get("timezone", "auto"))
    now = datetime.now(tz)
    rec = cfg.get("recurrence") or {}
    out(f"config : {CONFIG_PATH}")
    out(f"timezone: {cfg.get('timezone', 'auto')} -> {getattr(now.tzinfo, 'key', str(now.tzinfo))}  now {now.strftime('%Y-%m-%d %H:%M')}")
    out(f"window  : {cfg.get('window')}  in_window={in_window(now, cfg.get('window'))}")
    out(f"recurrence: {json.dumps(rec, ensure_ascii=False)}  next {next_occurrence(now, rec).strftime('%Y-%m-%d %H:%M')}")
    out(f"cookie  : {'yes' if cfg.get('cookie') else 'NO - set it with `vayne.py set-cookie` or `vayne.py login`'}")
    out(f"list    : {len(handles)} handles" + ("" if handles else " (run `vayne.py fetch-list` first)"))
    mode = (cfg.get("mode") or "block").lower()
    done_key = "muted" if mode == "mute" else "blocked"
    out(f"mode    : {mode} ({'hide/mute' if mode == 'mute' else 'block'})")
    out(f"blocked : {len(state['blocked'])}   muted: {len(state.get('muted', {}))}   failed: {len(state['failed'])}")
    out(f"pending : {len([h for h in handles if h not in state.get(done_key, {})])} (for current mode)")
    out(f"lastRun : {state.get('lastRun')}")
    out(f"pacing  : {json.dumps(cfg.get('pacing') or {}, ensure_ascii=False)}")
    out(f"daily   : {json.dumps(state.get('daily') or {}, ensure_ascii=False)}  backlog={bool(state.get('backlog'))}")
    pending_n = len([h for h in handles if h not in state.get(done_key, {})])
    cap = int((cfg.get('pacing') or {}).get('daily_cap', 200))
    if pending_n > 0 and cap > 0:
        days = math.ceil(pending_n / cap)
        out(f"estimate: daily cap {cap}/day -> about {days} day(s) to clear {pending_n} pending")
    out(f"autostart: {'ON (auto-starts at login until complete)' if is_autostart_enabled() else 'off'}")
    return 0


def cmd_init(_args):
    if CONFIG_PATH.exists():
        out(f"exists: {CONFIG_PATH}")
        return 0
    save_config(dict(DEFAULTS))
    out(f"wrote {CONFIG_PATH}")
    return 0


def cmd_fetch_list(_args):
    cfg = load_config()
    handles = fetch_list(cfg.get("list_url") or LIST_URL)
    LIST_PATH.write_text(json.dumps({"fetchedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                                      "count": len(handles), "handles": handles}, ensure_ascii=False), encoding="utf-8")
    out(f"fetched {len(handles)} handles -> {LIST_PATH}")
    return 0


def cmd_block(args):
    cfg = load_config()
    state = load_state()
    handles = load_list()
    if not handles:
        out("list is empty - run `python vayne.py fetch-list` first")
        return 1
    return block_pending(cfg, state, handles, limit=args.limit, dry_run=args.dry_run, mode=getattr(args, "mode", None))


def cmd_run(_args):
    cfg = load_config()
    state = load_state()
    tz = get_tz(cfg.get("timezone", "auto"))
    now = datetime.now(tz)
    rec = cfg.get("recurrence") or {}

    last_raw = state.get("lastRun")
    last = None
    if last_raw:
        try:
            last = datetime.fromisoformat(last_raw.replace("Z", "+00:00"))
        except Exception:
            last = None

    occ = last_occurrence(now, rec)
    occ_utc = occ.astimezone(timezone.utc)
    due_cycle = last is None or last < occ_utc
    backlog = bool(state.get("backlog"))

    backlog = backlog or bool(state.get("backlog"))
    if not due_cycle and not backlog:
        handles_now = load_list()
        mode_now = (cfg.get("mode") or "block").lower()
        done_now = state.get("muted" if mode_now == "mute" else "blocked", {})
        perm_failed = {h for h, v in state.get("failed", {}).items() if isinstance(v, dict) and v.get("status") == 404}
        left_now = [h for h in handles_now if h not in done_now and h not in perm_failed]
        if handles_now and not left_now:
            _finish_if_complete(state, 0)
            save_state(state)
        else:
            out(f"NOT_DUE next {next_occurrence(now, rec).strftime('%Y-%m-%d %H:%M')} ({cfg.get('timezone', 'auto')})")
        return 0
    if not in_window(now, cfg.get("window")):
        out(f"DUE but outside window {cfg.get('window')} - skip for now")
        return 0

    if due_cycle and not backlog:
        # start of a new cycle: refresh the list once
        handles = fetch_list(cfg.get("list_url") or LIST_URL)
        LIST_PATH.write_text(json.dumps({"fetchedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                                          "count": len(handles), "handles": handles}, ensure_ascii=False), encoding="utf-8")
        state["backlog"] = True
        save_state(state)
    else:
        handles = load_list()
        if not handles:
            handles = fetch_list(cfg.get("list_url") or LIST_URL)

    mode = (cfg.get("mode") or "block").lower()
    done_map = state.setdefault("muted" if mode == "mute" else "blocked", {})
    rc = block_pending(cfg, state, handles, mode=mode)
    if rc == 0:
        perm_failed = {h for h, v in state.get("failed", {}).items() if isinstance(v, dict) and v.get("status") == 404}
        left = [h for h in handles if h not in done_map and h not in perm_failed]
        if not left:
            state["lastRun"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            state["backlog"] = False
            _finish_if_complete(state, 0)
            save_state(state)
        else:
            out(f"BACKLOG {len(left)} left - next tick continues")
    return rc


def cmd_autostart(args):
    enable = args.action == "on"
    ok = set_autostart(enable)
    state = load_state()
    state["autostart"] = enable and ok
    save_state(state)
    out(f"autostart {'enabled' if (enable and ok) else ('disabled' if ok else 'FAILED')}")


def cmd_set_mode(args):
    cfg = load_config()
    mode = (args.mode or "").lower().strip()
    if mode not in MODES:
        out("mode must be 'block' (屏蔽) or 'mute' (hide/mute)")
        return 1
    cfg["mode"] = mode
    save_config(cfg)
    out(f"mode set to {mode} ({'hide/mute' if mode == 'mute' else 'block'})")
    return 0


def cmd_set_cookie(args):
    cookie = (args.cookie or "").strip().strip('"').strip("'")
    if cookie.lower().startswith("cookie:"):
        cookie = cookie.split(":", 1)[1].strip()
    if "auth_token=" not in cookie or "ct0=" not in cookie:
        out("!! that string does not contain both auth_token= and ct0= — copy the full `cookie` request header from x.com")
        return 1
    cfg = load_config()
    cfg["cookie"] = cookie
    save_config(cfg)
    out(f"cookie saved (auth_token ...{cookie.split('auth_token=')[1].split(';')[0][-4:]})")
    return 0


def cmd_login(_args):
    try:
        from playwright.sync_api import sync_playwright
    except Exception:
        out("playwright is not installed. Either:")
        out("  1) pip install playwright && playwright install chromium   then run `python vayne.py login` again, or")
        out("  2) copy your x.com cookie header (DevTools -> Network -> any x.com request -> Request Headers -> cookie)")
        out("     and run: python vayne.py set-cookie \"<paste>\"")
        return 1
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        ctx = browser.new_context()
        page = ctx.new_page()
        page.goto("https://x.com/home")
        out("Log in to X in the opened browser window, then come back and press Enter.")
        try:
            input()
        except EOFError:
            pass
        cookies = ctx.cookies("https://x.com")
        d = {c["name"]: c["value"] for c in cookies}
        auth, ct0 = d.get("auth_token"), d.get("ct0")
        browser.close()
    if not auth or not ct0:
        out("!! login not completed (auth_token / ct0 missing)")
        return 1
    cfg = load_config()
    cfg["cookie"] = f"auth_token={auth}; ct0={ct0}"
    save_config(cfg)
    out("cookie saved to vayne.config.json")
    return 0


def main():
    ap = argparse.ArgumentParser(prog="vayne", description="Vayne - block the hardlabor list on X")
    sub = ap.add_subparsers(dest="cmd")

    sub.add_parser("status")
    sub.add_parser("init")
    sub.add_parser("fetch-list")
    p_block = sub.add_parser("block")
    p_block.add_argument("--limit", type=int, default=None)
    p_block.add_argument("--dry-run", action="store_true")
    p_block.add_argument("--mode", choices=list(MODES), default=None, help="block (屏蔽) or mute (隐藏); defaults to config.mode")
    sub.add_parser("run")
    sub.add_parser("login")
    p_as = sub.add_parser("autostart")
    p_as.add_argument("action", choices=["on", "off"])
    p_sm = sub.add_parser("set-mode")
    p_sm.add_argument("mode", help="block or mute")
    p_sc = sub.add_parser("set-cookie")
    p_sc.add_argument("cookie")

    args = ap.parse_args()
    fn = {"status": cmd_status, "init": cmd_init, "fetch-list": cmd_fetch_list,
          "block": cmd_block, "run": cmd_run, "login": cmd_login,
          "set-cookie": cmd_set_cookie, "set-mode": cmd_set_mode, "autostart": cmd_autostart}.get(args.cmd)
    if not fn:
        ap.print_help()
        return 0
    return fn(args) or 0


if __name__ == "__main__":
    sys.exit(main())
