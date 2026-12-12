"""Notes d'un titre hors IMDb : Rotten Tomatoes et Metacritic (OMDb), lien vers AlloCiné."""
import os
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
