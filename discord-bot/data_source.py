"""Sheets and game access for the bot (kept apart from bot_core so that stays pure)."""
import json
import os
import re
import time
import urllib.request

_cache = {}


def _gc():
    import gspread
    return gspread.service_account_from_dict(json.loads(os.environ["GCP_SERVICE_ACCOUNT_JSON"]))


def cached(key, ttl, fn):
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < ttl:
        return hit[1]
    val = fn()
    _cache[key] = (time.time(), val)
    return val


class Data:
    def ovr(self):
        return cached("ovr", 60, lambda: _gc().open_by_key(os.environ["PLLTRACK_ID"]).values_batch_get(["OVR!A1:K100"], params={"valueRenderOption": "UNFORMATTED_VALUE"})["valueRanges"][0].get("values", []))

    def teams(self):
        return cached("teams", 60, lambda: _gc().open_by_key(os.environ["PLLTRACK_ID"]).values_batch_get(["Teams!A4:I9"])["valueRanges"][0].get("values", []))

    def daily_time(self):
        def get():
            try:
                req = urllib.request.Request("https://racing.mdesigns.dk/", headers={"User-Agent": "PLL-Assistant-bot"})
                body = urllib.request.urlopen(req, timeout=2).read(1_500_000).decode("utf-8", "replace")
                m = re.search(r'dailyTime\\*"\s*:\s*\\*"(\d{1,2}):(\d{2})', body)
                return (int(m.group(1)), int(m.group(2))) if m else None
            except Exception:
                return None
        return cached("daily", 6 * 3600, get)

    def save_claim(self, row):
        sh = _gc().open_by_key(os.environ["PLLTRACK_ID"])   # claim codes are personal data: PLLTrack, not PLLStats
        try:
            ws = sh.worksheet("Claim Codes")
        except Exception:
            ws = sh.add_worksheet("Claim Codes", rows=1000, cols=6)
            ws.append_row(["CodeHash", "DiscordId", "Names", "Created", "Expires", "Used"])
        ws.append_row(row, value_input_option="RAW")
