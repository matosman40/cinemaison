"""Trakt : connexion par code et import des films et séries vus (lecture seule)."""
import calendar
import json
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

import core

API = os.environ.get("TRAKT_URL", "https://api.trakt.tv")
AUTH = os.environ.get("TRAKT_AUTH_URL", "https://auth.trakt.tv")
EVERY = 6 * 3600
lock = threading.RLock()          # un jeton de renouvellement ne sert qu'une fois
_pending = {}


def data():
    return {"tokens": {}, "movies": {}, "shows": {}, "time": 0, "error": "", **core._load("trakt.json", {})}


def call(url, body=None, token="", client=""):
    """(code HTTP, contenu). Une erreur HTTP n'est pas une exception : le code compte."""
    headers = {"Content-Type": "application/json", "Accept": "application/json",
               "User-Agent": "PlexNettoyeur/1.0", "trakt-api-version": "2"}
    if client:
        headers["trakt-api-key"] = client
    if token:
        headers["Authorization"] = "Bearer " + token
    request = urllib.request.Request(url, headers=headers,
                                     data=None if body is None else json.dumps(body).encode())
    try:
        with urllib.request.urlopen(request, timeout=30) as answer:
            raw = answer.read()
            status = answer.status
    except urllib.error.HTTPError as e:
        raw, status = e.read(), e.code
    except (urllib.error.URLError, OSError) as e:
        raise RuntimeError(f"Trakt injoignable ({getattr(e, 'reason', e)})") from None
    try:
        return status, json.loads(raw) if raw.strip() else {}
    except ValueError:
        return status, {}


def credentials(cfg):
    if not cfg["trakt_id"]:
        raise RuntimeError("Saisis le « Client ID » Trakt dans les réglages, puis enregistre.")
    out = {"client_id": cfg["trakt_id"]}
    if cfg["trakt_secret"]:               # seules les anciennes applications en ont un
        out["client_secret"] = cfg["trakt_secret"]
    return out


def start():
    keys = credentials(core.config())
    status, body = call(AUTH + "/oauth/device/code", {"client_id": keys["client_id"]})
    if status != 200 or "device_code" not in body:
        raise RuntimeError(f"Trakt refuse la demande (erreur {status}). Vérifie le Client ID.")
    _pending.clear()
    _pending.update(code=body["device_code"], until=time.time() + body.get("expires_in", 600))
    return {"code": body["user_code"], "url": body.get("verification_url", ""),
            "interval": max(2, body.get("interval", 5))}


def keep_tokens(body, client):
    with lock:
        state = data()
        state["tokens"] = {"access": body["access_token"], "refresh": body.get("refresh_token", ""),
                           "until": time.time() + body.get("expires_in", 7 * 86400), "client": client}
        state["error"] = ""
        core._save("trakt.json", state)


def poll():
    if not _pending or time.time() > _pending["until"]:
        raise RuntimeError("Le code a expiré, recommence la connexion.")
    keys = credentials(core.config())
    status, body = call(AUTH + "/oauth/device/token", {"code": _pending["code"], **keys})
    if status == 200 and "access_token" in body:
        keep_tokens(body, keys["client_id"])
        _pending.clear()
        return {"done": True}
    error = str(body.get("error", ""))
    if status == 429 or error == "slow_down" or error == "authorization_pending" or (status == 400 and not error):
        return {"done": False}
    _pending.clear()
    raise RuntimeError("Connexion refusée ou code expiré, recommence." if status != 401
                       else "Trakt refuse le Client ID ou le secret.")


def token(cfg):
    with lock:
        tokens = data()["tokens"]
        if not tokens or tokens.get("client") != cfg["trakt_id"]:
            raise RuntimeError("Trakt n'est pas connecté (Réglages > Trakt).")
        if tokens["until"] - time.time() > 3600:
            return tokens["access"]
        status, body = call(AUTH + "/oauth/token", {
            "refresh_token": tokens["refresh"], "grant_type": "refresh_token",
            "redirect_uri": "urn:ietf:wg:oauth:2.0:oob", **credentials(cfg)})
        if status == 429 or status >= 500:
            raise RuntimeError(f"Trakt est indisponible pour le moment (erreur {status}).")
        if status != 200 or "access_token" not in body:
            raise RuntimeError("Trakt demande une nouvelle connexion (Réglages > Trakt).")
        keep_tokens(body, cfg["trakt_id"])
        return body["access_token"]


def moment(text):
    try:
        return calendar.timegm(time.strptime(str(text)[:19], "%Y-%m-%dT%H:%M:%S"))
    except ValueError:
        return 0


def watched(cfg, access, kind):
    """{id TMDB: date du dernier visionnage} pour « movies » ou « shows »."""
    found, seen_ids = {}, set()
    item = kind[:-1]
    for page in range(1, 201):
        query = urllib.parse.urlencode({"page": page, "limit": 100})
        status, body = call(f"{API}/sync/watched/{kind}?{query}", token=access, client=cfg["trakt_id"])
        if status != 200 or not isinstance(body, list):
            raise RuntimeError(f"Trakt : erreur {status} pendant la lecture de l'historique.")
        new = 0
        for row in body:
            ids = (row.get(item) or {}).get("ids", {})
            if ids.get("trakt") in seen_ids:
                continue
            seen_ids.add(ids.get("trakt"))
            new += 1
            if ids.get("tmdb"):
                found[str(ids["tmdb"])] = moment(row.get("last_watched_at"))
        if not new:
            break
    return found


def sync():
    cfg = core.config()
    with lock:
        try:
            access = token(cfg)
            movies, shows = watched(cfg, access, "movies"), watched(cfg, access, "shows")
        except RuntimeError as e:
            state = data()
            state.update(error=str(e), tried=time.time())
            core._save("trakt.json", state)
            raise
        state = data()
        state.update(movies=movies, shows=shows, time=time.time(), tried=time.time(), error="")
        core._save("trakt.json", state)
    return status()


def sync_due():
    cfg, state = core.config(), data()
    if cfg["trakt_id"] and state["tokens"] and time.time() - state.get("tried", 0) >= EVERY:
        sync()


def movies(cfg):
    """Films vus d'après Trakt ; vide si Trakt n'est pas connecté."""
    state = data()
    return state["movies"] if cfg["trakt_id"] and state["tokens"] else {}


def status():
    state = data()
    return {"connected": bool(state["tokens"]) and state["tokens"].get("client") == core.config()["trakt_id"],
            "movies": len(state["movies"]), "shows": len(state["shows"]), "error": state["error"],
            "updated": time.strftime("%d/%m à %H:%M", time.localtime(state["time"])) if state["time"] else ""}


def disconnect():
    with lock:
        if os.path.exists(os.path.join(core.DATA_DIR, "trakt.json")):
            os.remove(os.path.join(core.DATA_DIR, "trakt.json"))
    _pending.clear()
    return status()
