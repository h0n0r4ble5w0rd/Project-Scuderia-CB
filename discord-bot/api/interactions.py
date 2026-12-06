"""Vercel serverless endpoint for Discord slash commands. Set it as the Interactions Endpoint URL in the Discord Developer Portal.
Environment variables (Vercel > Settings > Environment Variables):
  DISCORD_PUBLIC_KEY        Developer Portal > General Information > Public Key
  GCP_SERVICE_ACCOUNT_JSON  the same service account JSON the app uses (the whole JSON as one value)
  PLLTRACK_ID, PLLSTATS_ID  the two spreadsheet IDs"""
import json
import os
import re
import sys
import time
import urllib.request
from http.server import BaseHTTPRequestHandler

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot_core as B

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
                body = urllib.request.urlopen(req, timeout=5).read(1_500_000).decode("utf-8", "replace")
                m = re.search(r'dailyTime\\*"\s*:\s*\\*"(\d{1,2}):(\d{2})', body)
                return (int(m.group(1)), int(m.group(2))) if m else None
            except Exception:
                return None
        return cached("daily", 6 * 3600, get)

    def save_claim(self, row):
        sh = _gc().open_by_key(os.environ["PLLSTATS_ID"])
        try:
            ws = sh.worksheet("Claim Codes")
        except Exception:
            ws = sh.add_worksheet("Claim Codes", rows=1000, cols=6)
            ws.append_row(["CodeHash", "DiscordId", "Names", "Created", "Expires", "Used"])
        ws.append_row(row, value_input_option="RAW")


class handler(BaseHTTPRequestHandler):
    def _send(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self._send(200, {"ok": True, "service": "PLL Discord bot"})

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        if not B.verify_signature(os.environ.get("DISCORD_PUBLIC_KEY", ""), self.headers.get("X-Signature-Ed25519", ""), self.headers.get("X-Signature-Timestamp", ""), body):
            return self._send(401, {"error": "bad signature"})
        try:
            out = B.handle(json.loads(body), Data())
        except Exception as e:  # never show internals in Discord
            print("interaction error:", type(e).__name__, str(e)[:200])
            out = B.reply("Something went wrong on my side. Try again in a minute.", private=True)
        self._send(200, out)
