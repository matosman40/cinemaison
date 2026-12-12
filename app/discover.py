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

import categories
import core
import purchases

# fichier officiel d'IMDb, réservé à un usage personnel et non commercial
IMDB_URL = os.environ.get("IMDB_URL", "https://datasets.imdbws.com/title.ratings.tsv.gz")
PAGE = 20
POOL_PAGES = 5          # le tri par note IMDb porte sur les 100 titres les mieux notés chez TMDB
_db_lock = threading.Lock()
_ids = {}               # (type, id TMDB) -> (id IMDb, id TVDB)
_owned = {}
_releases = {}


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


DRAMA_LANGUAGES = {"ko": "ko", "ja": "ja", "zh": "zh|cn", "th": "th", "asie": "ko|ja|zh|cn|th|id"}


def discover(q):
    cfg = core.config()
    if not cfg["tmdb_key"]:
        raise RuntimeError("Saisis la clé TMDB dans les réglages.")
    kind = "tv" if q.get("type") == "tv" else "movie"
    sort = q.get("sort") if q.get("sort") in ("imdb", "date", "popular") else "imdb"
    page = max(1, int(q.get("page") or 1))
    spec = categories.get(q.get("cat")) if q.get("cat") else None
    category = categories.params(spec, kind) if spec else {}
    if category is None:                     # aucun des genres choisis n'existe pour ce type
        return {"items": [], "more": False, "rated": True}
    if q.get("cat") == "dramas" and q.get("lang") in DRAMA_LANGUAGES:
        category["with_original_language"] = DRAMA_LANGUAGES[q["lang"]]
    if spec and spec["min"] and not q.get("min"):
        q = {**q, "min": str(spec["min"])}
    everywhere = bool(spec) and q.get("all") == "1"
    providers = [int(p) for p in q.get("providers", "").split(",") if p] or cfg["providers"]
    if not providers and not everywhere:
        raise RuntimeError("Active au moins un abonnement dans les réglages.")

    date_field = "primary_release_date" if kind == "movie" else "first_air_date"
    params = {"language": "fr-FR", "include_adult": "false",
              "sort_by": {"imdb": "vote_average.desc", "date": date_field + ".desc",
                          "popular": "popularity.desc"}[sort]}
    if not everywhere:
        params.update(watch_region=cfg["region"], with_watch_providers="|".join(map(str, providers)),
                      with_watch_monetization_types="flatrate")
    params.update(category)
    if q.get("age") in ("U", "10") and "certification.lte" in params:
        params["certification.lte"] = q["age"]
    if q.get("maxrun") and kind == "movie":
        params["with_runtime.lte"] = int(q["maxrun"])
        params["with_runtime.gte"] = 40
    if sort == "imdb":
        params["vote_count.gte"] = 50 if spec else 200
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

    cards, rated = present(cfg, kind, results)
    minimum = float(q.get("min") or 0)
    out = [c for c in cards if not (minimum and (c["imdb"] or 0) < minimum)
           and not (c["owned"] and q.get("hide") == "1")]
    import foryou                      # foryou s'appuie sur ce module
    out = foryou.flag(out)
    if q.get("unseen") == "1":
        out = [c for c in out if not c["seen"]]
    if sort == "imdb":
        out.sort(key=lambda x: (x["imdb"] or 0, x["votes"]), reverse=True)
        more = len(out) > page * PAGE
        out = out[(page - 1) * PAGE:page * PAGE]
    else:
        more = page < min(total_pages, 500)
    return {"items": out, "more": more, "rated": rated}


def present(cfg, kind, results):
    """Fiches courtes : note IMDb (à défaut TMDB), affiche, présence sur le serveur."""
    with ThreadPoolExecutor(8) as pool:
        ids = list(pool.map(lambda r: external_ids(cfg, kind, r["id"]), results))
    notes = ratings([i for i, _ in ids if i])
    have = owned(cfg, kind)
    bought = purchases.ids(kind)
    image = "https://image.tmdb.org/t/p/"
    cards = []
    for r, (imdb_id, tvdb_id) in zip(results, ids):
        rating, votes = notes.get(imdb_id, (None, 0))
        date = r.get("release_date") or r.get("first_air_date") or ""
        cards.append({
            "type": kind, "id": r["id"], "title": r.get("title") or r.get("name", ""),
            "date": date, "year": date[:4], "summary": r.get("overview", ""),
            "imdb": rating, "votes": votes,
            "bought": r["id"] in bought,
            "tmdb": r.get("vote_average") if r.get("vote_count", 0) >= 10 else None,
            "owned": ("tmdb", r["id"]) in have or bool(tvdb_id) and ("tvdb", tvdb_id) in have,
            "poster": image + "w342" + r["poster_path"] if r.get("poster_path") else "",
            "backdrop": image + "w780" + r["backdrop_path"] if r.get("backdrop_path") else ""})
    return cards, bool(notes) or not results


