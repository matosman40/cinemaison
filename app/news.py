"""Actualités cinéma et séries, lues dans des flux RSS (titre, image et lien vers l'article)."""
import email.utils
import html
import re
import urllib.parse
import unicodedata
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor

import core
import purchases
import wish

MEDIA = "{http://search.yahoo.com/mrss/}"
MAX_BYTES = 4_000_000


def web(url):
    return url if str(url).startswith(("https://", "http://")) else ""


def image(item):
    for tag in (MEDIA + "content", MEDIA + "thumbnail", "enclosure"):
        for node in item.findall(tag):
            url = node.get("url", "")
            if url.startswith("https://") and not node.get("type", "image").startswith(("audio", "video")):
                return url
    return ""


def parse(raw):
    if b"<!DOCTYPE" in raw[:2000] or b"<!ENTITY" in raw:
        raise ValueError("flux refusé")
    channel = ET.fromstring(raw).find("channel")
    source = (channel.findtext("title") or "").split(" - ")[0].split(" : ")[0].strip()[:40]
    out = []
    for item in channel.findall("item")[:25]:
        link, title = web((item.findtext("link") or "").strip()), (item.findtext("title") or "").strip()
        if not (link and title):
            continue
        try:
            stamp = email.utils.parsedate_to_datetime(item.findtext("pubDate")).timestamp()
        except (TypeError, ValueError):
            stamp = 0
        text = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", item.findtext("description") or "")).split())
        out.append({"text": text[:600], "category": (item.findtext("category") or "")[:60],
                    "title": html.unescape(title), "url": link, "image": image(item), "time": int(stamp),
                    "source": source or urllib.parse.urlsplit(link).netloc,
                    "summary": text[:180] + ("…" if len(text) > 180 else "")})
    return out


def read(url):
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 PlexNettoyeur"})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return parse(response.read(MAX_BYTES))
    except (OSError, ValueError, AttributeError, ET.ParseError) as e:
        print(f"Actualités {urllib.parse.urlsplit(url).netloc} : {e}", flush=True)
        return None


def flat(text):
    return unicodedata.normalize("NFD", str(text)).encode("ascii", "ignore").decode()


def mentions(item, name):
    """Le titre est-il cité ? Un titre d'un seul mot doit garder sa majuscule pour éviter les faux amis."""
    name = flat(name).strip()
    if len(name) < 4:
        return False
    strict = len(name.split()) == 1
    return bool(re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", flat(f"{item['title']} {item.get('text', '')}"),
                          0 if strict else re.I))


def classify(item):
    """film, série ou autre (télé, people…), d'après la rubrique puis le texte."""
    if item.get("related"):
        return "movie" if item["related"]["type"] == "movie" else "tv"
    category = flat(item.get("category", "")).lower()
    if re.search(r"emission|mags|insolite|people", category):
        return "other"
    words = f"{category} {flat(item['title'] + ' ' + item.get('text', '')).lower()}"
    if re.search(r"\bseries?\b|\bsaison\b|\bepisodes?\b", words):
        return "tv"
    if re.search(r"\bfilms?\b|\bcinema\b|box.?office|\brealisat", words):
        return "movie"
    return "other"


def known_titles():
    """Titres à reconnaître dans les actus : les tiens d'abord, puis les tendances de la semaine."""
    cfg = core.config()
    found = [i for i in wish.store()["items"] + purchases.store()["items"] if i.get("type")]
    if cfg["tmdb_key"]:
        for kind in ("movie", "tv"):
            for path in (f"/trending/{kind}/week", f"/{kind}/{'upcoming' if kind == 'movie' else 'on_the_air'}"):
                try:
                    results = core.tmdb(cfg, path, language="fr-FR").get("results", [])
                except RuntimeError:
                    continue
                for x in (x for x in results if isinstance(x, dict)):
                    date = x.get("release_date") or x.get("first_air_date") or ""
                    poster = x.get("poster_path")
                    found.append({"type": kind, "id": x["id"], "title": x.get("title") or x.get("name", ""),
                                  "year": date[:4],
                                  "poster": "https://image.tmdb.org/t/p/w342" + poster if poster else ""})
    unique = {}
    for x in found:
        if x.get("id") and x.get("title"):
            unique.setdefault((x["type"], x["id"]), x)
    return sorted(unique.values(), key=lambda x: -len(x["title"]))          # le titre le plus précis d'abord


def tag(items, titles):
    out = []
    for item in items:
        hit = next((t for t in titles if mentions(item, t["title"])), None)
        item = {**item, "related": {k: hit.get(k) for k in ("type", "id", "title", "year", "poster")} if hit else None}
        item["kind"] = classify(item)
        out.append(item)
    return out


def about(items, names):
    """Les articles qui citent l'un de ces titres."""
    return [x for x in items if any(mentions(x, n) for n in names if n)][:8]


def latest():
    urls = [u for u in (x.strip() for x in core.config()["news_feeds"].splitlines()) if web(u)][:6]
    with ThreadPoolExecutor(4) as pool:
        feeds = list(pool.map(read, urls))
    items = sorted((x for feed in feeds if feed for x in feed), key=lambda x: -x["time"])
    seen, unique = set(), []
    for x in items:
        if x["url"] not in seen:
            seen.add(x["url"])
            unique.append(x)
    return {"items": unique[:60], "failed": sum(f is None for f in feeds), "feeds": len(urls)}
