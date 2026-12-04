# PLL Assistant (Streamlit)

Password-locked site reading PLLTrack (rankings, pairs, teams, synergy) and answering questions with Claude.

## 1. Google access (once)
1. Google Cloud Console: create a project, enable the **Google Sheets API**.
2. Create a **service account**, then Keys > Add key > JSON.
3. Open both sheets and Share them with the service account's email as **Viewer**.
4. Paste the JSON fields into `[gcp_service_account]` in `.streamlit/secrets.toml`.

## 2. Run locally
```
pip install -r requirements.txt
streamlit run app.py
```

## 3. Deploy (Streamlit Community Cloud)
1. Push `app.py` and `requirements.txt` to a **private** GitHub repo. Do NOT push `.streamlit/secrets.toml` or `PASSWORDS_PRIVATE.txt`.
2. share.streamlit.io > New app > pick the repo > Advanced settings > Secrets: paste the contents of `secrets.toml`.
3. Optional: add your Anthropic API key under `[anthropic]` and set a monthly spend limit in the Anthropic console.

## Passwords
`secrets.toml` stores salted hashes only. Plaintext is in `PASSWORDS_PRIVATE.txt`: share each team only its own, keep admin, then delete the file.
To change one, generate a new hash with:
```
python -c "import hashlib,secrets;p=input('new password: ');s=secrets.token_hex(8);print(s+'$'+hashlib.pbkdf2_hmac('sha256',p.encode(),s.encode(),200000).hex())"
```
and replace that role's line under `[passwords]`.

## Access rules
- Team login: own drivers in full, other teams show rank/driver/team/composite only. Assistant sees own team only.
- Admin: everything.
- Read-only: results are still entered in the sheets.