def search(query):
    """Titre ou acteur : mêmes fiches (notes, présence sur le serveur, « vu ») qu'ailleurs."""
    import foryou
    cfg = core.config()
    found = core.search(query)
    cards = {}
    for kind in ("movie", "tv"):
        same = [r for r in found if r["media_type"] == kind]
        cards.update(((kind, c["id"]), c) for c in present(cfg, kind, same)[0])
    return foryou.flag([cards[(r["media_type"], r["id"])] for r in found])


# applications de replay et de vidéo à la demande, telles que TMDB (JustWatch) les nomme en France
REPLAY = ("canal", "france tv", "france.tv", "tf1", "m6", "arte", "netflix", "apple tv", "paramount", "hbo max",
          "max", "prime video", "disney", "ocs", "rmc")


def offers(cfg, kind, tmdb_id):
    """Plateformes d'un titre : incluses dans l'abonnement, gratuites, autres."""
    try:
        data = core.tmdb(cfg, f"/{kind}/{tmdb_id}/watch/providers").get("results", {}).get(cfg["region"], {})
    except RuntimeError:
        return None
    flat = data.get("flatrate", [])
    return {"included": sorted({p["provider_name"] for p in flat if p["provider_id"] in cfg["providers"]}),
            "free": sorted({p["provider_name"] for g in ("free", "ads") for p in data.get(g, [])}),
            "other": sorted({p["provider_name"] for p in flat if p["provider_id"] not in cfg["providers"]})}


def find(query):
    """Recherche « où regarder » : chaque résultat avec ses plateformes."""
    cfg = core.config()
    if len(query.strip()) < 2 or not cfg["tmdb_key"]:
        return {"items": []}
    cards = search(query)[:12]
    with ThreadPoolExecutor(8) as pool:
        where = list(pool.map(lambda c: offers(cfg, c["type"], c["id"]), cards))
    return {"items": [{**c, "offers": o} for c, o in zip(cards, where)]}


def replay_platforms():
    cfg = core.config()
    if not cfg["tmdb_key"]:
        raise RuntimeError("Saisis la clé TMDB dans les réglages.")
    out = []
    for p in core.provider_list(cfg):
        name = p["name"].lower()
        if "channel" not in name and any(name == w or name.startswith((w + " ", w + "+", w + ".")) for w in REPLAY):
            out.append({"id": p["id"], "name": p["name"], "logo": p.get("logo", ""), "mine": p["id"] in cfg["providers"]})
    return {"platforms": sorted(out, key=lambda p: (not p["mine"], p["name"].lower()))}


def replay(q):
    """Films ou séries disponibles sur une application, les plus populaires d'abord."""
    cfg = core.config()
    if not cfg["tmdb_key"]:
        raise RuntimeError("Saisis la clé TMDB dans les réglages.")
    kind = "tv" if q.get("type") == "tv" else "movie"
    page = max(1, min(25, int(q.get("page", 1))))
    data = core.tmdb(cfg, f"/discover/{kind}", language="fr-FR", include_adult="false", sort_by="popularity.desc",
                     watch_region=cfg["region"], with_watch_providers=str(int(q.get("platform", 0))),
                     with_watch_monetization_types="flatrate|free|ads", page=page)
    import foryou
    return {"items": foryou.flag(present(cfg, kind, data.get("results", []))[0]),
            "page": page, "more": page < min(25, data.get("total_pages", 1))}


