#!/usr/bin/env python3
"""Fetch today's wholesale fish prices from Souq El Obour (سوق العبور).

Source: http://www.oboormarket.org.eg/Prices_ar.aspx  (official market site)
The page is ASP.NET WebForms; the fish tab is reached with a POST that carries
the page's hidden state plus the fish button. The page prints its own date
("تاريخ اليوم"), and this script refuses to write anything unless that date is
today in Cairo. On failure it exits non-zero and leaves the previous JSON
untouched, so a stale file is never relabelled as today.
"""
import json
import os
import re
import sys
import time
import http.cookiejar
import urllib.parse
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

URL = "http://www.oboormarket.org.eg/Prices_ar.aspx"
FISH_BUTTON = "ctl00$ContentPlaceHolder1$Button5"
FISH_BUTTON_VALUE = "اصناف الاسماك"
CAIRO = ZoneInfo("Africa/Cairo")
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "data", "prices.json")
HISTORY = os.path.join(HERE, "data", "history.json")
HISTORY_SPECIES = ["بلطى 1", "بوري 1", "جمبري 1", "كابوريا", "قشر بياض", "بلطى 2"]
# A wrong tab (vegetables, fruit, bananas) would still carry today's date, so the
# fish tab is confirmed by the names it lists.
FISH_WORDS = ("بلطى", "بوري", "جمبري", "سمك", "كابوريا", "مكرونة", "بربون", "دنيس",
              "سردين", "قراميط", "بياض", "مرجان", "ماكريل", "سبيط", "كسكمري", "شعور")
NOT_FISH = ("طماطم", "بطاطس", "بصل", "خيار", "موز", "برتقال", "تفاح", "عنب", "فراولة",
            "فلفل", "باذنجان", "كوسة", "جزر", "ليمون", "مانجو", "جوافة")
HISTORY_DAYS = 30


def opener():
    cj = http.cookiejar.CookieJar()
    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
    op.addheaders = [("User-Agent", UA), ("Accept-Language", "ar,en;q=0.8")]
    return op


def hidden(html, name):
    m = re.search(r'id="%s"[^>]*value="([^"]*)"' % re.escape(name), html)
    if not m:
        m = re.search(r'value="([^"]*)"[^>]*id="%s"' % re.escape(name), html)
    return m.group(1) if m else ""


def fetch_fish_html(op):
    first = op.open(URL, timeout=45).read().decode("utf-8", "replace")
    data = {
        "__EVENTTARGET": "",
        "__EVENTARGUMENT": "",
        "__VIEWSTATE": hidden(first, "__VIEWSTATE"),
        "__VIEWSTATEGENERATOR": hidden(first, "__VIEWSTATEGENERATOR"),
        "__EVENTVALIDATION": hidden(first, "__EVENTVALIDATION"),
        FISH_BUTTON: FISH_BUTTON_VALUE,
    }
    body = urllib.parse.urlencode(data).encode("utf-8")
    req = urllib.request.Request(URL, data=body, headers={
        "Content-Type": "application/x-www-form-urlencoded",
        "Referer": URL,
    })
    return op.open(req, timeout=45).read().decode("utf-8", "replace")


def parse_date(html):
    m = re.search(r"تاريخ اليوم\s*:\s*(\d{1,2})/(\d{1,2})/(\d{4})", html)
    if not m:
        return None
    month, day, year = (int(x) for x in m.groups())
    return datetime(year, month, day).date()


