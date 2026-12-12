"""« Pour moi » : ce qui est déjà vu (Plex, Trakt, à la main) et des propositions pour le reste."""
import datetime
import random
import threading
import time

import core
import discover
import trakt

file_lock = threading.Lock()
_plex = [0, None]
_cache = {}


def store():
    return {"movie": {}, "tv": {}, "hidden": {}, "season": {}, **core._load("seen.json", {})}


def plex_seen(cfg):
    """({tmdb: date}, {tmdb: date}, films du serveur pas encore vus, erreur). Cache de 10 minutes."""
    if time.time() - _plex[0] < 600 and _plex[1]:
        return _plex[1]
    movies, shows, unseen, seasons = {}, {}, [], {}
    plex = core.Plex(cfg)
    for section in plex.call("/library/sections").get("Directory", []):
        if int(section["key"]) in cfg["skip_libraries"] or section["type"] not in ("movie", "show"):
            continue
        movie = section["type"] == "movie"
        keys = {}                       # numéro Plex de la série -> id TMDB
        for m in plex.paged(f"/library/sections/{section['key']}/all", type=1 if movie else 2, includeGuids=1):
            tmdb_id = core.guid(m, "tmdb")
            if tmdb_id and not movie:
                keys[str(m.get("ratingKey"))] = str(tmdb_id)
            # un film seulement commencé n'est pas « vu », mais n'est plus « jamais lancé »
            if m.get("viewCount") if movie else m.get("viewedLeafCount"):
                if tmdb_id:
                    (movies if movie else shows)[str(tmdb_id)] = m.get("lastViewedAt", 0)
            elif movie and not m.get("viewOffset"):
                unseen.append(m)
        if not movie:
            seasons.update(seasons_seen(plex, section["key"], keys))
    _plex[:] = time.time(), (movies, shows, unseen, seasons)
    return _plex[1]


def seasons_seen(plex, section, keys):
    """{id TMDB: dernière saison dont au moins un épisode a été vu}."""
    found = {}
    try:
        for season in plex.paged(f"/library/sections/{section}/all", type=3):
            tmdb_id = keys.get(str(season.get("parentRatingKey")))
            number = season.get("index")
            if tmdb_id and number and season.get("viewedLeafCount"):
                found[tmdb_id] = max(found.get(tmdb_id, 0), int(number))
    except RuntimeError as e:
        core.log(f"Saisons Plex illisibles : {e}")
    return found


def forget():
    """Après une suppression ou un changement de réglage, Plex est relu."""
    _plex[0] = 0


def remember(movies, shows, seasons=None):
    """La mémoire ne fait que grandir : un film vu puis supprimé du serveur reste « vu »."""
    with file_lock:
        data = store()
        before = (len(data["movie"]), len(data["tv"]), sum(data["movie"].values()) + sum(data["tv"].values()))
        for kind, found in (("movie", movies), ("tv", shows)):
            for key, when in found.items():
                data[kind][key] = max(data[kind].get(key, 0), when or 0)
        higher = {k: v for k, v in (seasons or {}).items() if v > data["season"].get(k, 0)}
        data["season"].update(higher)
        if higher or before != (len(data["movie"]), len(data["tv"]), sum(data["movie"].values()) + sum(data["tv"].values())):
            core._save("seen.json", data)
        return data


def everything(cfg):
    """Toutes les sources réunies. Une source en panne n'efface pas ce qui est déjà connu."""
    movies, shows, unseen, seasons, error = {}, {}, [], {}, ""
    if cfg["plex_url"] and cfg["plex_token"]:
        try:
            movies, shows, unseen, seasons = plex_seen(cfg)
        except RuntimeError as e:
            error = str(e)
    remember(movies, shows, seasons)
    state = trakt.data()
    data = remember(state["movies"], state["shows"])
    return data, unseen, error


def mark(kind, tmdb_id, on):
    """« Déjà vu, ne plus proposer » depuis une fiche."""
    if kind not in ("movie", "tv"):
        raise RuntimeError("Type inconnu.")
    key = f"{kind}:{int(tmdb_id)}"
    with file_lock:
        data = store()
        if on:
            data["hidden"][key] = time.time()
        else:
            data["hidden"].pop(key, None)
        core._save("seen.json", data)
    import history                          # l'historique doit montrer le changement tout de suite
    history.forget()
    return {"ok": True}


