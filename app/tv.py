"""Programme TV (fichier XMLTV) : chaînes Canal+, beIN, sport, documentaires, favoris et rappels."""
import calendar
import gzip
import io
import lzma
import os
import re
import threading
import time
import unicodedata
import urllib.request
import xml.etree.ElementTree as ET
import zipfile

import core

DEFAULT_URL = os.environ.get("EPG_URL", "https://xmltvfr.fr/xmltv/xmltv_fr.xml.gz")
MAX_BYTES = 250 * 10 ** 6
MAX_AGE = 12 * 3600          # le fichier n'est retéléchargé que deux fois par jour au plus
RETRY = 900                  # après un échec

# l'ordre compte : la première famille qui correspond gagne
GROUPS = [
    ("docs", r"docs\b|planete|national geographic|nat ?geo|discovery|histoire|ushuaia|science|seasons|^arte$|rmc decouverte|animaux"),
    ("jeunesse", r"canal ?\+ kids|^gulli$|^boomerang$|^okoo|^piwi|^teletoon ?\+$|^tiji$"),
    ("bein", r"bein"),
    ("sport", r"eurosport|golf ?\+|golf plus|infosport|equipe|rmc sport|ligue 1|dazn|automoto|equidia|sport|canal\+ (foot|live|premier|formula|moto)"),
    ("canal", r"^canal ?\+|^canal plus"),
    ("cine", r"^cine ?\+|^ocs|paramount|warner ?tv|^tcm"),
    ("info", r"^cnews$|^france ?24$|public senat|^lcp|^bfm ?tv$|^tv5 ?monde info$"),
    ("tnt", r"^(tf1|france ?[2345]|m6|w9|tmc|tfx|6ter|cstar|t18|novo ?19|tf1 series.films|rmc (story|life)|tv5 ?monde|melody( tv)?|insomnia)$"),
]
VERSION = 2                  # à augmenter quand les familles changent : le programme est relu
THEMES = {
    "foot": r"\bfoot(ball)?\b",
    "rugby": r"\brugby\b|\btop 14\b",
    "f1": r"\bformule 1\b|\bformula one\b|\bf1\b",
    "moto": r"\bmoto ?gp\b|\bmoto[23]\b|superbike",
    "tennis": r"\btennis\b(?! de table)",
    "basket": r"\bbasket|\bnba\b",
    "docs": r"documentaire|animalier",
    "cine": r"\bfilm\b|cinema",
}

busy = threading.Lock()
file_lock = threading.Lock()
_memory = [0, None]


def plain(text):
    text = unicodedata.normalize("NFD", str(text)).encode("ascii", "ignore").decode()
    return " ".join(text.lower().split())


def path():
    return os.path.join(core.DATA_DIR, "tv.json")


def group_of(name):
    name = plain(name)
    return next((group for group, pattern in GROUPS if re.search(pattern, name)), "")


def stamp(value):
    """« 20261212203000 +0100 » en secondes depuis 1970."""
    value = value.strip()
    when = time.strptime(value[:14], "%Y%m%d%H%M%S")
    if " " not in value:
        return time.mktime(when)
    offset = value.split()[1]
    seconds = int(offset[1:3]) * 3600 + int(offset[3:5]) * 60
    return calendar.timegm(when) - (-seconds if offset[0] == "-" else seconds)


def unpack(data):
    if data[:2] == b"\x1f\x8b":
        return gzip.GzipFile(fileobj=io.BytesIO(data))
    if data[:6] == b"\xfd7zXZ\x00":
        return lzma.LZMAFile(io.BytesIO(data))
    if data[:4] == b"PK\x03\x04":
        archive = zipfile.ZipFile(io.BytesIO(data))
        return archive.open(archive.namelist()[0])
    return io.BytesIO(data)


def parse(stream, now):
    channels, programs, size = {}, [], [0]

    class Limited:                       # borne la taille décompressée
        def read(self, n=65536):
            chunk = stream.read(n if n and n > 0 else 65536)
            size[0] += len(chunk)
            if size[0] > MAX_BYTES:
                raise RuntimeError("Fichier de programme trop volumineux.")
            return chunk

    for _, node in ET.iterparse(Limited()):
        if node.tag == "channel":
            name = node.findtext("display-name", "")
            group = group_of(name)
            if group:
                channels[node.get("id")] = {"name": name, "group": group}
            node.clear()
        elif node.tag == "programme":
            cid = node.get("channel")
            if cid in channels:
                try:
                    start, stop = stamp(node.get("start", "")), stamp(node.get("stop", ""))
                except (ValueError, IndexError):
                    start = stop = 0
                if stop > now - 7200:
                    programs.append([
                        int(start), int(stop), cid, node.findtext("title", ""), node.findtext("sub-title", ""),
                        node.findtext("desc", "")[:400], [c.text or "" for c in node.findall("category")][:4],
                        node.find("previously-shown") is not None])
            node.clear()
    programs.sort(key=lambda p: (p[0], p[2]))
    return channels, programs


