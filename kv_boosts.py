"""Doc khung x2/x3 do nguoi dung sua trong app (luu o Cloudflare KV, khoa "boosts").
Can 3 bien moi truong (dung cung bo secret voi buoc day du lieu len Cloudflare):
  CF_ACCOUNT_ID, CF_KV_NAMESPACE_ID (namespace VOTE_DATA), CF_API_TOKEN (quyen doc KV)
fetch() tra ve [(tu_iso, den_iso, he_so)], hoac None neu chua luu gi / khong doc duoc
(khi do collect.py dung file khung_nhan_vote.txt nhu cu)."""
import json
import os
import urllib.error
import urllib.request

_cache = {}


def fetch():
    if "v" in _cache:
        return _cache["v"]
    acc, ns, tok = (os.environ.get(k, "").strip() for k in ("CF_ACCOUNT_ID", "CF_KV_NAMESPACE_ID", "CF_API_TOKEN"))
    res = None
    if acc and ns and tok:
        url = f"https://api.cloudflare.com/client/v4/accounts/{acc}/storage/kv/namespaces/{ns}/values/boosts"
        try:
            req = urllib.request.Request(url, headers={"Authorization": "Bearer " + tok})
            with urllib.request.urlopen(req, timeout=15) as r:
                res = [(a, b, int(k)) for a, b, k in json.loads(r.read().decode("utf-8"))]
        except urllib.error.HTTPError as e:
            if e.code != 404:   # 404 = chua luu khung nao trong app
                print(f"  [canh bao] khong doc duoc khung tu Cloudflare (HTTP {e.code}), dung file chu")
        except Exception as e:  # noqa: BLE001
            print(f"  [canh bao] khong doc duoc khung tu Cloudflare ({str(e)[:80]}), dung file chu")
    _cache["v"] = res
    return res