def parse_items(html):
    items = []
    for card in re.split(r"<div class='col-6", html)[1:]:
        name = re.search(r"<h5[^>]*>(.*?)</h5>", card)
        if not name:
            continue
        prices = re.findall(r"<strong>\s*([0-9]+(?:\.[0-9]+)?)\s*</strong>", card)
        pack = re.search(r"العبوة:\s*<strong>(.*?)</strong>", card)
        unit = re.search(r"class='status'>(.*?)</span>", card)
        clean = lambda s: re.sub(r"\s+", " ", s or "").strip()
        if len(prices) < 2:
            continue
        lo, hi = float(prices[0]), float(prices[1])
        if lo > hi:
            lo, hi = hi, lo
        avg = (lo + hi) / 2
        items.append({
            "name": clean(name.group(1)),
            "min": int(lo) if lo == int(lo) else lo,
            "max": int(hi) if hi == int(hi) else hi,
            "avg": int(avg) if avg == int(avg) else round(avg, 1),
            "unit": clean(unit.group(1)) if unit else "كيلو",
            "pack": clean(pack.group(1)) if pack else "",
        })
    return items


def looks_like_fish(items):
    names = [i["name"] for i in items]
    # exact names only: some fish are named like fruit ("موزة")
    if any(n.strip() in NOT_FISH for n in names):
        return False, "page looks like the vegetables/fruit tab, not fish"
    hits = sum(1 for n in names if any(w in n for w in FISH_WORDS))
    if hits < 5:
        return False, "only %d of %d names look like fish" % (hits, len(names))
    return True, ""


def update_history(prices):
    hist = {"species": HISTORY_SPECIES, "days": []}
    if os.path.exists(HISTORY):
        try:
            with open(HISTORY, encoding="utf-8") as fh:
                old = json.load(fh)
            if isinstance(old.get("days"), list):
                hist = old
        except (ValueError, OSError):
            pass
    by_name = {i["name"]: i for i in prices["items"]}
    row = {"date": prices["date"], "items": {}}
    for name in HISTORY_SPECIES:
        if name in by_name:
            row["items"][name] = {k: by_name[name][k] for k in ("min", "max", "avg")}
    days = [d for d in hist["days"] if d.get("date") != prices["date"]]
    days.append(row)
    days.sort(key=lambda d: d["date"])
    hist["species"] = HISTORY_SPECIES
    hist["days"] = days[-HISTORY_DAYS:]
    return hist


def main():
    today = datetime.now(CAIRO).date()
    attempts = int(os.environ.get("ATTEMPTS", "4"))
    pause = int(os.environ.get("ATTEMPT_PAUSE_SECONDS", "120"))
    last_problem = "no attempt made"
    for n in range(1, attempts + 1):
        try:
            html = fetch_fish_html(opener())
            page_date = parse_date(html)
            items = parse_items(html)
            if page_date is None:
                last_problem = "page date not found"
            elif page_date != today:
                last_problem = "page date is %s, not today (%s)" % (page_date, today)
            elif len(items) < 10:
                last_problem = "only %d items parsed" % len(items)
            elif not looks_like_fish(items)[0]:
                last_problem = looks_like_fish(items)[1]
            else:
                prices = {
                    "date": today.isoformat(),
                    "updated_at": datetime.now(CAIRO).isoformat(timespec="seconds"),
                    "market": "سوق العبور",
                    "kind": "جملة",
                    "source": "oboormarket",
                    "source_url": URL,
                    "avg_computed": True,
                    "item_count": len(items),
                    "items": items,
                }
                os.makedirs(os.path.dirname(OUT), exist_ok=True)
                with open(OUT, "w", encoding="utf-8") as fh:
                    json.dump(prices, fh, ensure_ascii=False, indent=1)
                    fh.write("\n")
                with open(HISTORY, "w", encoding="utf-8") as fh:
                    json.dump(update_history(prices), fh, ensure_ascii=False, indent=1)
                    fh.write("\n")
                print("wrote %d items for %s" % (len(items), today))
                return 0
        except Exception as exc:
            last_problem = "%s: %s" % (type(exc).__name__, exc)
        print("attempt %d/%d failed: %s" % (n, attempts, last_problem), flush=True)
        if n < attempts:
            time.sleep(pause)
    print("GIVING UP: %s (kept the previous data file as is)" % last_problem, file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
