# Claude Code Telegram bridge

Text a Telegram bot from your phone, it runs Claude Code on this PC inside a
project folder, keeps conversation context, and replies. Editing the website is
just one kind of task — you can ask it to do anything Claude Code can do.

## One-time setup

1. **Create the bot**
   - In Telegram, message **@BotFather** → `/newbot` → pick a name + username.
   - Copy the **token** it gives you.

2. **Get your user id**
   - Message **@userinfobot** → it replies with your numeric **Id**.

3. **Configure**
   - Copy `.env.example` to `.env`.
   - Paste your token into `TELEGRAM_BOT_TOKEN`.
   - Put your id into `ALLOWED_USER_IDS`.

4. **Run**
   - Double-click `start.bat` (or `python bot.py`).
   - Message your bot "hi" — it should answer. Then try
     "change the hero headline on the site to X and push it".

## Commands
- `/pwd` — current project folder
- `/cd <path>` — switch folders (starts a fresh conversation)
- `/new` — forget context, start fresh
- `/status` — show config
- `/help` — help

## Notes
- Only the ids in `ALLOWED_USER_IDS` can use it. Everyone else is refused.
- It only runs while `start.bat` is open and this PC is on. Close the window to
  stop it. For 24/7 it would need to run on an always-on machine/server.
- By default the bot runs Claude in "edits + git only" mode: it can change files
  and push to git, but cannot run arbitrary shell commands. Keep your bot token
  private and your whitelist tight regardless. To loosen or tighten this, edit
  `CLAUDE_EXTRA_ARGS` in `.env` (see comments there).
- One task runs at a time; a long task will hold the bot until it finishes.