def releases(q):
    """Films et séries : tendances, cinéma, VOD, plateformes ou mes abonnements."""
    cfg = core.config()
    if not cfg["tmdb_key"]:
        raise RuntimeError("Saisis la clé TMDB dans les réglages.")
    period = "day" if q.get("period") == "day" else "week"
    sources = ("tendances", "cinema", "vod", "plateformes", "abos")
    source = q.get("source") if q.get("source") in sources else "tendances"
    today = datetime.date.today()
    start = (today - datetime.timedelta(0 if period == "day" else 6)).isoformat()
    end = today.isoformat()
    key = (start, end, source, cfg["region"], tuple(cfg["providers"]), cfg["tmdb_key"])
    hit = _releases.get(key)
    if hit and time.time() - hit[0] < 1800:
        return flagged(hit[1])

    common = {"language": "fr-FR", "include_adult": "false", "sort_by": "popularity.desc"}
    movie = {**common, "region": cfg["region"], "release_date.gte": start, "release_date.lte": end}
    show = {**common, "timezone": "Europe/Paris", "air_date.gte": start, "air_date.lte": end}
    if source == "tendances":
        films = core.tmdb(cfg, f"/trending/movie/{period}", language="fr-FR")
        series = core.tmdb(cfg, f"/trending/tv/{period}", language="fr-FR")
    else:
        if source == "cinema":
            movie["with_release_type"] = "2|3"
            show = {**common, "first_air_date.gte": start, "first_air_date.lte": end}
        elif source == "vod":
            movie["with_release_type"] = "4"
            show.update(watch_region=cfg["region"], with_watch_monetization_types="rent|buy")
        else:
            streaming = {"watch_region": cfg["region"], "with_watch_monetization_types": "flatrate"}
            if source == "abos":
                if not cfg["providers"]:
                    raise RuntimeError("Active au moins un abonnement dans les réglages.")
                streaming["with_watch_providers"] = "|".join(map(str, cfg["providers"]))
            movie.update(streaming)
            show.update(streaming)
        films = core.tmdb(cfg, "/discover/movie", **movie)
        series = core.tmdb(cfg, "/discover/tv", **show)
    films, rated = present(cfg, "movie", films.get("results", []))
    series = present(cfg, "tv", series.get("results", []))[0]
    out = {"movies": films, "series": series, "rated": rated, "start": start, "end": end}
    _releases[key] = (time.time(), out)
    return flagged(out)


GEM_DAYS = (7, 30, 90, 180)


def gems(q):
    """Films sortis récemment (cinéma, VOD, plateformes) et très bien notés, pas encore vus."""
    cfg = core.config()
    if not cfg["tmdb_key"]:
        raise RuntimeError("Saisis la clé TMDB dans les réglages.")
    asked = int(q.get("days") or 30)
    days = asked if asked in GEM_DAYS else 30
    minimum = min(9.0, max(5.0, float(q.get("min") or 7)))
    today = datetime.date.today()
    params = {"language": "fr-FR", "include_adult": "false", "region": cfg["region"],
              "with_release_type": "2|3|4|6",                        # cinéma, VOD, télévision
              "release_date.gte": str(today - datetime.timedelta(days)), "release_date.lte": str(today),
              "primary_release_date.gte": str(today - datetime.timedelta(days + 365)),   # pas les reprises
              "without_genres": "99,10402"}                           # ni documentaires ni concerts
    found = {}
    # les plus suivis, puis les mieux notés chez TMDB : la note IMDb tranche ensuite
    for sort, pages, votes in (("popularity.desc", 4, 0), ("vote_average.desc", 2, 40)):
        for number in range(1, pages + 1):
            data = core.tmdb(cfg, "/discover/movie", page=number, sort_by=sort,
                             **params, **({"vote_count.gte": votes} if votes else {}))
            found.update({x["id"]: x for x in data.get("results", [])})
            if number >= data.get("total_pages", 1):
                break
    cards, rated = present(cfg, "movie", list(found.values()))
    enough = 100 if days == 7 else 500                                # quelques votes ne font pas une note
    if rated:
        good = [c for c in cards if (c["imdb"] or 0) >= minimum and c["votes"] >= enough]
    else:                                                             # fichier IMDb indisponible
        good = [c for c in cards if (c["tmdb"] or 0) >= minimum]
    import foryou                      # foryou s'appuie sur ce module
    good = [c for c in foryou.flag(good) if not c["seen"]]
    good.sort(key=lambda c: (c["imdb"] or c["tmdb"] or 0, c["votes"]), reverse=True)
    good = good[:40]
    with ThreadPoolExecutor(8) as pool:
        where = list(pool.map(lambda c: offers(cfg, "movie", c["id"]), good))
    return {"items": [{**c, "sub": gem_place(c, o)} for c, o in zip(good, where)], "rated": rated}


def gem_place(card, offer):
    """Où le voir, en quelques mots."""
    if card["owned"]:
        return "Sur ton serveur"
    if card["bought"]:
        return "Acheté sur Apple TV"
    if offer and offer["included"]:
        return "Inclus : " + offer["included"][0]
    if offer and offer["free"]:
        return "Gratuit : " + offer["free"][0]
    if offer and offer["other"]:
        return "Sur " + offer["other"][0]
    return "Cinéma ou achat"


def flagged(out):
    import foryou                      # foryou s'appuie sur ce module
    return {**out, "movies": foryou.flag(out["movies"]), "series": foryou.flag(out["series"])}
