"""Public GET with retries and backoff (the public gateway needs no key)."""
import json
import time
import urllib.error
import urllib.request

UA = {'User-Agent': 'VaultFantasy-bot/1.0', 'Accept': 'application/json'}
GATEWAY = 'https://gateway.polymarket.us'
PLAYS_URL = 'https://raw.githubusercontent.com/Putput12-JP/Vault-Fantasy/sharp-data/v2_plays.json'


def get_json(url, timeout=30, tries=3, sleep=time.sleep):
    delay = 1.0
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
                return json.loads(r.read().decode('utf-8'))
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504) or attempt == tries - 1:
                raise
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError):
            if attempt == tries - 1:
                raise
        sleep(delay)
        delay = min(delay * 2, 8)