def refresh(force=False):
    """Télécharge le programme s'il est trop vieux. Un seul téléchargement à la fois."""
    url = core.config()["tv_url"] or DEFAULT_URL
    old = load()
    current = old.get("version") == VERSION
    age = time.time() - old.get("tried", 0)
    wait = MAX_AGE if old.get("programs") else RETRY
    if not force and current and old.get("url") == url and age < wait:
        return False
    if not busy.acquire(blocking=False):
        return False
    try:
        request = urllib.request.Request(url, headers={"User-Agent": "PlexNettoyeur (usage personnel)"})
        with urllib.request.urlopen(request, timeout=120) as answer:
            data = answer.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise RuntimeError("Fichier de programme trop volumineux.")
        channels, programs = parse(unpack(data), time.time())
        if not programs:
            raise RuntimeError("Aucun programme à venir pour les chaînes attendues dans ce fichier.")
        core._save("tv.json", {"version": VERSION, "url": url, "tried": time.time(), "time": time.time(), "error": "",
                               "channels": channels, "programs": programs})
        return True
    except Exception as e:
        core._save("tv.json", {**old, "version": VERSION, "url": url, "tried": time.time(), "error": str(e)[:200]})
        return False
    finally:
        busy.release()


def load():
    """Lecture du cache, gardée en mémoire tant que le fichier ne change pas."""
    try:
        changed = os.stat(path()).st_mtime_ns
    except OSError:
        return {}
    if changed != _memory[0]:
        _memory[:] = changed, core._load("tv.json", {})
    return _memory[1]


def refresh_later():
    threading.Thread(target=refresh, daemon=True).start()


# ---------- favoris ----------

def favorites():
    return {"words": [], "hidden": [], "notified": {}, **core._load("tvfav.json", {})}


def set_favorites(words=None, hidden=None):
    with file_lock:
        data = favorites()
        if words is not None:
            clean = [" ".join(str(w).split())[:60] for w in words]
            data["words"] = list({plain(w): w for w in clean if len(plain(w)) >= 2}.values())[:60]
        if hidden is not None:
            data["hidden"] = [str(h) for h in hidden][:500]
        core._save("tvfav.json", data)
        return data


def matcher(words):
    if not words:
        return lambda text: False
    pattern = re.compile("|".join(r"(?<!\w)" + re.escape(plain(w)) + r"(?!\w)" for w in words))
    return lambda text: bool(pattern.search(text))


def text_of(program):
    return plain(" ".join([program[3], program[4], *program[6]]))


def in_theme(theme, program, channel, text):
    if theme == "docs":
        return channel["group"] == "docs" or bool(re.search(THEMES["docs"], text))
    if theme in ("jeunesse", "info"):
        return channel["group"] == theme
    if theme == "sport":
        return channel["group"] in ("sport", "bein") or bool(re.search(r"\bsport", text))
    return bool(re.search(THEMES[theme], text)) if theme in THEMES else True


def card(program, data, liked, now):
    start, stop, cid, title, sub, desc, categories, replay = program
    return {"start": start, "stop": stop, "channel": data["channels"][cid]["name"], "title": title,
            "sub": sub, "desc": desc, "category": ", ".join(categories), "replay": replay,
            "live": start <= now < stop, "favorite": liked}


def guide(q, limit=150):
    refresh_later()
    data, fav, now = load(), favorites(), time.time()
    out = {"words": fav["words"], "items": [], "total": 0, "loading": False, "error": data.get("error", ""),
           "updated": time.strftime("%d/%m à %H:%M", time.localtime(data["time"])) if data.get("time") else "",
           "channels": [{"id": k, **v, "hidden": k in fav["hidden"]} for k, v in
                        sorted(data.get("channels", {}).items(), key=lambda x: (x[1]["group"], x[1]["name"]))]}
    if not data.get("programs"):
        out["loading"] = busy.locked() or not data.get("error")
        return out
    theme, search = q.get("theme", "all"), plain(q.get("q", ""))
    wanted = matcher(fav["words"])
    day = None
    if theme not in ("fav", "live") and not search:
        offset = max(0, min(6, int(q.get("day", 0))))
        day = time.strftime("%Y-%m-%d", time.localtime(now + offset * 86400))
    for p in data["programs"]:
        start, stop, cid = p[0], p[1], p[2]
        if stop <= now or cid in fav["hidden"]:
            continue
        if theme == "live" and not start <= now:
            continue
        if day and time.strftime("%Y-%m-%d", time.localtime(max(start, now))) != day:
            continue
        text = text_of(p)
        liked = wanted(text)
        if search:
            if search not in text + " " + plain(data["channels"][cid]["name"]):
                continue
        elif theme == "fav" and not liked or not in_theme(theme, p, data["channels"][cid], text):
            continue
        out["total"] += 1
        if len(out["items"]) < limit:
            out["items"].append(card(p, data, liked, now))
    return out


def alerts(cfg):
    """Notification peu avant un programme favori (hors rediffusions)."""
    fav = favorites()
    if not (cfg["tv_alerts"] and cfg["ntfy_url"] and fav["words"]):
        return 0
    refresh()
    data, now = load(), time.time()
    wanted = matcher(fav["words"])
    soon = []
    for p in data.get("programs", []):
        key = f"{p[0]}|{plain(p[3])}|{plain(p[4])}"
        if now < p[0] <= now + 1800 and not p[7] and p[2] not in fav["hidden"] and key not in fav["notified"] \
                and wanted(text_of(p)):
            fav["notified"][key] = now           # la même affiche sur deux chaînes : un seul rappel
            title = f"{p[3]} {p[4]}".strip()
            soon.append(f"{time.strftime('%H:%M', time.localtime(p[0]))} {data['channels'][p[2]]['name']} : {title}")
    if not soon or not core.notify(cfg, "Bientôt à la télé", "\n".join(soon[:8])):
        return 0
    with file_lock:
        latest = favorites()
        latest["notified"] = {k: t for k, t in fav["notified"].items() if now - t < 3 * 86400}
        core._save("tvfav.json", latest)
    return len(soon)
