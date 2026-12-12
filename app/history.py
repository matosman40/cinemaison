"""« Vus » : l'historique de tout ce qui a été regardé, conservé même après suppression."""
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import core
import discover
import foryou
import tv

LOOKUPS = 150             # fiches TMDB complétées par passage, le reste au suivant
file_lock = threading.Lock()
_last = [0, None, ""]


def forget():
    _last[0] = 0


def from_plex(cfg):
    """(lectures, numéros Plex encore présents). Une lecture = dictionnaire simple."""
    plex = core.Plex(cfg)
    views, known = [], {}          # numéro Plex -> (type, id TMDB, titre, année, vignette)
    for section in plex.call("/library/sections").get("Directory", []):
        if int(section["key"]) in cfg["skip_libraries"] or section["type"] not in ("movie", "show"):
            continue
        movie = section["type"] == "movie"
        for m in plex.paged(f"/library/sections/{section['key']}/all", type=1 if movie else 2, includeGuids=1):
            kind = "movie" if movie else "tv"
            item = {"kind": kind, "tmdb": core.guid(m, "tmdb"), "title": m.get("title", "?"),
                    "year": str(m.get("year") or ""), "thumb": m.get("thumb", "")}
            known[str(m.get("ratingKey"))] = item
            if m.get("viewCount") if movie else m.get("viewedLeafCount"):
                views.append({**item, "when": m.get("lastViewedAt", 0),
                              "plays": m.get("viewCount", 0) if movie else 0,
                              "leaves": 0 if movie else m.get("viewedLeafCount", 0)})
    plays = {}
    for account in cfg["accounts"] or [1]:          # 1 = le propriétaire du serveur
        for h in plex.paged("/status/sessions/history/all", accountID=account):
            kind = h.get("type")
            if kind == "track":                     # la musique n'a pas sa place ici
                continue
            episode = kind == "episode"
            number = str(h.get("grandparentRatingKey") or str(h.get("grandparentKey", "")).rsplit("/", 1)[-1]) \
                if episode else str(h.get("ratingKey", ""))
            title = h.get("grandparentTitle") if episode else h.get("title")
            if number not in known and not title:      # lecture sans titre : rien à montrer
                continue
            item = known.get(number) or {
                "kind": "tv" if episode else "movie" if kind == "movie" else "other", "tmdb": None,
                "title": title, "year": "" if episode else str(h.get("originallyAvailableAt", ""))[:4],
                "thumb": ""}
            found = plays.setdefault((item["kind"], number or item["title"]),
                                     {**item, "when": 0, "plays": 0, "leaves": 0, "episodes": set()})
            found["when"] = max(found["when"], h.get("viewedAt", 0))
            found["plays"] += 1
            if episode:
                found["episodes"].add(f"{h.get('parentIndex', 0)}.{h.get('index', 0)}")
    return views + list(plays.values()), known


def merge(data, view, names):
    """Ajoute une lecture à l'historique sans créer de doublon pour un même titre."""
    name = (view["kind"], tv.plain(view["title"]))
    key = f"{view['kind']}:{view['tmdb']}" if view.get("tmdb") else names.get(name) or f"{name[0]}:{name[1]}|{view['year']}"
    if view.get("tmdb") and key not in data:
        old = names.get(name)
        if old and not data[old].get("tmdb"):       # la fiche sans identifiant est complétée
            data[key] = data.pop(old)
    entry = data.setdefault(key, {"kind": view["kind"], "tmdb": None, "title": view["title"], "year": "",
                                  "when": 0, "plays": 0, "episodes": [], "leaves": 0, "thumb": "", "poster": ""})
    for field in ("tmdb", "year", "thumb"):
        entry[field] = view.get(field) or entry[field]
    for field in ("when", "plays", "leaves"):
        entry[field] = max(entry[field], view.get(field) or 0)
    entry["episodes"] = sorted(set(entry["episodes"]) | view.get("episodes", set()))
    names[name] = key


def complete(cfg, data, present):
    """Titres et affiches manquants (Trakt, « déjà vu » à la main, fichiers supprimés)."""
    seen = foryou.store()
    wanted = {f"{kind}:{i}": when for kind in ("movie", "tv") for i, when in seen[kind].items()}
    for key, when in seen["hidden"].items():
        wanted.setdefault(key, when)
    todo = [k for k in wanted if k not in data]
    todo += [k for k, e in data.items() if e["tmdb"] and not e["poster"] and k not in present]
    if not cfg["tmdb_key"]:
        return

    def one(key):
        kind, tmdb_id = key.split(":")
        try:
            return key, core.tmdb(cfg, f"/{kind}/{int(tmdb_id)}", language="fr-FR")
        except (RuntimeError, ValueError):
            return key, None

    with ThreadPoolExecutor(8) as pool:
        for key, info in pool.map(one, list(dict.fromkeys(todo))[:LOOKUPS]):
            if not info or not (info.get("title") or info.get("name")):
                continue
            kind, tmdb_id = key.split(":")
            title = tv.plain(info.get("title") or info.get("name"))
            for old, e in list(data.items()):       # même titre lu dans Plex sans identifiant
                if key not in data and not e["tmdb"] and e["kind"] == kind and tv.plain(e["title"]) == title:
                    data[key] = data.pop(old)
                    data[key]["tmdb"] = int(tmdb_id)
            entry = data.setdefault(key, {"kind": kind, "tmdb": int(tmdb_id), "title": "", "year": "",
                                          "when": wanted.get(key, 0), "plays": 0, "episodes": [], "leaves": 0,
                                          "thumb": "", "poster": ""})
            entry["title"] = entry["title"] or info.get("title") or info.get("name")
            entry["year"] = entry["year"] or (info.get("release_date") or info.get("first_air_date") or "")[:4]
            if info.get("poster_path"):
                entry["poster"] = "https://image.tmdb.org/t/p/w342" + info["poster_path"]


