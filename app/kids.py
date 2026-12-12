"""Profils enfants : un code chacun, un catalogue limité par l'âge et des demandes à valider."""
import hmac
import re
import secrets
import time

import categories
import core
import discover
import household
import library

MASK = "********"
AGES = {"u": 0, "tp": 0, "g": 0, "tv-y": 0, "tv-g": 0, "tv-y7": 7, "pg": 10, "tv-pg": 10, "pg-13": 13,
        "tv-14": 14, "r": 17, "tv-ma": 18, "nc-17": 18}


def store():
    return {"profiles": [], "asks": [], **core._load("kids.json", {})}


def save(data):
    core._save("kids.json", data)


def profile(kid):
    return next((p for p in store()["profiles"] if p["id"] == kid), None)


def by_code(code):
    if len(code) < 6:
        return None
    return next((p for p in store()["profiles"] if hmac.compare_digest(p["code"].encode(), code.encode())), None)


def overview():
    """Pour les parents : les profils (codes masqués) et les demandes."""
    data = store()
    return {"profiles": [{**p, "code": MASK} for p in data["profiles"]], "asks": data["asks"]}


def add(body, taken):
    """`taken(code)` dit si le code sert déjà ailleurs (mot de passe, famille)."""
    name = " ".join(str(body.get("name", "")).split())[:30]
    code, age = str(body.get("code", "")), int(body.get("age") or 0)
    if not name or not 2 <= age <= 17:
        raise RuntimeError("Indique un prénom et un âge entre 2 et 17 ans.")
    with core.file_lock:
        data = store()
        if len(code) < 6 or by_code(code) or taken(code):
            raise RuntimeError("Code : 6 caractères minimum, différent des autres codes et du mot de passe.")
        if len(data["profiles"]) >= 8:
            raise RuntimeError("Huit profils au maximum.")
        data["profiles"].append({"id": secrets.token_hex(4), "name": name, "age": age, "code": code})
        save(data)
    return overview()


def remove(kid):
    with core.file_lock:
        data = store()
        data["profiles"] = [p for p in data["profiles"] if p["id"] != kid]
        data["asks"] = [a for a in data["asks"] if a["kid"] != kid]
        save(data)
    return overview()


# ---------- catalogue d'un enfant ----------

def rating_age(certificate):
    """Âge minimum d'une classification (Plex : « fr/10 », « -12 », « PG-13 »…) ; None si inconnue."""
    value = str(certificate or "").lower().split("/")[-1].strip()
    if value in AGES:
        return AGES[value]
    number = re.fullmatch(r"-?(\d{1,2})\+?", value)
    return int(number.group(1)) if number else None


def allowed(certificate, kids_genre, age):
    """Une classification connue décide ; sans elle, seuls les titres jeunesse passent."""
    wanted = rating_age(certificate)
    return kids_genre if wanted is None else wanted <= age


def home_titles(age):
    films = [c for c in library.cached_movies()["movies"] if allowed(c.get("certificate"), c["kids"], age)]
    films.sort(key=lambda c: (c["watched"], c["title"].lower()))
    shows = []
    cfg = core.config()
    plex = core.Plex(cfg)
    for section in plex.call("/library/sections").get("Directory", []):
        if section["type"] != "show" or int(section["key"]) in cfg["skip_libraries"]:
            continue
        for s in plex.paged(f"/library/sections/{section['key']}/all", type=2):
            if allowed(s.get("contentRating"), core.for_kids(s), age):
                shows.append({"title": s.get("title", "?"), "year": s.get("year"), "thumb": s.get("thumb", ""),
                              "summary": s.get("summary", "")})
    keys = ("title", "year", "thumb", "summary")
    return ([{k: c[k] for k in keys} for c in films[:300]],
            sorted(shows, key=lambda s: s["title"].lower())[:200])


def ideas(age):
    """Titres jeunesse qu'il peut demander : rien d'autre n'est proposé."""
    if not core.config()["tmdb_key"]:
        return []
    out = []
    for kind in ("movie", "tv"):
        query = {"type": kind, "cat": categories.KIDS, "sort": "popular", "all": "1", "hide": "1",
                 "age": "10" if age >= 10 else "U"}
        out += discover.discover(query)["items"][:12]
    return [{k: c[k] for k in ("type", "id", "title", "year", "poster", "summary")} for c in out if not c["owned"]]


def page(kid):
    me = profile(kid)
    if not me:
        raise RuntimeError("Profil supprimé.")
    films, shows, offers, errors = [], [], [], []
    try:
        films, shows = home_titles(me["age"])
    except (RuntimeError, KeyError) as e:
        errors.append(str(e))
    try:
        offers = ideas(me["age"])
    except (RuntimeError, KeyError) as e:
        errors.append(str(e))
    return {"name": me["name"], "films": films, "shows": shows, "ideas": offers, "errors": errors,
            "asks": [a for a in store()["asks"] if a["kid"] == kid]}


def ask(kid, body):
    """Une demande ne peut porter que sur un titre proposé à cet enfant."""
    me = profile(kid)
    if not me:
        raise RuntimeError("Profil supprimé.")
    wanted = (body.get("type"), int(body.get("id") or 0))
    title = next((c for c in ideas(me["age"]) if (c["type"], c["id"]) == wanted), None)
    if not title:
        raise RuntimeError("Ce titre n'est pas dans ta liste.")
    with core.file_lock:
        data = store()
        if any(a["kid"] == kid and (a["type"], a["tmdb"]) == wanted for a in data["asks"]):
            return {"ok": True}
        if sum(a["kid"] == kid and a["state"] == "wait" for a in data["asks"]) >= 10:
            raise RuntimeError("Tu as déjà dix demandes en attente.")
        data["asks"].insert(0, {"id": secrets.token_hex(4), "kid": kid, "name": me["name"], "type": title["type"],
                                "tmdb": title["id"], "title": title["title"], "poster": title["poster"],
                                "when": int(time.time()), "state": "wait"})
        data["asks"] = data["asks"][:100]
        save(data)
    core.notify(core.config(), "Demande d'un enfant", f"{me['name']} voudrait voir {title['title']}")
    return {"ok": True}


def answer(ask_id, yes):
    data = store()
    wanted = next((a for a in data["asks"] if a["id"] == ask_id), None)
    if not wanted:
        raise RuntimeError("Demande introuvable.")
    if yes:                      # l'ajout d'abord : s'il échoue, la demande reste en attente
        try:
            if wanted["type"] == "movie":
                core.radarr_add(wanted["tmdb"])
            else:
                household.sonarr_add(wanted["tmdb"], "all")
        except RuntimeError as e:
            if "déjà dans" not in str(e):
                raise
    with core.file_lock:
        data = store()
        for a in data["asks"]:
            if a["id"] == ask_id:
                a["state"] = "yes" if yes else "no"
        save(data)
    return overview()
