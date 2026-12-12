"""« Ce soir », reprendre une lecture et lancer un titre sur la télé."""
import itertools
import time
import urllib.error
import urllib.parse
import urllib.request

import categories
import core
import discover
import library
import tv
import tvmeta

ADULT = ("-12", "-16", "-18", "12", "16", "18")
_command = itertools.count(1)


def movies_on_server():
    return (core._load("library.json", None) or library.movies())["movies"]


def server_card(c):
    return {"type": "movie", "id": c["tmdbId"], "rk": c["id"], "title": c["title"], "year": c["year"] or "",
            "imdb": c["imdb"], "tmdb": c["tmdb"], "owned": True, "seen": c["watched"], "summary": c["summary"],
            "date": c["released"], "thumb": c["thumb"], "poster": "", "backdrop": "",
            "sub": f"{c['minutes']} min" if c["minutes"] else ""}


def for_children(program, group):
    text = tv.plain(" ".join(program["categories"]))
    if str(program.get("age", "")).strip() in ADULT:
        return False
    return group == "jeunesse" or any(w in text for w in ("jeunesse", "animation", "familial", "dessin anime"))


def suggest(q):
    cfg = core.config()
    kids = q.get("who") == "kids"
    minutes = max(0, int(q.get("max") or 0))
    out = {"tv": [], "abos": [], "server": [], "errors": []}

    def attempt(name, build):
        try:
            out[name] = build()
        except (RuntimeError, KeyError, TypeError, ValueError) as e:
            out["errors"].append(str(e))

    def on_tv():
        data = tv.guide({"theme": "tonight"})
        groups = {c["name"]: c["group"] for c in data["channels"]}
        found = [p for p in data["items"] if tvmeta.kind_of(p["categories"])
                 and not (minutes and p["stop"] - p["start"] > (minutes + 15) * 60)    # la publicité compte
                 and not (kids and not for_children(p, groups.get(p["channel"])))]
        tvmeta.enrich(found)
        found.sort(key=lambda p: -((p.get("meta") or {}).get("imdb") or 0))
        return found[:12]

    def on_subscriptions():
        short = 0 < minutes <= 60            # moins d'une heure : plutôt un épisode
        query = {"type": "tv" if short else "movie", "sort": "imdb", "unseen": "1"}
        if kids:
            query["cat"] = categories.KIDS
        if minutes and not short:
            query["maxrun"] = str(minutes)
        return discover.discover(query)["items"][:12]

    def at_home():
        found = [c for c in movies_on_server() if not c["watched"] and not (kids and not c["kids"])
                 and not (minutes and c["minutes"] > minutes)]
        found.sort(key=lambda c: -(c["imdb"] or c["tmdb"] or c["audience"] or 0))
        return [server_card(c) for c in found[:12]]

    attempt("tv", on_tv)
    if cfg["tmdb_key"]:
        attempt("abos", on_subscriptions)
    if cfg["plex_url"] and cfg["plex_token"]:
        attempt("server", at_home)
    return out


# ---------- reprendre et lire ----------

def plex():
    cfg = core.config()
    if not (cfg["plex_url"] and cfg["plex_token"]):
        raise RuntimeError("Plex n'est pas configuré (voir Réglages).")
    return core.Plex(cfg)


def deck():
    """Ce qui est commencé, et l'épisode suivant de chaque série."""
    out = []
    for m in plex().call("/library/onDeck").get("Metadata", [])[:20]:
        episode = m.get("type") == "episode"
        total, done = m.get("duration", 0), m.get("viewOffset", 0)
        left = f"{round((total - done) / 60000)} min restantes" if done and total else "À suivre"
        number = f"S{m.get('parentIndex', '?')} E{m.get('index', '?')}, " if episode else ""
        out.append({"rk": str(m["ratingKey"]), "title": m.get("grandparentTitle") if episode else m.get("title", "?"),
                    "sub": number + left, "episode": m.get("title", "") if episode else "",
                    "summary": m.get("summary", ""), "progress": round(done / total, 3) if total else 0,
                    "thumb": (m.get("grandparentThumb") if episode else m.get("thumb")) or m.get("thumb", "")})
    return {"items": out}


def playable(kind, tmdb_id):
    """Identifiant Plex d'un film présent sur le serveur, avec ses langues."""
    if kind != "movie":
        return {"rk": ""}
    card = next((c for c in movies_on_server() if c["tmdbId"] == int(tmdb_id)), None)
    if not card:
        return {"rk": ""}
    audio, subs = set(), set()
    detail = plex().call(f"/library/metadata/{card['id']}").get("Metadata") or [{}]
    for media in detail[0].get("Media", []):
        for part in media.get("Part", []):
            for s in part.get("Stream", []):
                name = s.get("language") or s.get("languageCode")
                if name and s.get("streamType") == 2:
                    audio.add(name)
                if name and s.get("streamType") == 3:
                    subs.add(name)
    return {"rk": card["id"], "audio": sorted(audio), "subs": sorted(subs)}


def players():
    """Les lecteurs Plex allumés qui acceptent d'être pilotés."""
    found = plex().call("/clients").get("Server", [])
    return {"items": [{"id": p["machineIdentifier"], "name": p.get("name") or p.get("product", "Lecteur")}
                      for p in found if p.get("machineIdentifier")]}


def play(rk, player):
    cfg, server = core.config(), plex()
    rk = str(int(rk))
    if player not in [p["id"] for p in players()["items"]]:
        raise RuntimeError("Ce lecteur n'est plus visible. Ouvre Plex sur la télé puis réessaie.")
    machine = server.call("/identity").get("machineIdentifier")
    item = (server.call(f"/library/metadata/{rk}").get("Metadata") or [{}])[0]
    queue = server.call("/playQueues", method="POST", type="video", continuous=0,
                        uri=f"server://{machine}/com.plexapp.plugins.library/library/metadata/{rk}")
    where = urllib.parse.urlsplit(cfg["plex_url"])
    query = urllib.parse.urlencode({
        "key": f"/library/metadata/{rk}", "offset": item.get("viewOffset", 0), "machineIdentifier": machine,
        "protocol": where.scheme, "address": where.hostname, "port": where.port or 32400, "type": "video",
        "containerKey": f"/playQueues/{queue.get('playQueueID')}?window=100&own=1", "commandID": next(_command)})
    request = urllib.request.Request(f"{cfg['plex_url']}/player/playback/playMedia?{query}", headers={
        "X-Plex-Token": cfg["plex_token"], "X-Plex-Target-Client-Identifier": player,
        "X-Plex-Client-Identifier": "plexnettoyeur"})
    try:
        with urllib.request.urlopen(request, timeout=20) as answer:
            answer.read()
    except (urllib.error.URLError, OSError) as e:
        print("lecture à distance :", e, time.strftime("%H:%M"), flush=True)
        raise RuntimeError("La télé n'a pas accepté la commande. Vérifie que Plex y est ouvert.") from None
    core.log(f"Lecture lancée sur la télé : {item.get('title', rk)}")
    return {"ok": True}