def is_seen(data, kind, tmdb_id):
    return str(tmdb_id) in data[kind] or f"{kind}:{tmdb_id}" in data["hidden"]


def server_picks(cfg, unseen, data, limit=20):
    """Films du serveur jamais commencés, les mieux notés d'abord."""
    unseen = [m for m in unseen if core.guid(m, "tmdb") and not is_seen(data, "movie", core.guid(m, "tmdb"))]
    notes = discover.ratings([i for i in (core.guid(m, "imdb") for m in unseen) if i])
    cards = []
    for m in unseen:
        rating = notes.get(core.guid(m, "imdb"), (None, 0))[0]
        cards.append({"type": "movie", "id": core.guid(m, "tmdb"), "title": m.get("title", "?"),
                      "date": m.get("originallyAvailableAt", ""), "year": str(m.get("year") or ""),
                      "summary": m.get("summary", ""), "imdb": rating,
                      "tmdb": None if rating else m.get("audienceRating"), "owned": True,
                      "thumb": m.get("thumb", ""), "poster": "", "backdrop": ""})
    cards.sort(key=lambda c: c["imdb"] or c["tmdb"] or 0, reverse=True)
    return list({c["id"]: c for c in cards}.values())[:limit]     # un même film peut être en double


def suggestions():
    cfg = core.config()
    if not cfg["tmdb_key"]:
        raise RuntimeError("Saisis la clé TMDB dans les réglages.")
    data, unseen, error = everything(cfg)
    key = (cfg["region"], tuple(cfg["providers"]), cfg["tmdb_key"], datetime.date.today().isoformat(),
           len(data["movie"]), len(data["tv"]), len(data["hidden"]))
    rows = _cache.get(key)
    if rows is None:
        rows = []
        for kind, title_of in (("movie", "title"), ("tv", "name")):
            recent = sorted(data[kind], key=data[kind].get, reverse=True)[:3]
            for tmdb_id in recent:                       # « parce que tu as vu… »
                try:
                    about = core.tmdb(cfg, f"/{kind}/{int(tmdb_id)}", language="fr-FR")
                    found = core.tmdb(cfg, f"/{kind}/{int(tmdb_id)}/recommendations", language="fr-FR")
                except RuntimeError:
                    continue
                if about.get(title_of):
                    rows.append((f"Parce que tu as vu {about[title_of]}", kind, found.get("results", [])))
        if cfg["providers"]:
            common = {"language": "fr-FR", "include_adult": "false", "watch_region": cfg["region"],
                      "with_watch_providers": "|".join(map(str, cfg["providers"])),
                      "with_watch_monetization_types": "flatrate", "sort_by": "vote_average.desc"}
            for kind, title, votes in (("movie", "Les mieux notés de tes abonnements", 500),
                                       ("tv", "Séries à commencer", 200)):
                results = []
                try:
                    for page in (1, 2, 3):
                        results += core.tmdb(cfg, f"/discover/{kind}", page=page, **common,
                                             **{"vote_count.gte": votes}).get("results", [])
                except RuntimeError as e:        # le reste de la page s'affiche quand même
                    error = error or str(e)
                rows.append((title, kind, results))
        if not error:
            _cache.clear()
            _cache[key] = rows

    server = server_picks(cfg, unseen, data)
    out = [{"title": "Sur ton serveur, pas encore vus", "items": server}] if server else []
    shown = {("movie", c["id"]) for c in server}      # chaque titre n'est proposé qu'une fois
    for title, kind, results in rows:
        fresh = {r["id"]: r for r in results
                 if not is_seen(data, kind, r["id"]) and (kind, r["id"]) not in shown}
        fresh = list(fresh.values())[:15]
        if not fresh:
            continue
        shown.update((kind, r["id"]) for r in fresh)
        out.append({"title": title, "items": discover.present(cfg, kind, fresh)[0]})
    pool = [c for row in out for c in row["items"]]
    good = [c for c in pool if (c["imdb"] or c["tmdb"] or 0) >= 7] or pool
    return {"rows": out, "pick": random.choice(good) if good else None, "error": error,
            "seen": {"movies": len(data["movie"]), "shows": len(data["tv"])}}


def flag(cards):
    """Ajoute « vu » aux fiches (accueil, découverte, recherche)."""
    data = store()
    return [{**c, "seen": bool(c["id"]) and is_seen(data, c["type"], c["id"])} for c in cards]
