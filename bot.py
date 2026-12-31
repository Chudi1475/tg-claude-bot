#!/usr/bin/env python3
"""
Telegram -> Claude Code bridge.

Text your bot, it runs Claude Code headless on this machine inside a project
folder, keeps conversation context, and replies with the result. Locked to a
whitelist of Telegram user IDs so only you can use it.

Config comes from a .env file in this folder (see .env.example).
"""

import os
import sys
import json
import time
import shlex
import subprocess
from pathlib import Path

import requests


# ---------- config ----------
def load_env():
    env_path = Path(__file__).with_name(".env")
    if env_path.exists():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, val = line.partition("=")
            os.environ.setdefault(key.strip(), val.strip().strip('"').strip("'"))


load_env()

TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
ALLOWED = {
    int(x) for x in os.environ.get("ALLOWED_USER_IDS", "").replace(" ", "").split(",") if x
}
PROJECT_DIR = os.environ.get("PROJECT_DIR", str(Path.home() / "chudifit-site"))
CLAUDE_BIN = os.environ.get("CLAUDE_BIN", "claude")
# Edits + git only by default: auto-accept file edits, allow git, but do NOT
# hand it arbitrary shell. Tunable in .env. Gated by the user whitelist too.
DEFAULT_ARGS = (
    "--permission-mode acceptEdits "
    "--allowedTools Bash(git:*) Edit Write MultiEdit Read Grep Glob"
)
CLAUDE_ARGS = shlex.split(os.environ.get("CLAUDE_EXTRA_ARGS", DEFAULT_ARGS))
TASK_TIMEOUT = int(os.environ.get("TASK_TIMEOUT_SECONDS", "1800"))

API = f"https://api.telegram.org/bot{TOKEN}"

STATE = {"cwd": PROJECT_DIR, "session_id": None}


# ---------- telegram helpers ----------
def tg(method, **params):
    try:
        r = requests.post(f"{API}/{method}", json=params, timeout=70)
        return r.json()
    except Exception as e:
        # requests puts the URL (which contains the bot token) in its error text
        err = str(e).replace(TOKEN, "<token>") if TOKEN else str(e)
        print("telegram error:", err, flush=True)
        return {"ok": False, "error": err}


def send(chat_id, text):
    # Telegram hard-caps messages at 4096 chars; chunk on line boundaries.
    text = text if text.strip() else "(empty response)"
    limit = 3900
    while text:
        chunk = text[:limit]
        if len(text) > limit:
            cut = chunk.rfind("\n")
            if cut > 800:
                chunk = chunk[:cut]
        tg("sendMessage", chat_id=chat_id, text=chunk, disable_web_page_preview=True)
        text = text[len(chunk):].lstrip("\n")


def typing(chat_id):
    tg("sendChatAction", chat_id=chat_id, action="typing")


