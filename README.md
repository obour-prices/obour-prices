# أسعار سمك سوق العبور / Obour fish prices

A public JSON feed of today's wholesale fish prices at Souq El Obour (سوق العبور),
Cairo, refreshed every morning by a scheduled GitHub Actions job.

## Files

| Path | What it is |
| --- | --- |
| `data/prices.json` | Today's prices. This is the file an app should read. |
| `data/history.json` | Last 30 days for a few main species (min / max / avg per day). |
| `fetch_prices.py` | The scraper. Standard library only, no dependencies. |
| `.github/workflows/update-prices.yml` | The daily scheduled job. |

## prices.json

```json
{
  "date": "2026-12-08",
  "updated_at": "2026-12-08T23:04:31+02:00",
  "market": "سوق العبور",
  "kind": "جملة",
  "source": "oboormarket",
  "source_url": "http://www.oboormarket.org.eg/Prices_ar.aspx",
  "avg_computed": true,
  "item_count": 42,
  "items": [
    {"name": "بلطى 1", "min": 69, "max": 73, "avg": 71, "unit": "كيلو", "pack": "تكنا بلاستيك"}
  ]
}
```

* `date` is the date the market published (the page's own date), in Cairo time.
* `min` / `max` are the market's "من سعر" / "الى سعر" per kilo, in Egyptian pounds.
* `avg` is computed here as `(min + max) / 2`; the market publishes no average, which is
  why `avg_computed` is `true`.
* `kind` is `جملة` (wholesale). There is one market in this feed: سوق العبور.
* `pack` is the packaging the market lists (تكنا بلاستيك, براميل, جوال, …).

## How the update works

`.github/workflows/update-prices.yml` runs `fetch_prices.py` twice a morning
(06:30 and 09:30 UTC). The script opens the official market page, selects the
"اصناف الاسماك" tab, and reads the date the page prints for itself.

**The date guard:** if the page's own date is not today in Cairo, the script
writes nothing, exits non-zero and the job fails. The published file therefore
never shows yesterday's numbers under today's date; it keeps the last good day
and its own `date` field until the market publishes again.

The job commits only when `data/` changed. No secrets are used, and nothing but
`data/` is written.

## Source

Official Cairo governorate market site:
<http://www.oboormarket.org.eg/Prices_ar.aspx> (Arabic, HTTP only).
