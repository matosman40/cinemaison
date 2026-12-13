"""Notes d'un titre hors IMDb : Rotten Tomatoes et Metacritic (OMDb), lien vers AlloCiné."""
import os
import threading
import time
import urllib.parse

import core
import discover

OMDB_URL = os.environ.get("OMDB_URL", "https://www.omdbapi.com/")
WIKIDATA_URL = os.environ.get("WIKIDATA_URL", "https://query.wikidata.org/sparql")
KEEP = 7 * 86400


def allocine_id(kind, imdb_id):
    """Identifiant AlloCiné référencé par Wikidata, pour ouvrir la bonne page."""
    prop = "P1265" if kind == "movie" else "P1267"
    query = f'SELECT ?a WHERE {{ ?x wdt:P345 "{imdb_id}" ; wdt:{prop} ?a }} LIMIT 1'
    data = core.request("GET", WIKIDATA_URL, {"User-Agent": "PlexNettoyeur (usage personnel)",
                                              "Accept": "application/sparql-results+json"},
                        params={"query": query, "format": "json"})
    rows = data["results"]["bindings"]
    value = rows[0]["a"]["value"] if rows else ""
    return value if value.isdigit() else ""


def omdb(cfg, imdb_id):
    data = core.request("GET", OMDB_URL, params={"i": imdb_id, "apikey": cfg["omdb_key"]}) or {}
    found = {r.get("Source"): r.get("Value", "") for r in data.get("Ratings", [])}
    return {"rt": found.get("Rotten Tomatoes", "").rstrip("%"), "meta": found.get("Metacritic", "").split("/")[0]}


def of(kind, tmdb_id, title):
    if kind not in ("movie", "tv"):
        raise RuntimeError("Type inconnu.")
    cfg = core.config()
    imdb_id = discover.external_ids(cfg, kind, int(tmdb_id))[0] if cfg["tmdb_key"] else None
    cache = core._load("ratings.json", {})
    key = f"{kind}:{int(tmdb_id)}"
    hit = cache.get(key)
    error = ""
    if not hit or time.time() - hit["t"] > KEEP or bool(cfg["omdb_key"]) != hit["omdb"]:
        hit = {"t": time.time(), "omdb": bool(cfg["omdb_key"]), "rt": "", "meta": "", "allocine": ""}
        complete = bool(imdb_id)
        if imdb_id:
            for read in ([lambda: omdb(cfg, imdb_id)] if cfg["omdb_key"] else []) + \
                        [lambda: {"allocine": allocine_id(kind, imdb_id)}]:
                try:
                    hit.update(read())
                except (RuntimeError, KeyError, TypeError, IndexError) as e:
                    complete = False          # un service en panne : on redemandera
                    if "omdbapi" in str(e):
                        error = "OMDb refuse la clé : active-la depuis l'e-mail reçu, ou vérifie le quota."
        if complete:
            with core.file_lock:
                cache = core._load("ratings.json", {})
                cache[key] = hit
                for old in list(cache)[:max(0, len(cache) - 2000)]:
                    del cache[old]
                core._save("ratings.json", cache)
    page = ("film/fichefilm_gen_cfilm=" if kind == "movie" else "series/ficheserie_gen_cserie=")
    link = (f"https://www.allocine.fr/{page}{hit['allocine']}.html" if hit["allocine"]
            else "https://www.allocine.fr/rechercher/?q=" + urllib.parse.quote(str(title)[:80]))
    return {"rt": hit["rt"], "meta": hit["meta"], "allocine": link, "has_key": bool(cfg["omdb_key"]), "error": error}


# notes Metacritic dans les listes : lues dans le cache, complétées peu à peu en arrière-plan
DAILY = 250                  # OMDb gratuit : 1000 demandes par jour, on en laisse pour les fiches
_queue, _tried = {}, set()
_day, _worker = [0, 0], threading.Lock()


def _fill():
    with _worker:
        while _queue:
            kind, number = next(iter(_queue))
            title = _queue.pop((kind, number))
            try:
                of(kind, number, title)
            except (RuntimeError, ValueError, KeyError, TypeError, OSError):
                pass                                        # la fiche redemandera
            time.sleep(0.2)


def attach(data):
    """Une copie de la liste, avec la note Metacritic des films et séries déjà connus."""
    cfg = core.config()
    if not cfg["omdb_key"] or not cfg["tmdb_key"]:
        return data
    cache = core._load("ratings.json", {})
    today = int(time.time() // 86400)
    if _day[0] != today:
        _day[:] = [today, 0]
        _tried.clear()

    def walk(x):
        if isinstance(x, list):
            return [walk(v) for v in x]
        if not isinstance(x, dict):
            return x
        out = {k: walk(v) for k, v in x.items()}
        kind, number = out.get("type"), out.get("id")
        if kind in ("movie", "tv") and isinstance(number, int) and "title" in out:
            hit = cache.get(f"{kind}:{number}")
            if hit and hit.get("meta"):
                out["meta"] = hit["meta"]
            elif not hit and (kind, number) not in _tried and _day[1] < DAILY:
                _tried.add((kind, number))
                _queue[(kind, number)] = out["title"]
                _day[1] += 1
        return out

    out = walk(data)
    if _queue and not _worker.locked():
        threading.Thread(target=_fill, daemon=True).start()
    return out
