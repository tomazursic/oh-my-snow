# Alpine snow check

Snow forecasts for about 52 ski resorts in the Dolomites, Trentino, Aosta Valley, Via Lattea, Carinthia, Slovenia and the French Alps.
Data is modelled at each resort's summit by [Open-Meteo](https://open-meteo.com).

One resort list (`resorts.json`) feeds two outputs:

- `index.html` – phone web page. Fetches forecasts live in the browser. Has region filters.
- `snowbot.py` – morning digest sent to Telegram by GitHub Actions.

## What it shows

Per resort, at summit height:

- Snow: last 48 h, next 48 h, next 7 days (page also shows a 9-day bar chart)
- Max wind gust, min/max temperature, freezing level (08:00–16:00) for today
- Snow depth now at base and top. Model estimate of natural snow only: no snowmaking or grooming,
  so it can differ a lot from the resort's official piste report
- Links to lift status and the regional avalanche bulletin

Flags (thresholds in `resorts.json`):

| Flag | Rule |
|------|------|
| Powder coming | next 48 h snow >= `powder_cm_48h` (15 cm) |
| Fresh snow | last 48 h snow >= `powder_cm_48h` |
| Wind hold risk | today's max gust >= `gust_kmh` (80 km/h) |
| Freezing level above summit | daytime freezing level > summit height |

Resorts are sorted by snow in the next 48 h.

Each country and region can show **★ Top 5 today** (default) or **All · by snow**. Top 5 ranks
resorts for today by a simple score
(`scoreRow()` in `index.html`):
fresh snow (last 48 h) + half of coming snow + 0.1 × snow depth (max 150 cm) + sky (sun +10, fog −5,
rain/storm −15) − 0.3 per km/h of gust above 50 − 15 if the freezing level is above the summit.

## Files

```
resorts.json                     resorts, thresholds, avalanche services
index.html                       phone page (no build, no dependencies)
snowbot.py                       Telegram digest
.github/workflows/snowbot.yml    daily cron at 05:30 UTC (06:30 CET)
alpine-snow-check.zip            original bundle (same files + workflow)
```

## Run locally

```bash
python -m http.server            # open http://localhost:8000
pip install requests
DRY_RUN=1 python snowbot.py      # prints the digest, sends nothing
```

The page must be served over HTTP; opening `index.html` as a file will not load `resorts.json`.

## Deploy

1. Push to a GitHub repo, including `.github/workflows/snowbot.yml`.
2. Settings > Pages > deploy from branch `main` / root. Open the Pages URL on your phone and "Add to Home Screen".
3. Create a Telegram bot with @BotFather, message it once, read your chat id from
   `https://api.telegram.org/bot<TOKEN>/getUpdates`.
4. Settings > Secrets and variables > Actions:
   - secrets `TELEGRAM_TOKEN`, `TELEGRAM_CHAT_ID`
   - variable `DASHBOARD_URL` = your Pages URL
5. Actions > snowbot > Run workflow to test.

## snowbot.py environment

| Variable | Required | Effect |
|----------|----------|--------|
| `TELEGRAM_TOKEN` | yes (unless dry run) | bot token |
| `TELEGRAM_CHAT_ID` | yes (unless dry run) | target chat |
| `DASHBOARD_URL` | no | adds "All N resorts" link |
| `ONLY_ALERTS=1` | no | send only if at least one resort is flagged |
| `DRY_RUN=1` | no | print instead of send |

## Add a resort

Add one object to `resorts.json`:
`id, name, region, country, lat, lon, base, summit, avalanche, lifts`.
`base` (lowest skiable point) is shown only; forecasts use `summit`.
Optional `aka`: extra search words, e.g. village names (`"aka": "Canazei Campitello"`).
`avalanche` must be a key in `avalanche_services`. The page and the bot pick it up automatically.

Weather data: Open-Meteo.com, CC BY 4.0, free for non-commercial use.

---

## Review

Reviewed 2026-11-22. Small, clean, works: `DRY_RUN=1 python snowbot.py` returned a valid digest (3.8 kB, 15 resorts flagged).

### Good

- One data file drives both outputs. Adding a resort is one line.
- One Open-Meteo request for all resorts; summit `elevation` gives sensible mountain values.
- Page: no build, no framework, dark mode, escapes data, handles fetch errors with a clear message.
- Bot: HTML-escapes names, trims whole blocks to stay under Telegram's 4096 limit.

### Issues (most important first)

1. ~~**Workflow file missing from the repo.**~~ Fixed: extracted from the zip. The zip is now
   a redundant copy and can be deleted.
2. **Not a git repo yet.** Deploy step 1 needs `git init` and a remote.
3. ~~**Wind flag is too noisy.**~~ Fixed: `gust_kmh` raised from 60 to 80, and the digest is
   capped at `TOP_N = 8` resorts (flagged first). Was 15 flagged / 18 listed; now 7 flagged / 8 listed.
4. **No API error check in the bot.** `requests.get(...).json()` has no `raise_for_status()`.
   On an Open-Meteo error the script fails with a confusing `KeyError: 'daily'`.
5. **Scheduled workflows stop after 60 days without commits** (GitHub rule). Over a summer
   the cron will be disabled; re-enable it each season or add a keep-alive.
6. **Logic duplicated in Python and JS.** Flag rules and sums exist in both `snowbot.py` and
   `index.html`. Already slightly different: Python treats a missing gust as 0, JS as null.
   Keep them in sync when changing rules, or note it in both files.
7. **"Last 48 h" / "next 48 h" are calendar days**, not rolling hours: past = the two previous
   full days, next = today + tomorrow (including hours already gone). Fine, but the label oversells it.
8. **Minor**
   - Temperature can print as `-0` (rounding of -0.4). Use `round(v) + 0` or `abs` for zero.
   - Bot does not escape `lifts` / avalanche URLs in `href`. Safe while you own `resorts.json`.
   - Timezone fixed to `Europe/Rome`; cron is UTC, so the digest arrives at 07:30 in summer time.
   - Avalanche mapping: Carinthian resorts point to Euregio (avalanche.report). Check that it
     covers Carinthia; the official source is the Carinthian avalanche service.
   - Coordinates and summit heights are approximate (noted in `resorts.json`).
   - No `requirements.txt`, no tests. The bot runs all logic at import time, so it is hard to test.

### Suggested next steps

1. `git init`, push, enable Pages, add the two secrets.
2. Add `raise_for_status()` to the Open-Meteo call.
3. Move bot logic into functions and add one test with a saved Open-Meteo response.