def listing():
    cfg = core.config()
    with file_lock:
        if _last[1] is None or time.time() - _last[0] > 600:
            data, present, error = core._load("watched.json", {}), set(), ""
            names = {(e["kind"], tv.plain(e["title"])): k for k, e in data.items()}
            try:
                foryou.everything(cfg)              # Plex et Trakt à jour dans la mémoire « vu »
                if cfg["plex_url"] and cfg["plex_token"]:
                    views, known = from_plex(cfg)
                    for view in sorted(views, key=lambda v: not v["tmdb"]):
                        merge(data, view, names)
                    on_server = {(i["kind"], i["tmdb"]) for i in known.values()}
                    present = {k for k, e in data.items() if (e["kind"], e["tmdb"]) in on_server}
            except RuntimeError as e:
                error = str(e)
            complete(cfg, data, present)
            core._save("watched.json", data)
            items = []
            for key, e in data.items():
                here = key in present
                items.append({"type": e["kind"], "id": e["tmdb"], "title": e["title"], "year": e["year"],
                              "when": e["when"], "plays": e["plays"], "owned": here,
                              "episodes": max(len(e["episodes"]), e["leaves"]),
                              "thumb": e["thumb"] if here else "", "poster": e["poster"]})
            items.sort(key=lambda i: (-i["when"], i["title"]))
            _last[:] = time.time(), items, error
        return {"items": _last[1], "error": _last[2]}


# ---------- derniers ajouts ----------

def recent(limit=30):
    """Films et séries arrivés le plus récemment dans Plex (une série une seule fois)."""
    cfg = core.config()
    if not (cfg["plex_url"] and cfg["plex_token"]):
        return {"movies": [], "shows": []}
    plex = core.Plex(cfg)
    movies, shows = [], []

    def latest(section, kind, count):
        return plex.call(f"/library/sections/{section}/all", type=kind, sort="addedAt:desc", includeGuids=1,
                         **{"X-Plex-Container-Start": 0, "X-Plex-Container-Size": count}).get("Metadata", [])

    for section in plex.call("/library/sections").get("Directory", []):
        if int(section["key"]) in cfg["skip_libraries"]:
            continue
        if section["type"] == "movie":
            movies += latest(section["key"], 1, limit)
        elif section["type"] == "show":
            series = {str(s.get("ratingKey")): s
                      for s in plex.paged(f"/library/sections/{section['key']}/all", type=2, includeGuids=1)}
            found = {}
            for e in latest(section["key"], 4, 300):      # les épisodes, pour dater les nouveautés
                key = str(e.get("grandparentRatingKey", ""))
                if key not in series:
                    continue
                entry = found.setdefault(key, {"show": series[key], "episode": e, "count": 0, "added": 0})
                entry["count"] += 1
                if e.get("addedAt", 0) > entry["added"]:
                    entry.update(added=e.get("addedAt", 0), episode=e)
            shows += found.values()
    movies = sorted(movies, key=lambda m: m.get("addedAt", 0), reverse=True)[:limit]
    shows = sorted(shows, key=lambda s: s["added"], reverse=True)[:limit]
    notes = discover.ratings([i for i in (core.guid(m, "imdb") for m in movies) if i])

    def card(kind, m, added, sub=""):
        return {"type": kind, "id": core.guid(m, "tmdb"), "title": m.get("title", "?"), "sub": sub,
                "year": str(m.get("year") or ""), "date": m.get("originallyAvailableAt", ""),
                "summary": m.get("summary", ""), "added": added, "thumb": m.get("thumb", ""),
                "poster": "", "backdrop": "", "owned": True,
                "imdb": notes.get(core.guid(m, "imdb"), (None, 0))[0] if kind == "movie" else None,
                "tmdb": None}

    out_shows = []
    for s in shows:
        e = s["episode"]
        sub = f"Saison {e.get('parentIndex', '?')}, épisode {e.get('index', '?')}"
        if s["count"] > 1:
            sub += f" (+{s['count'] - 1})"
        out_shows.append(card("tv", s["show"], s["added"], sub))
    return {"movies": foryou.flag([card("movie", m, m.get("addedAt", 0)) for m in movies]),
            "shows": foryou.flag(out_shows)}
