#!/usr/bin/env python3
"""Update stocks.json for the iPad dashboard.

Data source: TradingView public scanner endpoints (unofficial, no key).
The script preserves the existing stock order, names and tags in stocks.json.
It only rewrites the file when at least one quote actually changes.
"""

import json
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA_FILE = ROOT / "stocks.json"
HKT = timezone(timedelta(hours=8))
COLUMNS = ["close", "change_abs", "change"]
HEADERS = {
    "Content-Type": "application/json",
    "User-Agent": "Mozilla/5.0 (compatible; ipad-dashboard/1.0)",
    "Origin": "https://www.tradingview.com",
    "Referer": "https://www.tradingview.com/",
}


def tv_symbol(code):
    if code == "NET":
        return "NASDAQ:NET"
    return "HKEX:" + str(int(code))


def fetch_market(market, tickers):
    if not tickers:
        return {}
    body = json.dumps(
        {"symbols": {"tickers": tickers, "query": {"types": []}}, "columns": COLUMNS}
    ).encode("utf-8")
    request = urllib.request.Request(
        "https://scanner.tradingview.com/" + market + "/scan",
        data=body,
        headers=HEADERS,
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        payload = json.loads(response.read().decode("utf-8"))
    result = {}
    for row in payload.get("data") or []:
        values = row.get("d") or []
        if len(values) >= 3 and values[0] is not None:
            result[row.get("s")] = {
                "price": values[0],
                "change": values[1] if values[1] is not None else 0,
                "pct": values[2] if values[2] is not None else 0,
            }
    return result


def comparable(data):
    return {
        "hsi": data.get("hsi"),
        "stocks": [
            {key: row.get(key) for key in ("code", "price", "change", "pct")}
            for row in data.get("stocks", [])
        ],
    }


def main():
    data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    stocks = data.get("stocks") or []
    hk_tickers = []
    us_tickers = []
    seen = set()
    for row in stocks:
        code = str(row["code"])
        if code in seen:
            continue
        seen.add(code)
        ticker = tv_symbol(code)
        (us_tickers if code == "NET" else hk_tickers).append(ticker)

    quotes = {}
    errors = []
    for market, tickers in (("hongkong", hk_tickers + ["HSI:HSI"]), ("america", us_tickers)):
        try:
            quotes.update(fetch_market(market, tickers))
        except Exception as exc:  # keep last good data if a source fails
            errors.append(market + ": " + str(exc))

    updated = 0
    for row in stocks:
        quote = quotes.get(tv_symbol(str(row["code"])))
        if quote:
            row.update(quote)
            updated += 1

    hsi = quotes.get("HSI:HSI")
    if hsi:
        data["hsi"] = hsi

    # Do not replace a good snapshot with a mostly-empty response.
    if updated < max(8, len(seen) // 2):
        print("Too few quotes returned (%s); keeping existing stocks.json" % updated)
        if errors:
            print("; ".join(errors))
        return 1

    old = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    if comparable(old) == comparable(data):
        print("Quotes unchanged; stocks.json not rewritten")
        return 0

    data["updatedAt"] = datetime.now(HKT).strftime("%Y-%m-%d %H:%M HKT")
    data["source"] = "TradingView scanner (delayed quotes may apply)"
    DATA_FILE.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print("Updated %s stock rows at %s" % (updated, data["updatedAt"]))
    if errors:
        print("Partial source errors: " + "; ".join(errors))
    return 0


if __name__ == "__main__":
    sys.exit(main())
