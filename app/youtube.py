"""Vidéos YouTube autour d'un film ou d'une série : univers expliqué, théories, actus."""
import datetime
import html
import time

import core
import tv

TOPICS = {"clip": "extrait scène VF", "theory": "théorie", "analysis": "analyse explication", "lore": "lore univers expliqué", "news": "actu"}
API = "https://www.googleapis.com/youtube/v3/search"
_cache = {}                     # une journée : le quota gratuit est d'environ 100 recherches par jour


def videos(topic, title, kind):
    cfg = core.config()
    title = " ".join(str(title).split())[:80]
    if topic not in TOPICS or len(title) < 1:
        raise RuntimeError("Recherche inconnue.")
    what = "série" if kind == "tv" else "film"
    query = f'"{title}" {what} {TOPICS[topic]}'
    if not cfg["youtube_key"]:
        return {"items": [], "query": query, "key": False}
    saved = _cache.get(query)
    if saved and time.time() - saved[0] < 86400:
        return saved[1]
    params = {"key": cfg["youtube_key"], "part": "snippet", "type": "video", "videoEmbeddable": "true",
              "maxResults": 15, "regionCode": "FR", "relevanceLanguage": "fr", "safeSearch": "moderate", "q": query}
    if topic == "news":
        since = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=180)
        params["publishedAfter"] = since.strftime("%Y-%m-%dT%H:%M:%SZ")
    try:
        data = core.request("GET", API, params=params) or {}
    except RuntimeError as e:
        if "refusée" in str(e):
            raise RuntimeError("YouTube refuse la demande : clé à vérifier, ou les recherches du jour sont épuisées.") from None
        raise
    wanted, found = tv.plain(title), []
    for x in data.get("items", []):
        key, info = x.get("id", {}).get("videoId"), x.get("snippet", {})
        name = html.unescape(info.get("title", ""))
        if key and name:
            found.append({"key": key, "name": name, "channel": html.unescape(info.get("channelTitle", "")),
                          "date": info.get("publishedAt", "")[:10]})
    named = [v for v in found if wanted in tv.plain(v["name"])]          # d'abord celles qui nomment le titre
    out = {"items": (named or found)[:8], "query": query, "key": True}
    _cache[query] = time.time(), out
    return out
