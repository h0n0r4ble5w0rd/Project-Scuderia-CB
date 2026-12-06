"""The PLL Discord bot as a small Flask web app (Vercel finds `app` in this file).
Set it as the Interactions Endpoint URL in the Discord Developer Portal. Environment variables (Vercel > Settings > Environment Variables):
  DISCORD_PUBLIC_KEY        Developer Portal > General Information > Public Key
  GCP_SERVICE_ACCOUNT_JSON  the same service account JSON the app uses (the whole JSON as one value)
  PLLTRACK_ID, PLLSTATS_ID  the two spreadsheet IDs"""
import json
import os

from flask import Flask, Response, request

import bot_core as B
from data_source import Data

app = Flask(__name__)


@app.get("/")
@app.get("/api/interactions")
def health():
    key = os.environ.get("DISCORD_PUBLIC_KEY", "")
    ok_key = len(key) == 64 and all(c in "0123456789abcdefABCDEF" for c in key)
    return {"ok": True, "service": "PLL Discord bot", "public_key": "ok" if ok_key else f"WRONG (found {len(key)} characters, need 64 letters and numbers)" if key else "MISSING",
            "sheets": "set" if all(os.environ.get(k) for k in ("GCP_SERVICE_ACCOUNT_JSON", "PLLTRACK_ID", "PLLSTATS_ID")) else "MISSING one of GCP_SERVICE_ACCOUNT_JSON, PLLTRACK_ID, PLLSTATS_ID"}


@app.post("/")
@app.post("/api/interactions")
def interactions():
    body = request.get_data()
    if not B.verify_signature(os.environ.get("DISCORD_PUBLIC_KEY", ""), request.headers.get("X-Signature-Ed25519", ""), request.headers.get("X-Signature-Timestamp", ""), body):
        return Response(json.dumps({"error": "bad signature"}), status=401, mimetype="application/json")
    try:
        out = B.handle(json.loads(body), Data())
    except Exception as e:  # never show internals in Discord
        print("interaction error:", type(e).__name__, str(e)[:200])
        out = B.reply("Something went wrong on my side. Try again in a minute.", private=True)
    return out
