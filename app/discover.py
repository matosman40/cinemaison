"""Découvrir : titres inclus dans les abonnements, avec la note IMDb."""
import datetime
import gzip
import io
import os
import sqlite3
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import core

# fichier officiel d'IMDb, réservé à un usage personnel et non commercial
IMDB_URL = os.environ.get("IMDB_URL", "https://datasets.imdbws.com/title.ratings.tsv.gz")
PAGE = 20
POOL_PAGES = 5          # le tri par note IMDb porte sur les 100 titres les mieux notés chez TMDB
_db_lock = threading.Lock()
_ids = {}               # (type, id TMDB) -> (id IMDb, id TVDB)
_owned = {}


def db_path():
    return os.path.join(core.DATA_DIR, "imdb.sqlite")


def refresh_ratings():
    with _db_lock:
        if os.path.exists(db_path()) and time.time() - os.path.getmtime(db_path()) < 7 * 86400:
            return
        os.makedirs(core.DATA_DIR, exist_ok=True)
        tmp = db_path() + ".tmp"
        if os.path.exists(tmp):
            os.remove(tmp)
        con = sqlite3.connect(tmp)
        try:
            con.execute("CREATE TABLE r (id TEXT PRIMARY KEY, rating REAL, votes INTEGER)")
            with urllib.request.urlopen(IMDB_URL, timeout=120) as resp:
                lines = io.TextIOWrapper(gzip.GzipFile(fileobj=resp), encoding="utf-8")
                next(lines)
                rows = (line.rstrip("\n").split("\t") for line in lines)
                con.executemany("INSERT OR REPLACE INTO r VALUES (?,?,?)",
                                (r for r in rows if len(r) == 3 and int(r[2]) >= 50))
            con.commit()
        finally:
            con.close()
        os.replace(tmp, db_path())


def ratings(imdb_ids):
    """Notes connues ; dictionnaire vide si le fichier IMDb n'a pas pu être obtenu."""
    try:
        if os.path.exists(db_path()):
            threading.Thread(target=_quiet_refresh, daemon=True).start()
        else:
            refresh_ratings()
    except (OSError, EOFError, ValueError, sqlite3.Error) as e:
        core.log(f"Notes IMDb indisponibles : {e}")
    if not os.path.exists(db_path()) or not imdb_ids:
        return {}
    con = sqlite3.connect(db_path())
    try:
        marks = ",".join("?" * len(imdb_ids))
        return {i: (r, v) for i, r, v in
                con.execute(f"SELECT id, rating, votes FROM r WHERE id IN ({marks})", imdb_ids)}
    finally:
        con.close()


def _quiet_refresh():
    try:
        refresh_ratings()
    except Exception as e:                    # l'ancien fichier reste utilisable
        print("IMDb :", e, flush=True)


def external_ids(cfg, kind, tmdb_id):
    if (kind, tmdb_id) not in _ids:
        try:
            data = core.tmdb(cfg, f"/{kind}/{tmdb_id}/external_ids")
        except RuntimeError:
            return (None, None)
        _ids[(kind, tmdb_id)] = (data.get("imdb_id"), data.get("tvdb_id"))
    return _ids[(kind, tmdb_id)]


def owned(cfg, kind):
    """Identifiants des titres présents dans Radarr (TMDB) ou Sonarr (TMDB et TVDB)."""
    app = "radarr" if kind == "movie" else "sonarr"
    key = (app, cfg[app + "_url"])
    hit = _owned.get(key)
    if hit and time.time() - hit[0] < 300:
        return hit[1]
    found = set()
    if cfg[app + "_url"]:
        try:
            for x in core.arr_client(app).call("GET", "movie" if app == "radarr" else "series"):
                if x.get("hasFile") or x.get("statistics", {}).get("episodeFileCount"):
                    found.add(("tmdb", x.get("tmdbId")))
                    if app == "sonarr":
                        found.add(("tvdb", x.get("tvdbId")))
        except RuntimeError:
            return found
    _owned[key] = (time.time(), found)
    return found


def genres(kind):
    cfg = core.config()
    if kind not in ("movie", "tv") or not cfg["tmdb_key"]:
        return []
    return core.tmdb(cfg, f"/genre/{kind}/list", language="fr-FR").get("genres", [])


def discover(q):
    cfg = core.config()
    if not cfg["tmdb_key"]:
        raise RuntimeError("Saisis la clé TMDB dans les réglages.")
    kind = "tv" if q.get("type") == "tv" else "movie"
    sort = q.get("sort") if q.get("sort") in ("imdb", "date", "popular") else "imdb"
    page = max(1, int(q.get("page") or 1))
    providers = [int(p) for p in q.get("providers", "").split(",") if p] or cfg["providers"]
    if not providers:
        raise RuntimeError("Active au moins un abonnement dans les réglages.")

    date_field = "primary_release_date" if kind == "movie" else "first_air_date"
    params = {"watch_region": cfg["region"], "with_watch_providers": "|".join(map(str, providers)),
              "with_watch_monetization_types": "flatrate", "language": "fr-FR", "include_adult": "false",
              "sort_by": {"imdb": "vote_average.desc", "date": date_field + ".desc",
                          "popular": "popularity.desc"}[sort]}
    if sort == "imdb":
        params["vote_count.gte"] = 200
    if sort == "date":
        params[date_field + ".lte"] = datetime.date.today().isoformat()
    if q.get("year"):
        params[date_field + ".gte"] = f"{int(q['year'])}-01-01"
    if q.get("genre"):
        params["with_genres"] = int(q["genre"])

    def fetch(number):
        return core.tmdb(cfg, f"/discover/{kind}", page=number, **params)

    if sort == "imdb":
        first = fetch(1)
        results = list(first.get("results", []))
        for number in range(2, min(POOL_PAGES, first.get("total_pages", 1)) + 1):
            results += fetch(number).get("results", [])
    else:
        data = fetch(page)
        results, total_pages = data.get("results", []), data.get("total_pages", 1)

    with ThreadPoolExecutor(8) as pool:
        ids = list(pool.map(lambda r: external_ids(cfg, kind, r["id"]), results))
    notes = ratings([i for i, _ in ids if i])
    have = owned(cfg, kind)
    minimum = float(q.get("min") or 0)

    out = []
    for r, (imdb_id, tvdb_id) in zip(results, ids):
        rating, votes = notes.get(imdb_id, (None, 0))
        mine = ("tmdb", r["id"]) in have or bool(tvdb_id) and ("tvdb", tvdb_id) in have
        if (minimum and (rating or 0) < minimum) or (mine and q.get("hide") == "1"):
            continue
        poster = r.get("poster_path")
        out.append({"type": kind, "id": r["id"], "title": r.get("title") or r.get("name", ""),
                    "date": r.get("release_date") or r.get("first_air_date") or "",
                    "year": (r.get("release_date") or r.get("first_air_date") or "")[:4],
                    "summary": r.get("overview", ""), "imdb": rating, "votes": votes, "owned": mine,
                    "poster": "https://image.tmdb.org/t/p/w185" + poster if poster else ""})
    if sort == "imdb":
        out.sort(key=lambda x: (x["imdb"] or 0, x["votes"]), reverse=True)
        more = len(out) > page * PAGE
        out = out[(page - 1) * PAGE:page * PAGE]
    else:
        more = page < min(total_pages, 500)
    return {"items": out, "more": more, "rated": bool(notes) or not results}
