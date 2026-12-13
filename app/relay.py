"""Une adresse fixe pour le quiz, grâce à un « Worker » Cloudflare gratuit.

L'adresse du tunnel gratuit change à chaque redémarrage. Le relais, lui, garde la sienne
(https://cinemaison.<votre-compte>.workers.dev) et renvoie vers le tunnel du moment.
CinéMaison l'installe et le met à jour elle-même avec un jeton d'API.
"""
import json
import secrets
import threading
import time
import urllib.error
import urllib.request

import core
import tunnel

API = "https://api.cloudflare.com/client/v4"
NAME = "cinemaison"
SCRIPT = """export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const path = url.pathname === "/" ? "/studio" : url.pathname;
    return new Response(null, {status: 302, headers: {Location: env.TARGET + path + url.search, "Cache-Control": "no-store"}});
  }
};
"""
_lock = threading.Lock()


def _call(token, method, path, data=None, kind="application/json"):
    req = urllib.request.Request(API + path, data=data, method=method,
                                 headers={"Authorization": "Bearer " + token, **({"Content-Type": kind} if data else {})})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return json.load(resp).get("result")
    except urllib.error.HTTPError as e:
        try:
            message = "; ".join(str(x.get("message", "")) for x in json.load(e).get("errors", []))
        except (ValueError, AttributeError):
            message = ""
        raise RuntimeError(f"Cloudflare refuse ({e.code}) : {message or 'vérifie le jeton et ses droits'}") from None
    except (OSError, ValueError):
        raise RuntimeError("Cloudflare est injoignable.") from None


def _upload(target):
    """Le corps multipart d'un Worker : sa description et son unique fichier."""
    boundary = "cm" + secrets.token_hex(16)
    meta = {"main_module": "relay.js", "compatibility_date": "2026-01-01",
            "bindings": [{"type": "plain_text", "name": "TARGET", "text": target}]}
    parts = [("metadata", "", "application/json", json.dumps(meta)),
             ("relay.js", '; filename="relay.js"', "application/javascript+module", SCRIPT)]
    body = "".join(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"{extra}\r\n'
                   f"Content-Type: {kind}\r\n\r\n{content}\r\n" for name, extra, kind, content in parts)
    return (body + f"--{boundary}--\r\n").encode(), "multipart/form-data; boundary=" + boundary


def saved():
    return core._load("relay.json", {})


def address(target):
    """L'adresse fixe, seulement si le relais pointe bien vers le tunnel du moment."""
    state = saved()
    return state.get("url", "") if target and core.config()["cf_token"] and state.get("target") == target else ""


def publish(cfg=None):
    """Installe ou met à jour le relais ; renvoie son adresse fixe."""
    cfg = cfg or core.config()
    token = cfg["cf_token"]
    if not token:
        raise RuntimeError("Colle d'abord le jeton Cloudflare.")
    target, problem = tunnel.status()
    if not target:
        raise RuntimeError(problem)
    with _lock:
        account = cfg["cf_account"]
        if not account:
            found = _call(token, "GET", "/accounts") or []
            if not found:
                raise RuntimeError("Compte introuvable : ajoute le droit « Account Settings : Read » au jeton, "
                                   "ou colle l'identifiant du compte.")
            account = found[0]["id"]
        sub = (_call(token, "GET", f"/accounts/{account}/workers/subdomain") or {}).get("subdomain")
        if not sub:
            raise RuntimeError("Ouvre une fois « Workers & Pages » sur dash.cloudflare.com pour choisir ton nom en .workers.dev.")
        data, kind = _upload(target)
        _call(token, "PUT", f"/accounts/{account}/workers/scripts/{NAME}", data, kind)
        _call(token, "POST", f"/accounts/{account}/workers/scripts/{NAME}/subdomain",
              json.dumps({"enabled": True, "previews_enabled": False}).encode())
        url = f"https://{NAME}.{sub}.workers.dev"
        core._save("relay.json", {"url": url, "target": target, "time": time.time()})
    return url


def keep():
    """Suit le tunnel : après un redémarrage, le relais reçoit la nouvelle adresse."""
    wait = 30
    while True:
        time.sleep(wait)
        wait = 60
        try:
            cfg = core.config()
            if cfg["cf_token"]:
                target = tunnel.status()[0]
                if target and target != saved().get("target"):
                    print("Relais Cloudflare à jour :", publish(cfg), flush=True)
        except Exception as e:                     # on réessaie plus tard, sans insister
            print("relais Cloudflare :", e, flush=True)
            wait = 900
