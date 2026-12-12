"""Actualités cinéma et séries, lues dans des flux RSS (titre, image et lien vers l'article)."""
import email.utils
import html
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor

import core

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
        out.append({"title": html.unescape(title), "url": link, "image": image(item), "time": int(stamp),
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
    return {"items": unique[:40], "failed": sum(f is None for f in feeds), "feeds": len(urls)}