# ---------- claude ----------
def run_claude(prompt, resume=True):
    cmd = [CLAUDE_BIN, "-p", prompt, "--output-format", "json", *CLAUDE_ARGS]
    if resume and STATE["session_id"]:
        cmd += ["--resume", STATE["session_id"]]
    proc = subprocess.run(
        cmd,
        cwd=STATE["cwd"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=TASK_TIMEOUT,
    )
    out = (proc.stdout or "").strip()
    err = (proc.stderr or "").strip()

    # Try to parse the json result envelope.
    try:
        data = json.loads(out)
        if isinstance(data, dict):
            sid = data.get("session_id")
            if sid:
                STATE["session_id"] = sid
            result = data.get("result") or data.get("error") or out
            return str(result)
    except (json.JSONDecodeError, ValueError):
        pass

    if proc.returncode != 0:
        # Resume can fail if the session is gone — retry once fresh.
        if resume and STATE["session_id"] and ("session" in err.lower() or "resume" in err.lower()):
            STATE["session_id"] = None
            return run_claude(prompt, resume=False)
        return f"⚠️ claude exited {proc.returncode}\n{err or out}"
    return out or err or "(no output)"


# ---------- commands ----------
HELP = (
    "🤖 Claude Code bridge\n\n"
    "Just message me a task and I'll run it with Claude Code in the current "
    "project, then reply.\n\n"
    "Commands:\n"
    "/pwd — show current project folder\n"
    "/cd <path> — switch project folder\n"
    "/new — start a fresh conversation (forget context)\n"
    "/status — show config\n"
    "/help — this message"
)


def handle_command(chat_id, text):
    cmd, _, arg = text.partition(" ")
    cmd = cmd.lower().lstrip("/")
    arg = arg.strip().strip('"')

    if cmd in ("start", "help"):
        send(chat_id, HELP)
    elif cmd == "pwd":
        send(chat_id, f"📁 {STATE['cwd']}")
    elif cmd == "cd":
        p = Path(arg).expanduser()
        if not arg:
            send(chat_id, "usage: /cd <path>")
        elif p.is_dir():
            STATE["cwd"] = str(p)
            STATE["session_id"] = None  # new project => new conversation
            send(chat_id, f"✅ now working in {STATE['cwd']} (fresh conversation)")
        else:
            send(chat_id, f"❌ not a folder: {p}")
    elif cmd == "new":
        STATE["session_id"] = None
        send(chat_id, "🧹 fresh conversation started")
    elif cmd == "status":
        send(
            chat_id,
            "⚙️ status\n"
            f"folder: {STATE['cwd']}\n"
            f"session: {STATE['session_id'] or '(new)'}\n"
            f"claude args: {' '.join(CLAUDE_ARGS)}\n"
            f"timeout: {TASK_TIMEOUT}s",
        )
    else:
        send(chat_id, f"unknown command: /{cmd}\n\n{HELP}")


def handle_message(msg):
    chat_id = msg["chat"]["id"]
    user_id = msg.get("from", {}).get("id")
    text = msg.get("text", "")

    if user_id not in ALLOWED:
        # Silent-ish refusal; log it so you can grab your own id if needed.
        print(f"blocked user_id={user_id} text={text!r}", flush=True)
        send(chat_id, f"⛔ not authorized (your id: {user_id})")
        return

    if not text:
        send(chat_id, "send me text.")
        return

    if text.startswith("/"):
        handle_command(chat_id, text)
        return

    send(chat_id, "🛠️ on it…")
    typing(chat_id)
    try:
        reply = run_claude(text)
    except subprocess.TimeoutExpired:
        reply = f"⏱️ task hit the {TASK_TIMEOUT}s timeout and was stopped."
    except Exception as e:
        reply = f"💥 error: {e}"
    send(chat_id, reply)


# ---------- main loop ----------
def main():
    if not TOKEN:
        sys.exit("Missing TELEGRAM_BOT_TOKEN. Copy .env.example to .env and fill it in.")
    if not ALLOWED:
        sys.exit("Missing ALLOWED_USER_IDS. Refusing to start an open bot. Fill it in .env.")
    if not Path(STATE["cwd"]).is_dir():
        print(f"warning: PROJECT_DIR {STATE['cwd']} does not exist yet", flush=True)

    me = tg("getMe")
    name = me.get("result", {}).get("username", "?") if me.get("ok") else "?"
    print(f"bot @{name} online. project={STATE['cwd']} allowed={sorted(ALLOWED)}", flush=True)

    offset = None
    while True:
        try:
            resp = tg("getUpdates", offset=offset, timeout=50)
            if not resp.get("ok"):
                time.sleep(3)
                continue
            for upd in resp.get("result", []):
                offset = upd["update_id"] + 1
                msg = upd.get("message") or upd.get("edited_message")
                if msg:
                    handle_message(msg)
        except KeyboardInterrupt:
            print("bye", flush=True)
            break
        except Exception as e:
            print("loop error:", e, flush=True)
            time.sleep(3)


if __name__ == "__main__":
    main()
