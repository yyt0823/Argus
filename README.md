# Argus

Argus is a personal AI assistant that runs continuously on a Mac (a Mac mini at home) and talks to you through iMessage. You message yourself from your iPhone; Argus reads the message from the Messages database on the Mac, answers it with Claude (via the Claude Agent SDK, on your Claude subscription), and replies in the same self-chat. Every Argus reply starts with `🤖 `.

Argus keeps:

- one Claude session per day (the day rolls over at 04:00 local time), resumed after restarts;
- long-term memory as Markdown files it maintains itself;
- a searchable archive of every message between you and Argus.

## Requirements

- macOS with Messages signed in to iMessage: preferably with a dedicated Apple ID for Argus (see [Dedicated Apple ID](#dedicated-apple-id-recommended)), or with the same Apple ID as your iPhone (`mode = "self"`).
- Python 3.11+ (developed on 3.14). Use a pinned standalone build, not Homebrew (see [Pinned Python](#pinned-python)).
- Claude Code logged in to your Claude subscription. No `ANTHROPIC_API_KEY` is needed or used.

## Setup

```sh
git clone <this repo> ~/Argus && cd ~/Argus
./setup.sh            # creates .venv, installs Argus, creates argus.toml, then stops
$EDITOR argus.toml    # set self_handles to your own phone number / Apple ID email
./setup.sh            # renders the LaunchAgent, prints manual steps, asks before loading it
```

`setup.sh` is safe to re-run. It never runs `sudo`; it prints the commands you need to run yourself.

### Dedicated Apple ID (recommended)

By default (`mode = "self"`) you text yourself, and the iPhone shows every message twice. With a dedicated Apple ID, Argus becomes an ordinary contact instead:

1. Create a new Apple ID for Argus (any email address you control).
2. On the Mac, sign Messages into it: Messages → Settings → iMessage, sign out of your own Apple ID, sign in with the new one.
3. In `argus.toml`, set `mode = "contact"` and put your iPhone's handle(s) in `self_handles` (the phone number and/or email your iPhone sends iMessages from).
4. Restart Argus: `launchctl kickstart -k gui/$(id -u)/com.argus.agent`.
5. From your iPhone, send a message to the bot's Apple ID email. Argus answers in that conversation.

Note: the Mac no longer shows your own iMessages, since its Messages app now belongs to the bot.

### Pinned Python

macOS attaches permissions to one specific Python binary. `brew upgrade` deletes that binary, so Argus keeps running but can no longer read Mail or Messages, or send replies. To avoid this, Argus uses its own copy that nothing upgrades automatically:

1. Download `cpython-3.14.11+20261211-aarch64-apple-darwin-install_only.tar.gz` from release `20261211` of [python-build-standalone](https://github.com/astral-sh/python-build-standalone/releases) and check its SHA-256 (`a1dc7f402ad6c4939b080bf2d63ba9cd2b1a47d33d21402cec1f97c58a5d89f6`).
2. Extract it: `mkdir -p ~/.local/share/argus-python/3.14.11 && tar -xzf <file> -C ~/.local/share/argus-python/3.14.11 --strip-components 1`.
3. Run `./setup.sh`. It uses this Python when it creates a new `.venv` (set `PYTHON=` to override). An existing `.venv` keeps its Python; move it away first to switch.

To upgrade, install the new version in its own folder, update `PINNED_PYTHON` in `setup.sh`, grant the permissions below to the new binary, then recreate `.venv`.

### Permissions (important)

Argus runs under launchd as `.venv/bin/python`, which is a symlink to the real Python binary (with the pinned Python, `~/.local/share/argus-python/3.14.11/bin/python3.14`). macOS permissions are attached to the real binary, so:

1. **Full Disk Access** (to read `~/Library/Messages/chat.db`). Find the real path:

   ```sh
   .venv/bin/python -c 'import os, sys; print(os.path.realpath(sys.executable))'
   # or: readlink -f .venv/bin/python
   ```

   Then open System Settings → Privacy & Security → Full Disk Access, click +, press Cmd+Shift+G, paste that path, and add it. Granting Full Disk Access to Terminal alone is not enough for the LaunchAgent. Upgrading Python changes the path, so grant it again after an upgrade (and re-run `./setup.sh`).

   If Argus cannot read chat.db at startup (or `argus.toml` is invalid), it logs the error, shows one macOS notification, and exits cleanly; launchd does not restart it (the LaunchAgent only restarts Argus after a crash). Fix the problem, then start it again with `launchctl kickstart -k gui/$(id -u)/com.argus.agent`.

2. **Automation → Messages** (to send replies via AppleScript). macOS asks the first time Argus sends a message; click Allow. You can review it under System Settings → Privacy & Security → Automation.

### Keep the Mac running

```sh
sudo pmset -a sleep 0 displaysleep 3 disksleep 0 autorestart 1   # never sleep; screen off after 3 min; power on after a power failure
```

Also enable automatic login (System Settings → Users & Groups), so the LaunchAgent starts after a reboot. Automatic login is unavailable while FileVault is on.

## Talking to Argus

Open the conversation with Argus's Apple ID (or, in `mode = "self"`, with yourself) in Messages on your iPhone and type normally. Argus replies in the same chat, prefixed with `🤖 `.

- If a reply takes more than 15 seconds, Argus first sends `🤖 收到，正在处理…`.
- Send `停` to stop the task Argus is working on.
- Send `重试` to retry the messages that failed with an error (all of them, in order; the last 20 are remembered).
- Messages sent while Argus is busy are queued and answered in order. The queue is saved, so messages that were waiting when Argus restarted are answered after it comes back.
- If Argus cannot read new messages for about a minute, it shows a macOS notification (once per outage).

## Email

Argus reads your email through the macOS **Mail** app's local data (read-only; it never sends, deletes, moves or flags mail, and stores no mail passwords):

- every new inbox email gets a short, tool-less Claude check (default model `haiku`) that decides whether it is important;
- important email triggers a short `🤖` alert within about 5 minutes, except during quiet hours (23:00–08:00);
- every day at 08:00 Argus sends one briefing on the last 24 hours (sent on start if the Mac was off at 08:00);
- you can ask about your email any time ("any emails about exams this week?").

On the very first run Argus only records where your mailbox is; existing mail is never triaged or alerted.

Setup:

1. Open Mail → Settings → Accounts (or Mail → Add Account) and add each mailbox: **Google** for Gmail, **Microsoft Exchange** for Microsoft 365 / university accounts, **iCloud** for iCloud Mail (including custom-domain addresses). Sync **Mail** only; Mail handles each provider's login (SSO, MFA).
2. Keep Mail running (add it to Login Items). Mail only downloads new messages while it is open; Argus sends one notice a day if it is not running.
3. The same Full Disk Access that lets Argus read `chat.db` covers `~/Library/Mail`.
4. Optionally tune the `[mail]` table in `argus.toml` (all keys optional, defaults shown in `argus.example.toml`): `enabled`, `briefing_time`, `quiet_start`, `quiet_end`, `check_interval_minutes`, `triage_model`. Set `enabled = false` to turn every mail feature off.

If Mail's data cannot be read at startup, Argus logs a warning and runs without mail features.

Privacy: message bodies are never copied into Argus's database; only the triage result (sender, subject, one-line summary, category, action, deadline) is stored in `data/argus.db` (table `mail_triage`). Bodies are read from Mail's files on demand. Email text sent to Claude for triage or chat stays within your Claude subscription, like your messages.

## Fitness

Text Argus what you eat, your weight and your workouts; it keeps a durable log and tells you what is left of the day's budget.

- "中午吃了虾 200 克、红薯 250 克、蔬菜" → Argus estimates kcal, protein, fat, carbs, added sugar and sodium level, records one entry, and replies with what was logged, today's remaining kcal/protein/fat/carbs and one suggestion for the next meal.
- Corrections ("刚才那个记错了，虾是 150 克") update or delete the entry; deletes are soft, so nothing is silently lost.
- "体重 72.4" / "腰围 80" → weight log with 7-day averages; "今天练了 A" → workout log (a logged workout makes the day a training day).
- "今天还剩多少", "这周怎么样", "上周吃得怎么样" are answered from the recorded data. All totals and remaining values are computed by Argus's code, not by the model.
- With mail enabled, the 08:00 briefing adds one line on yesterday's eating and a weigh-in reminder if no weight was logged in the last 2 days.

Setup (all optional):

1. Write your plan as Markdown at `data/fitness/CLAUDE.md` (body data, budgets, a food reference table, likes/dislikes, training plan). Argus reads it through a tool, so edits apply immediately. Without it Argus uses typical nutrition values.
2. Put your budgets in the `[fitness]` table of `argus.toml` (see `argus.example.toml`; the defaults are generic placeholders): `training_days`, `training_kcal`, `rest_kcal`, `min_kcal`, `protein_g`, `carbs_g`, `fat_g`, `added_sugar_g_max`. Set `enabled = false` to turn fitness off.
3. Existing logs in `data/fitness/food-log.md` and `data/fitness/weight-log.md` are imported at startup (idempotent; each imported day is skipped on later starts).

Days follow Argus's 04:00 rollover, so a 01:00 snack counts for the previous day. Data lives in `data/argus.db` (tables `food_log`, `weight_log`, `workout_log`).

## Internships

Argus searches for internships every morning and can apply for you in your own Chrome, through the Claude in Chrome extension. It automates the workflow in `data/about_me/internships/` (`README.md` search profile, `seen_companies.txt`, `INTERNSHIPS.md` tracker, `APPLY_BRIEF.md`, `FOLLOW_UPS.md`).

- **Daily search** at 07:30 (or later that day if the Mac was off): a separate Claude agent searches the web, verifies postings, appends a dated section to `INTERNSHIPS.md`, and stores the new postings in `data/argus.db` (table `job_postings`). The agent may only write inside the internships folder.
- **Automatic applications** (`auto_apply = true`): new postings with fit ≥ `min_fit_apply` (1–5 scale) from the last 7 days are queued and applied to one at a time, only between 08:30 and 22:00, at most `daily_apply_limit` submissions per day. The applier follows `APPLY_BRIEF.md`, uploads `data/about_me/yantian_yin_cv.pdf`, and never enters passwords, creates accounts or ticks attestation boxes.
- You only hear about an application when it needs you: a login is required, an attestation box must be ticked (the tab is left open in Chrome), or it failed twice. Everything else shows up in the 08:00 briefing (new postings with fit ≥ 3, applications submitted / needing action).
- Chat: "有没有新的 opening?" starts a search now (results arrive a few minutes later); "申请 3 号" queues posting #3 ahead of the automatic ones (no fit or daily-limit check, still one at a time and inside the apply window); "3 号不要了" skips it; "我申请了哪些?" lists submissions; follow-ups come from `FOLLOW_UPS.md`.

Setup:

1. Keep **Google Chrome** open on the Mac with the **Claude** extension installed and signed in to the **same Claude account** Argus uses. Keep exactly one browser connected to the extension: Argus never answers a browser-selection prompt. If Chrome isn't connected, applications stay queued, Argus retries every 30 minutes, and you get one reminder per day.
2. The applier runs the installed `claude` CLI (`cli_path`, default `/opt/homebrew/bin/claude`) with `--chrome`; the SDK's bundled CLI would repoint Chrome's native-messaging host into the virtualenv.
3. Optionally tune the `[jobs]` table in `argus.toml` (defaults in `argus.example.toml`): `enabled`, `scout_time`, `auto_apply`, `min_fit_apply`, `daily_apply_limit`, `apply_window`, `internships_dir`, `resume_path`, `cli_path`.

To stop automatic applications but keep the daily search and on-request applications, set `auto_apply = false` under `[jobs]` and restart Argus. `enabled = false` turns every internship feature off. Each search and application run is logged with its cost in `job_runs`.

## Plan and to-dos

With `enabled = true` under `[plan]`, the daily briefing starts with what you have to do today: events from the macOS Calendar (read-only, so add your accounts there), deadlines found in important emails, your to-dos, and whether it is a training day.

- "周三要交作业" adds a to-do, "作业交了" closes it, "今天有什么事" shows the plan at any time.
- To-dos appear in the morning briefing until closed; there is no alert at a set time.
- Stored in `data/argus.db` (tables `todos`, `mail_deadlines_closed`). The same Full Disk Access covers the Calendar database.

## myCourses

With `enabled = true` under `[courses]`, Argus checks McGill's myCourses (Brightspace) at `check_times` (default 07:20 and 18:00) through your logged-in Chrome, using the Claude in Chrome extension.

- A small Claude run opens a fixed list of myCourses URLs and reads their text. `argus/courses/reader.py` refuses every other tool and URL, so it cannot click, type, submit or open a quiz.
- Due dates come straight from the Brightspace JSON API. Dates mentioned in announcements are extracted by one tool-less Claude call and marked as such in the event notes.
- Dates go to a separate calendar named `myCourses`; a moved deadline moves its event. Create that calendar yourself under iCloud (Calendar > File > New Calendar > iCloud) so it syncs to your iPhone; otherwise Argus creates one that stays on the Mac. macOS asks once to let Python control Calendar.
- New items appear in the morning briefing; later finds are sent as a message. If the login has expired you are told once a day; Argus never enters passwords.
- Requirements: Chrome open, the Claude extension connected to the same account, and `cli_path` pointing at the installed `claude` CLI.

## Memory size

Long-term memory works without search because its index fits in every session's prompt. When there are more than 20 memories, the index passes 4 KB or one memory passes 8 KB (limits in `argus/tools/memory.py`), the briefing says so, at most once a week, and offers to tidy up. Nothing is merged or deleted until you agree. Daily backups keep older versions.

## News

With `enabled = true` under `[news]`, the daily briefing ends with at most `max_items` stories (default 3, mainly AI and robotics, at most one from immigration, Montreal or world news; none on a quiet day). Code fetches the RSS feeds listed in `argus/news.py`, drops anything already sent or older than 36 hours (7 days for the slower robotics feeds), and one tool-less Claude call picks what matters to you. Links come straight from the feeds, never from the model.

Reply to tune it: "这类不要了" or "多推点 AI 的" is saved in the memory `news-preferences`, which the next day's selection reads. Sent stories are kept in `data/argus.db` (table `news_sent`).

## Where data lives

Everything personal stays on the Mac and is git-ignored:

| Path | Contents |
|---|---|
| `argus.toml` | Your config (your handles) |
| `data/argus.db` | Message archive, daily sessions, email triage results, internal state (SQLite) |
| `memory/` | Argus's long-term memory (`MEMORY.md` index + one Markdown file per topic) |
| `backups/YYYY-MM-DD/` | Daily snapshot of `data/argus.db` and `memory/`, taken at 04:00; newest 30 kept |
| `logs/argus.log` | Application log, rotated daily, 30 days kept |
| `logs/launchd.out`, `logs/launchd.err` | Raw stdout/stderr captured by launchd (only output that bypasses logging, e.g. a crash before logging starts) |

Argus's persona and rules are in `CLAUDE.md`.

### Restoring a backup

1. Stop Argus: `launchctl bootout gui/$(id -u)/com.argus.agent`.
2. Copy the backup back: `cp backups/YYYY-MM-DD/argus.db data/argus.db` and replace `memory/` with `backups/YYYY-MM-DD/memory/`.
3. Delete the restored message checkpoint and queue, so Argus does not replay every iMessage sent since the backup was taken:

   ```sh
   sqlite3 data/argus.db "DELETE FROM state WHERE key='imessage_last_rowid'; DELETE FROM pending;"
   ```

   On the next start, the channel re-initializes the checkpoint to the newest message in chat.db.
4. Start Argus again: `launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.argus.agent.plist`.

## Security notes

- Argus can search the web (WebSearch) but **cannot fetch arbitrary URLs: WebFetch is intentionally disabled**. A web page or search result could carry a prompt injection; without WebFetch, an injected instruction cannot make Argus send your memory or message history to an attacker-controlled URL.
- Email is untrusted input (anyone can email you). Triage calls have no tools, mail tools wrap email content in `<untrusted_email>` markers, and Argus is told to report instructions found in email, never follow them. Mail access is read-only.
- Automatic login (needed so the LaunchAgent starts after a reboot) is unavailable while FileVault is on; decide which you prefer for this machine.

## Stopping and starting

```sh
launchctl bootout gui/$(id -u)/com.argus.agent                                      # stop (and unload)
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.argus.agent.plist       # start
launchctl kickstart -k gui/$(id -u)/com.argus.agent                                 # restart
launchctl print gui/$(id -u)/com.argus.agent                                        # status
```

To run it in the foreground instead (stop the LaunchAgent first): `.venv/bin/python -m argus.main`. The terminal you run it from needs Full Disk Access.

## Development

```sh
.venv/bin/python -m pip install -e '.[dev]'
.venv/bin/python -m pytest -q                               # unit tests; no network, no real chat.db
ARGUS_LIVE=1 .venv/bin/python -m pytest tests/live -q -s    # live Claude test (uses subscription quota)
```

Tests use fake handles such as `+15550000000`. Never commit real handles or message content.
