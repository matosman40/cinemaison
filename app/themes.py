"""Chercher des films et des séries par thème (mots-clés TMDB, tapés en français ou en anglais)."""
from concurrent.futures import ThreadPoolExecutor

import core
import discover
import tv

# thème affiché : mots-clés TMDB (en anglais) qui le désignent
THEMES = {
    "Dinosaures": ["dinosaur"], "Voyage dans le temps": ["time travel", "time loop"],
    "Absurde": ["absurdism", "surreal comedy", "absurd"], "Zombies": ["zombie"],
    "Espace": ["space travel", "outer space", "space"], "Braquage": ["heist"],
    "Super-héros": ["superhero"], "Robots et IA": ["robot", "artificial intelligence (a.i.)"],
    "Pirates": ["pirate"], "Magie": ["magic"], "Vampires": ["vampire"], "Survie": ["survival"],
    "Histoire vraie": ["based on true story"], "Noël": ["christmas"], "Arts martiaux": ["martial arts"],
    "Fin du monde": ["post-apocalyptic future", "end of the world"], "Espionnage": ["spy"], "Sport": ["sports"],
    "Animaux": ["animals"], "Dragons": ["dragon"], "Enquête": ["murder investigation", "detective"],
    "Twist final": ["plot twist"],
}
# autres mots français courants
FRENCH = {"dinosaure": "dinosaur", "requin": "shark", "loup-garou": "werewolf", "fantome": "ghost", "sorciere": "witch",
          "extraterrestre": "alien", "alien": "alien", "monstre": "monster", "cheval": "horse", "chien": "dog",
          "chat": "cat", "voiture": "car race", "course": "car race", "prison": "prison", "mafia": "mafia",
          "samourai": "samurai", "ninja": "ninja", "western": "western", "guerre mondiale": "world war ii",
          "mariage": "wedding", "amitie": "friendship", "famille": "family", "ecole": "high school",
          "cuisine": "cooking", "musique": "music", "danse": "dancing", "montagne": "mountain", "mer": "sea",
          "ile": "island", "desert": "desert", "jungle": "jungle", "volcan": "volcano", "tsunami": "tsunami",
          "virus": "virus", "hacker": "hacker", "jeu video": "video game", "conte": "fairy tale",
          "chevalier": "knight", "viking": "vikings", "egypte": "ancient egypt", "indonesie": "indonesia",
          "tueur en serie": "serial killer", "vengeance": "revenge", "reve": "dream", "memoire": "amnesia"}


def terms(text):
    wanted = tv.plain(text).rstrip("s")
    for name, words in THEMES.items():
        if tv.plain(name).rstrip("s") == wanted:
            return words
    for french, english in FRENCH.items():
        if french.rstrip("s") == wanted:
            return [english]
    return [" ".join(str(text).split())]


def keyword_ids(cfg, words):
    """Les mots-clés TMDB de même nom, à défaut les premiers qui les contiennent."""
    def one(word):
        found = core.tmdb(cfg, "/search/keyword", query=word).get("results", [])
        exact = [k for k in found if k["name"].lower() == word.lower()]
        return exact or found[:3]

    with ThreadPoolExecutor(4) as pool:
        return list(dict.fromkeys(k["id"] for found in pool.map(one, words) for k in found))


def search(q):
    cfg = core.config()
    if not cfg["tmdb_key"]:
        raise RuntimeError("Saisis la clé TMDB dans les réglages.")
    text = " ".join(str(q.get("q", "")).split())[:40]
    if len(text) < 2:
        raise RuntimeError("Écris un thème.")
    kind = "tv" if q.get("type") == "tv" else "movie"
    page = max(1, min(50, int(q.get("page") or 1)))
    words = terms(text)
    ids = keyword_ids(cfg, words)
    if not ids:
        return {"items": [], "more": False, "keyword": words[0]}
    params = {"language": "fr-FR", "include_adult": "false", "with_keywords": "|".join(map(str, ids[:8])),
              "sort_by": "popularity.desc", "page": page}
    if q.get("sort") == "note":
        params.update({"sort_by": "vote_average.desc", "vote_count.gte": 100})
    if q.get("mine") == "1":
        if not cfg["providers"]:
            raise RuntimeError("Active au moins un abonnement dans les réglages.")
        params.update(watch_region=cfg["region"], with_watch_providers="|".join(map(str, cfg["providers"])),
                      with_watch_monetization_types="flatrate")
    data = core.tmdb(cfg, f"/discover/{kind}", **params)
    cards = discover.present(cfg, kind, data.get("results", []))[0]
    import foryou
    return {"items": foryou.flag(cards), "more": page < min(data.get("total_pages", 1), 50), "keyword": words[0]}
