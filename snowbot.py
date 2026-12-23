"""Morning snow digest to Telegram. Reads resorts.json, one Open-Meteo call for all resorts.

Env: TELEGRAM_TOKEN, TELEGRAM_CHAT_ID, optional DASHBOARD_URL, ONLY_ALERTS=1, DRY_RUN=1, LANG_DIGEST=sl|en (default sl)
"""
import html
from datetime import date
import json
import os
from pathlib import Path

import requests

PAST_DAYS = 2   # index of "today" in daily arrays
TOP_N = 8       # resorts listed besides flagged ones (Telegram limit is 4096 chars)

TEXT = {
    "sl": {
        "title": "<b>Snežna napoved</b> · {date}\n(napoved na vrhovih, Open-Meteo)\n",
        "days": ["pon", "tor", "sre", "čet", "pet", "sob", "ned"],
        "snow": "Naslednjih 48 h {next} cm · zadnjih 48 h {past} cm · 7 dni (do {end}) {week} cm",
        "weather": "Sunki {gust} km/h · {tmin}/{tmax} °C · zmrzovanje {fl} m",
        "depth": "Snežna odeja (model) spodaj {base} · vrh {top} cm",
        "lifts": "Žičnice", "avalanche": "Plazovi", "all": "Vsa smučišča ({n})",
        "flags": {"powder": "PRIHAJA PRŠIČ", "fresh": "SVEŽ SNEG", "wind": "VETER LAHKO USTAVI ŽIČNICE",
                  "warm": "ZMRZOVANJE NAD VRHOM"},
    },
    "en": {
        "title": "<b>Snow check</b> · {date}\n(summit forecasts, Open-Meteo)\n",
        "days": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
        "snow": "Next 48 h {next} cm · last 48 h {past} cm · 7 d (to {end}) {week} cm",
        "weather": "Gusts {gust} km/h · {tmin}/{tmax} °C · FL {fl} m",
        "depth": "Snow depth (model) base {base} · top {top} cm",
        "lifts": "Lifts", "avalanche": "Avalanche", "all": "All {n} resorts",
        "flags": {"powder": "POWDER COMING", "fresh": "FRESH SNOW", "wind": "WIND HOLD RISK",
                  "warm": "FL ABOVE SUMMIT"},
    },
}
LANG = os.environ.get("LANG_DIGEST", "sl") if os.environ.get("LANG_DIGEST", "sl") in TEXT else "sl"
L = TEXT[LANG]

cfg = json.loads(Path(__file__).with_name("resorts.json").read_text(encoding="utf-8"))
resorts, th = cfg["resorts"], cfg["thresholds"]

params = {
    "latitude": ",".join(str(r["lat"]) for r in resorts),
    "longitude": ",".join(str(r["lon"]) for r in resorts),
    "elevation": ",".join(str(r["summit"]) for r in resorts),
    "daily": "snowfall_sum,wind_gusts_10m_max,temperature_2m_min,temperature_2m_max",
    "hourly": "freezing_level_height", "current": "snow_depth",
    "past_days": PAST_DAYS, "forecast_days": 7, "timezone": "Europe/Rome",
}
# Second call: modelled snow depth at the base (lowest skiable point)
base_params = {k: params[k] for k in ("latitude", "longitude", "timezone")}
base_params.update(elevation=",".join(str(r.get("base", r["summit"])) for r in resorts), current="snow_depth")


def fetch(p):
    resp = requests.get("https://api.open-meteo.com/v1/forecast", params=p, timeout=60)
    resp.raise_for_status()
    d = resp.json()
    return d if isinstance(d, list) else [d]


def depth_cm(w):
    v = w.get("current", {}).get("snow_depth")
    return None if v is None else v * 100


data, base_data = fetch(params), fetch(base_params)

t = PAST_DAYS
rows = []
for r, w, wb in zip(resorts, data, base_data):
    s = [v or 0 for v in w["daily"]["snowfall_sum"]]
    fl_day = [v for v in w["hourly"]["freezing_level_height"][t * 24 + 8:t * 24 + 17] if v is not None]
    row = dict(r,
               past48=s[0] + s[1], next48=s[t] + s[t + 1], week=sum(s[t:t + 7]),
               gust=w["daily"]["wind_gusts_10m_max"][t],
               tmin=w["daily"]["temperature_2m_min"][t], tmax=w["daily"]["temperature_2m_max"][t],
               fl=max(fl_day) if fl_day else None,
               depth_top=depth_cm(w), depth_base=depth_cm(wb) if r.get("base") else None, flags=[])
    if row["next48"] >= th["powder_cm_48h"]: row["flags"].append("powder")
    if row["past48"] >= th["powder_cm_48h"]: row["flags"].append("fresh")
    if (row["gust"] or 0) >= th["gust_kmh"]: row["flags"].append("wind")
    if row["fl"] is not None and row["fl"] > row["summit"]: row["flags"].append("warm")
    rows.append(row)

rows.sort(key=lambda x: (x["next48"], x["past48"]), reverse=True)
flagged = [x for x in rows if x["flags"]]
# Flagged resorts first (rows are already sorted by snow), capped at TOP_N
shown = (flagged + [x for x in rows if not x["flags"]])[:TOP_N]

if os.environ.get("ONLY_ALERTS") == "1" and not flagged:
    print("No thresholds hit; nothing sent.")
    raise SystemExit(0)


def n(v):
    return "–" if v is None else str(round(v))  # round() avoids "-0"


def day_label(iso):
    d = date.fromisoformat(iso)
    return f"{L['days'][d.weekday()]} {d.day}. {d.month}."


dates = data[0]["daily"]["time"]
lines = [L["title"].format(date=day_label(dates[t]))]
for x in shown:
    flags = f"\n⚑ {', '.join(L['flags'][f] for f in x['flags'])}" if x["flags"] else ""
    lines.append(
        f"<b>{html.escape(x['name'])}</b> {str(x['base']) + '–' if x.get('base') else ''}{x['summit']} m\n"
        + L["snow"].format(next=n(x["next48"]), past=n(x["past48"]), week=n(x["week"]), end=day_label(dates[t + 6])) + "\n"
        + L["weather"].format(gust=n(x["gust"]), tmin=n(x["tmin"]), tmax=n(x["tmax"]), fl=n(x["fl"])) + "\n"
        + L["depth"].format(base=n(x["depth_base"]), top=n(x["depth_top"]))
        + f"{flags}\n<a href=\"{x['lifts']}\">{L['lifts']}</a> · "
        f"<a href=\"{cfg['avalanche_services'][x['avalanche']]['url']}\">{L['avalanche']}</a>\n"
    )
dash = os.environ.get("DASHBOARD_URL", "")
footer = (f"<a href=\"{dash}{'#l=en' if LANG == 'en' else ''}\">{L['all'].format(n=len(rows))}</a>"
          if dash else "")
# Telegram allows 4096 chars; drop whole resort blocks rather than cutting HTML mid-tag
while len("\n".join(lines + [footer])) > 3900 and len(lines) > 2:
    lines.pop()
text = "\n".join(lines + [footer])

if os.environ.get("DRY_RUN") == "1":
    print(text)
else:
    resp = requests.post(
        f"https://api.telegram.org/bot{os.environ['TELEGRAM_TOKEN']}/sendMessage",
        data={"chat_id": os.environ["TELEGRAM_CHAT_ID"], "text": text,
              "parse_mode": "HTML", "disable_web_page_preview": "true"},
        timeout=30)
    resp.raise_for_status()
    print(f"Sent digest with {len(shown)} resorts.")
