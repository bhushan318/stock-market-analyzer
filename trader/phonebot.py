"""Telegram phone bot for the stock project (runs on the Pi as trader-bot.service).

    python -m trader.phonebot          long-poll loop; only TELEGRAM_CHAT_ID is obeyed

Commands (owner's chat only):
  /ask <question>   one-off Claude Code run in the repo (claude -p), answer sent back. Follow-up /ask
                    messages continue the same conversation; /new starts a fresh one. Read-mostly tools only.
  /new              forget the /ask conversation
  /claude           link of the always-on Remote Control session "stocks" (starts it if it is down)
  /restart          restart that session and send the new link
  /status           mounts, timers, last job results (no Claude)
  /brief            the morning brief now (trader/brief.py; sent by itself at 08:00 on trading days)
  /help

Uses the project's own bot token from .env (not medicalopinion's). Only one process may poll a bot token:
trader-exec-listen.service uses the same token, so the two must never run together (exec is off since
trading.enabled = false). The token is never logged; nothing about the owner's accounts is sent anywhere.
"""

import json
import re
import subprocess
import threading
import time
from pathlib import Path

import requests

from .paper import load_env, telegram

ROOT = Path(__file__).resolve().parent.parent
CLAUDE = str(Path.home() / ".local/bin/claude")
SESSION_UNIT = "trader-claude.service"
TMUX = ["tmux", "-L", "claude-sma"]
STATE = Path.home() / ".cache/trader-phonebot.json"     # /ask session id (local disk, not the NFS share)
ASK_TIMEOUT = 15 * 60
TIMERS = ["trader-collect-daily", "trader-collect-news", "trader-collect-hourly", "trader-collect-extra",
          "trader-paper", "trader-brief", "sipwatch-daily", "sipwatch-weekly", "sipwatch-disk"]

# /ask: reading the repo and running the project's own read/report commands. No edits, no git, no network tools.
ALLOWED = ["Read", "Grep", "Glob",
           "Bash(.venv/bin/python -m trader:*)", "Bash(.venv/bin/python -m sipwatch status)",
           "Bash(.venv/bin/python -m auditor:*)", "Bash(sqlite3 -readonly:*)",
           "Bash(systemctl --user list-timers:*)", "Bash(systemctl --user status:*)", "Bash(journalctl --user:*)",
           "Bash(df:*)", "Bash(ls:*)", "Bash(tail:*)", "Bash(head:*)", "Bash(date)"]
DENIED = ["Read(./.env)", "Read(~/.ssh/**)", "Edit", "Write", "NotebookEdit", "WebFetch", "WebSearch",
          "Bash(git push:*)", "Bash(.venv/bin/python -m trader exec:*)"]
ASK_PROMPT = ("You are answering the owner on Telegram from the Pi. Reply in short plain text (no markdown tables, "
              "under ~300 words), rupee terms, honest caveats. Read-only: do not change files, config or timers. "
              "If the request needs a long study (more than ~10 minutes) say so and suggest the PC or the /claude "
              "session instead. Never place orders or touch the trading/exec settings.")

HELP = ("Stock bot commands:\n/ask <question> - ask Claude about the data, paper bot, SIP, analysis\n"
        "/new - start a fresh /ask conversation\n/claude - link to the always-on Claude session\n"
        "/restart - restart that session, get a fresh link\n/status - mounts, timers, last job results\n"
        "/brief - the morning brief now")

LINK_RE = re.compile(r"https://claude\.ai/code/session_[A-Za-z0-9]+")


def parse(text):
    """'/ask@MyBot what is x' -> ('ask', 'what is x'); plain text counts as /ask; '' -> (None, '')."""
    text = (text or "").strip()
    if not text:
        return None, ""
    if not text.startswith("/"):
        return "ask", text
    head, _, rest = text.partition(" ")
    return head[1:].split("@", 1)[0].lower(), rest.strip()


def find_link(pane_text):
    """Last Remote Control session link shown in the tmux pane (the newest after restarts), or None."""
    links = LINK_RE.findall(pane_text or "")
    return links[-1] if links else None


def claude_cmd(question, session_id=None):
    cmd = [CLAUDE, "-p", question, "--output-format", "json", "--append-system-prompt", ASK_PROMPT,
           "--allowedTools", *ALLOWED, "--disallowedTools", *DENIED]
    if session_id:
        cmd += ["--resume", session_id]
    return cmd


def parse_result(stdout):
    """claude -p --output-format json -> (answer text, session id)."""
    try:
        d = json.loads(stdout)
    except (json.JSONDecodeError, TypeError):
        return (stdout or "").strip()[-3500:] or "(no answer)", None
    return (d.get("result") or "(no answer)").strip(), d.get("session_id")


def _run(cmd, timeout=30):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, cwd=ROOT)
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    except (OSError, subprocess.SubprocessError) as e:
        return 1, f"{type(e).__name__}: {e}"


def _state():
    try:
        return json.loads(STATE.read_text())
    except (OSError, ValueError):
        return {}


def _save_state(d):
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(d))


# ---------------------------------------------------------------------------------------------- commands

def session_link(wait_s=0):
    """Current Remote Control link, waiting up to wait_s seconds for it to appear."""
    end = time.time() + wait_s
    while True:
        _, pane = _run(TMUX + ["capture-pane", "-p", "-S", "-200", "-t", "stocks"])
        link = find_link(pane)
        if link or time.time() >= end:
            return link
        time.sleep(3)


