# 🔔 GSoC Issue Alert

Get a Telegram or Discord message within about 10–15 minutes of a new issue opening in the orgs you're preparing for.

- **QC-Devs (`theochem`):** every new issue
- **Rocket.Chat, Zulip, Wagtail, Kiwix, Jitsi:** only issues with a beginner label (`good first issue`, `help wanted`, `easy`, …). If a maintainer adds the label later, you still get the message.

It runs free on GitHub Actions, so your laptop can be off.

---

## Setup (about 10 minutes)

### 1. Create the repo
1. Go to https://github.com/new and name it `issue-alert`.
2. Make it **Public**. Public repos get unlimited free Actions minutes, and your secrets stay hidden.
3. Upload all the files in this folder, **including the `.github/workflows/issue-alert.yml` file**.
   - The easiest way is `git` from this folder:
     ```
     git init
     git add .
     git commit -m "issue alert bot"
     git branch -M main
     git remote add origin https://github.com/Bhanu780/issue-alert.git
     git push -u origin main
     ```

### 2a. Telegram (recommended: instant phone notifications)
1. In Telegram, open **@BotFather** and send `/newbot`. Pick any name.
2. It gives you a **bot token** like `123456:ABC-xyz...`. Keep it secret.
3. Open your new bot and send it any message (for example "hi").
4. In your browser, open
   `https://api.telegram.org/bot<YOUR_TOKEN>/getUpdates`
   and find `"chat":{"id":123456789`. That number is your **chat ID**.

### 2b. Discord (optional, instead of or alongside Telegram)
1. In your own Discord server, open the channel you want, then **Edit Channel → Integrations → Webhooks → New Webhook**.
2. Click **Copy Webhook URL**.

### 3. Add secrets to the repo
In the repo, open **Settings → Secrets and variables → Actions → New repository secret** and add:

| Name | Value |
|---|---|
| `TELEGRAM_BOT_TOKEN` | the token from BotFather |
| `TELEGRAM_CHAT_ID` | your chat ID |
| `DISCORD_WEBHOOK_URL` | the webhook URL (only if you use Discord) |

### 4. Turn it on
1. Open the **Actions** tab. If GitHub asks, click **"I understand my workflows, go ahead and enable them"**.
2. Click **GSoC issue alert** in the left sidebar, then **Run workflow**, to test it now.
3. After that it runs by itself every 10 minutes.

The first run only looks back 1 hour, so you won't get a flood of old issues.

---

## Changing what it watches

Edit `config.json` (you can do it on GitHub with the ✏️ button):

```json
{ "target": "repo:OWNER/NAME", "all_issues": false }   // one repo, beginner labels only
{ "target": "org:theochem",    "all_issues": true  }   // every repo in an org, every new issue
```

- **Add more repos:** add more lines to `watch`.
- **Change the labels:** edit `label_keywords`. Matching ignores case, and a partial match counts.
- **Assigned issues:** if someone is already assigned, the message says **⚠️ already assigned**.

## Test on your laptop (optional)

```
$env:DRY_RUN = "1"; python issue_alert.py
```
This prints what it would send. It doesn't send anything or save anything.

## Good to know
- **Delays:** GitHub sometimes runs scheduled jobs a few minutes late, especially at busy times.
- **Inactive repos:** GitHub can pause scheduled workflows in a repo with no activity for 60 days. If you see a "disabled" banner in the Actions tab, click **Enable workflow**.
- **The `seen.json` commits:** the bot commits `seen.json` so it never sends you the same issue twice. Those "update seen issues" commits are normal.
