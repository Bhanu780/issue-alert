"""
GSoC issue alert bot.

Checks the repos/orgs in config.json for new issues and sends them to
Telegram and/or Discord. Uses only the Python standard library.

Environment variables:
  GITHUB_TOKEN         - GitHub token (GitHub Actions provides one automatically)
  TELEGRAM_BOT_TOKEN   - from @BotFather          (optional)
  TELEGRAM_CHAT_ID     - your chat id             (optional)
  DISCORD_WEBHOOK_URL  - Discord channel webhook  (optional)
  DRY_RUN=1            - print alerts instead of sending, and don't save state
"""

import html
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG_FILE = os.path.join(HERE, "config.json")
STATE_FILE = os.path.join(HERE, "seen.json")

FIRST_RUN_LOOKBACK = timedelta(hours=1)   # don't flood you on the very first run
OVERLAP = timedelta(minutes=10)           # re-check a bit of the previous window
FORGET_AFTER = timedelta(days=14)         # prune old ids from seen.json

DRY_RUN = os.environ.get("DRY_RUN") == "1"


def now_utc():
    return datetime.now(timezone.utc).replace(microsecond=0)


def iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(s):
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def http(url, data=None, headers=None, method=None):
    body = json.dumps(data).encode() if data is not None else None
    req = urllib.request.Request(url, data=body, method=method)
    req.add_header("User-Agent", "gsoc-issue-alert")
    if body is not None:
        req.add_header("Content-Type", "application/json")
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    with urllib.request.urlopen(req, timeout=30) as r:
        raw = r.read()
        return json.loads(raw) if raw else None


def load_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def search_issues(target, since, created_after):
    """Issues in `target` updated since `since` and created after `created_after`."""
    q = f"{target} is:issue is:open updated:>={iso(since)} created:>={iso(created_after)}"
    url = "https://api.github.com/search/issues?" + urllib.parse.urlencode(
        {"q": q, "sort": "created", "order": "desc", "per_page": 100}
    )
    headers = {"Accept": "application/vnd.github+json"}
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return http(url, headers=headers).get("items", [])


def matches_labels(issue, keywords):
    names = [l["name"].lower() for l in issue.get("labels", [])]
    return any(k in n for n in names for k in keywords)


def repo_name(issue):
    # repository_url = https://api.github.com/repos/OWNER/NAME
    return "/".join(issue["repository_url"].split("/")[-2:])


def send_telegram(issue, reason):
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    chat = os.environ.get("TELEGRAM_CHAT_ID")
    if not (token and chat):
        return False
    labels = ", ".join(l["name"] for l in issue.get("labels", [])) or "none"
    assigned = " ⚠️ already assigned" if issue.get("assignees") else ""
    text = (
        f"🆕 <b>{html.escape(repo_name(issue))}</b> #{issue['number']}{assigned}\n"
        f"{html.escape(issue['title'])}\n\n"
        f"🏷 {html.escape(labels)}\n"
        f"📌 {html.escape(reason)}\n"
        f"🔗 {issue['html_url']}"
    )
    http(
        f"https://api.telegram.org/bot{token}/sendMessage",
        data={"chat_id": chat, "text": text, "parse_mode": "HTML",
              "disable_web_page_preview": True},
    )
    return True


def send_discord(issue, reason):
    hook = os.environ.get("DISCORD_WEBHOOK_URL")
    if not hook:
        return False
    labels = ", ".join(l["name"] for l in issue.get("labels", [])) or "none"
    assigned = " ⚠️ already assigned" if issue.get("assignees") else ""
    http(hook, data={
        "username": "GSoC Issue Alert",
        "embeds": [{
            "title": f"{repo_name(issue)} #{issue['number']}{assigned}"[:256],
            "description": issue["title"][:2000],
            "url": issue["html_url"],
            "color": 0x2ECC71,
            "fields": [
                {"name": "Labels", "value": labels[:1000], "inline": True},
                {"name": "Why", "value": reason, "inline": True},
            ],
        }],
    })
    return True


def notify(issue, reason):
    if DRY_RUN:
        print(f"  [DRY RUN] {repo_name(issue)} #{issue['number']}: {issue['title']}  ({reason})")
        return True
    sent = False
    for fn in (send_telegram, send_discord):
        try:
            sent = fn(issue, reason) or sent
        except urllib.error.HTTPError as e:
            print(f"  ! {fn.__name__} failed: {e.code} {e.read()[:200]!r}", file=sys.stderr)
    if not sent:
        print("  ! Nothing was sent (check your Telegram/Discord secrets). Will retry next run.",
              file=sys.stderr)
    time.sleep(1)  # stay under Telegram/Discord rate limits
    return sent


def main():
    config = load_json(CONFIG_FILE, None)
    if not config:
        sys.exit("config.json is missing or invalid")
    keywords = [k.lower() for k in config.get("label_keywords", [])]
    max_age = timedelta(days=config.get("max_issue_age_days", 3))

    state = load_json(STATE_FILE, {"last_run": None, "seen": {}})
    now = now_utc()
    last_run = parse_iso(state["last_run"]) if state.get("last_run") else now - FIRST_RUN_LOOKBACK
    since = last_run - OVERLAP
    created_after = now - max_age
    seen = state.get("seen", {})

    print(f"Checking issues updated since {iso(since)}")
    total = 0
    failed = False
    for w in config["watch"]:
        target, all_issues = w["target"], w.get("all_issues", False)
        try:
            issues = search_issues(target, since, created_after)
        except urllib.error.HTTPError as e:
            print(f"- {target}: GitHub error {e.code}, will retry next run", file=sys.stderr)
            failed = True
            continue
        print(f"- {target}: {len(issues)} recently updated")
        for issue in sorted(issues, key=lambda i: i["created_at"]):
            key = str(issue["id"])
            if key in seen:
                continue
            if all_issues:
                # only brand-new issues, not old ones that got a comment
                if parse_iso(issue["created_at"]) < since:
                    continue
                reason = "new issue"
            elif matches_labels(issue, keywords):
                reason = "beginner-friendly label"
            else:
                continue  # not labeled yet; we'll catch it if it gets labeled later
            if notify(issue, reason):
                seen[key] = iso(now)
                total += 1
            else:
                failed = True
        time.sleep(2)  # GitHub search API rate limit

    cutoff = now - FORGET_AFTER
    seen = {k: v for k, v in seen.items() if parse_iso(v) >= cutoff}
    print(f"Sent {total} alert(s).")

    if not DRY_RUN:
        # if a send failed, keep the old time window so the issue is retried next run
        new_last_run = iso(last_run) if failed else iso(now)
        with open(STATE_FILE, "w", encoding="utf-8") as f:
            json.dump({"last_run": new_last_run, "seen": seen}, f, indent=1, sort_keys=True)
            f.write("\n")


if __name__ == "__main__":
    main()