def cmd_claude(restart=False):
    rc, _ = _run(["systemctl", "--user", "is-active", "--quiet", SESSION_UNIT])
    if restart or rc != 0:
        _run(["systemctl", "--user", "restart", SESSION_UNIT], timeout=60)
        time.sleep(5)
        link = session_link(wait_s=60)
        what = "restarted" if restart else "was down, started it"
    else:
        link = session_link(wait_s=5)
        what = "running"
    if link:
        return f"Claude session 'stocks' {what}.\nOpen: {link}\n(or in the Claude app: Code -> session 'stocks')"
    return (f"Claude session 'stocks' {what}, but no Remote Control link showed up. "
            "Try /restart; on the Pi: tmux -L claude-sma attach")


def cmd_status():
    lines = []
    for m in ("/mnt/nani", "/mnt/sma"):
        rc, out = _run(["df", "-h", "--output=used,avail", m], timeout=20)
        lines.append(f"{m}: " + (" / ".join(out.split()[-2:]) + " (used / free)" if rc == 0 else "NOT MOUNTED"))
    for t in TIMERS:
        _, out = _run(["systemctl", "--user", "show", f"{t}.service", "-p", "Result", "-p", "ExecMainExitTimestamp"])
        kv = dict(l.split("=", 1) for l in out.splitlines() if "=" in l)
        _, act = _run(["systemctl", "--user", "is-active", f"{t}.timer"])
        ts = kv.get("ExecMainExitTimestamp", "")
        when = f"last {ts[4:20]}" if ts else "not run since boot"     # 'Wed 2026-12-16 19:34:18 IST'
        ok = "ok" if kv.get("Result") == "success" else kv.get("Result", "?")
        lines.append(f"{t}: {ok}, {when}" + ("" if act.strip() == "active" else " [TIMER OFF]"))
    return "\n".join(lines)


class Asker:
    """Runs /ask in a background thread so the bot keeps answering /status etc.; one question at a time."""

    def __init__(self, send):
        self.send, self.busy = send, False

    def ask(self, question):
        if self.busy:
            return "Still working on the previous question - I'll send that answer first."
        if not question:
            return "Usage: /ask <question>"
        self.busy = True
        threading.Thread(target=self._work, args=(question,), daemon=True).start()
        return "Thinking..."

    def _work(self, question):
        try:
            st = _state()
            rc, out = _run(claude_cmd(question, st.get("session_id")), timeout=ASK_TIMEOUT)
            if rc != 0 and st.get("session_id") and "session" in out.lower():   # stale session id: retry fresh
                rc, out = _run(claude_cmd(question), timeout=ASK_TIMEOUT)
            answer, sid = parse_result(out)
            if sid:
                _save_state({**st, "session_id": sid})
            self.send(answer)
        except Exception as e:  # noqa: BLE001 - the bot must keep running
            self.send(f"/ask failed: {type(e).__name__}: {str(e)[:200]}")
        finally:
            self.busy = False


def handle(text, asker):
    cmd, arg = parse(text)
    if cmd in (None, "start", "help"):
        return HELP
    if cmd == "ask":
        return asker.ask(arg)
    if cmd == "new":
        _save_state({k: v for k, v in _state().items() if k != "session_id"})
        return "OK, the next /ask starts a fresh conversation."
    if cmd == "claude":
        return cmd_claude()
    if cmd == "restart":
        return cmd_claude(restart=True)
    if cmd == "status":
        return cmd_status()
    if cmd == "brief":
        rc, out = _run([str(ROOT / ".venv/bin/python"), "-m", "trader.brief", "--print"], timeout=180)
        return out.strip() or "Brief failed (no output)"
    return "Unknown command.\n" + HELP


def main():
    env = load_env()
    tok, chat = env.get("TELEGRAM_BOT_TOKEN"), str(env.get("TELEGRAM_CHAT_ID", ""))
    if not tok or not chat:
        raise SystemExit(2)     # service: RestartPreventExitStatus=2
    send = lambda t: telegram(t, env)   # noqa: E731
    asker = Asker(send)
    api = f"https://api.telegram.org/bot{tok}/getUpdates"
    off, fails = None, 0
    try:   # skip anything sent while the bot was down
        r = requests.get(api, params={"offset": -1, "timeout": 0}, timeout=20)
        res = r.json().get("result", [])
        off = res[-1]["update_id"] + 1 if res else None
    except (requests.RequestException, ValueError):
        pass
    print("phonebot listening", flush=True)
    while True:
        try:
            r = requests.get(api, params={"timeout": 50, **({"offset": off} if off else {})}, timeout=65)
            r.raise_for_status()
            fails = 0
            for u in r.json().get("result", []):
                off = u["update_id"] + 1
                m = u.get("message") or {}
                if str(m.get("chat", {}).get("id")) != chat:
                    continue
                try:
                    reply = handle(m.get("text", ""), asker)
                except Exception as e:  # noqa: BLE001
                    reply = f"Error: {type(e).__name__}: {str(e)[:200]}"
                send(reply)
        except (requests.RequestException, ValueError) as e:
            fails += 1
            print(f"phonebot network error {type(e).__name__} (#{fails})", flush=True)
            time.sleep(min(300, 5 * 2 ** min(fails, 6)))


if __name__ == "__main__":
    main()
