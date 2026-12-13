"""Émissions : leurs versions (France, États-Unis…), les épisodes déjà diffusés et où les revoir."""
import datetime
import re
import time
import urllib.parse

import core
import tv

COUNTRIES = {"FR": "France", "US": "États-Unis", "GB": "Royaume-Uni", "BE": "Belgique", "CA": "Canada",
             "AU": "Australie", "DE": "Allemagne", "ES": "Espagne", "IT": "Italie", "KR": "Corée du Sud"}
M6, TF1, FTV = ("M6+", "https://www.m6.fr/"), ("TF1+", "https://www.tf1.fr/"), ("france.tv", "https://www.france.tv/")

# le replay officiel des émissions proposées, et les versions connues quand il y en a plusieurs
REPLAY = {"pekin express": M6, "top chef": M6, "l'amour est dans le pre": M6, "le meilleur patissier": M6,
          "koh-lanta": TF1, "the voice": TF1, "fort boyard": FTV,
          "cauchemar en cuisine": ("M6+", "https://www.m6.fr/cauchemar-en-cuisine-avec-philippe-etchebest-p_841")}
VERSIONS = {"cauchemar en cuisine": [("FR", "Cauchemar en cuisine", "Philippe Etchebest"),
                                     ("US", "Kitchen Nightmares", "Gordon Ramsay"),
                                     ("GB", "Ramsay's Kitchen Nightmares", "Gordon Ramsay")]}


def guide_versions(name, program):
    """Les pays dont ce passage du guide peut être la version."""
    title = tv.plain(f"{program[3]} {program[4]}")
    several = tv.plain(name) in VERSIONS
    text = tv.plain(f"{program[3]} {program[4]} {program[5]} {program[8] if len(program) > 8 else ''}") if several else title
    if several and "etchebest" in text:
        return {"FR"}
    if re.search(r"\buk\b", title) or several and re.search(r"royaume-uni|britannique|angleterre", text):
        return {"GB"}
    if re.search(r"\busa?\b", title) or several and re.search(r"etats-unis|americain", text):
        return {"US"}
    if several and "ramsay" in text:
        return {"US", "GB"}
    return {"FR"}


def search(cfg, query):
    found = core.tmdb(cfg, "/search/tv", query=query, language="fr-FR").get("results", [])
    return [x for x in found if isinstance(x, dict) and x.get("id")]


def versions(name):
    """[{code, label, id}] : la version française d'abord. id vaut 0 si TMDB ne la connaît pas."""
    cfg = core.config()
    known = VERSIONS.get(tv.plain(name))
    out = []
    if known:
        for code, query, host in known:
            found = search(cfg, query) if cfg["tmdb_key"] else []
            same = [x for x in found if code in x.get("origin_country", [])
                    and tv.plain(query) in (tv.plain(x.get("name", "")), tv.plain(x.get("original_name", "")))]
            same.sort(key=lambda x: -x.get("popularity", 0))
            out.append({"code": code, "label": f"{COUNTRIES[code]}, {host}", "id": same[0]["id"] if same else 0})
        return out
    found = search(cfg, name) if cfg["tmdb_key"] else []
    wanted = tv.plain(name)
    found = [x for x in found if wanted in (tv.plain(x.get("name", "")), tv.plain(x.get("original_name", "")))]
    for x in sorted(found, key=lambda x: -x.get("popularity", 0)):
        code = (x.get("origin_country") or ["?"])[0]
        if all(v["code"] != code for v in out):
            out.append({"code": code, "label": COUNTRIES.get(code, code), "id": x["id"]})
    out.sort(key=lambda v: v["code"] != "FR")
    return out[:5] or [{"code": "FR", "label": "France", "id": 0}]


def label(name, code):
    return name if code == "FR" else f"{name} ({COUNTRIES.get(code, code)})"


def broadcasts(name, code):
    """Passages de cette version dans le guide TV, rediffusions comprises."""
    now, data = time.time(), tv.load()
    match, hidden = tv.matcher([name]), set(tv.favorites()["hidden"])
    found = [p for p in data.get("programs", []) if p[1] > now and p[2] not in hidden
             and match(tv.plain(f"{p[3]} {p[4]}")) and code in guide_versions(name, p)]
    return [tv.card(p, data, True, now) for p in sorted(found, key=lambda p: p[0])[:12]]


def platforms(cfg, series, season):
    """Plateformes qui proposent la saison en France, d'après JustWatch (via TMDB)."""
    try:
        data = core.tmdb(cfg, f"/tv/{series}/season/{season}/watch/providers").get("results", {}).get(cfg["region"], {})
    except (RuntimeError, AttributeError):
        return []
    return sorted({p["provider_name"] for group in ("flatrate", "free", "ads") for p in data.get(group, [])})


def sheet(name, code="FR", season=0):
    name = " ".join(str(name).split())[:60]
    if len(tv.plain(name)) < 2:
        raise RuntimeError("Émission inconnue.")
    cfg = core.config()
    error = ""
    try:
        found = versions(name)
    except RuntimeError as e:
        found, error = [{"code": "FR", "label": "France", "id": 0}], str(e)
    current = next((v for v in found if v["code"] == code), found[0])
    official = REPLAY.get(tv.plain(name)) if current["code"] == "FR" else None
    title = next((q for c, q, _ in VERSIONS.get(tv.plain(name), []) if c == current["code"]), name)
    out = {"name": name, "title": title, "versions": found, "code": current["code"], "id": current["id"], "poster": "",
           "seasons": [], "season": 0, "episodes": [], "coming": [], "platforms": [], "error": error,
           "replay": {"name": official[0], "url": official[1]} if official else None,
           "search": "https://www.google.com/search?q=" + urllib.parse.quote(f"replay {label(name, current['code'])}"),
           "broadcasts": broadcasts(name, current["code"])}
    if not current["id"]:
        return out
    try:
        show = core.tmdb(cfg, f"/tv/{current['id']}", language="fr-FR")
        numbers = [s["season_number"] for s in show.get("seasons", []) if s.get("season_number")]
        last = (show.get("last_episode_to_air") or {}).get("season_number")
        number = int(season) if int(season or 0) in numbers else last or (numbers[-1] if numbers else 0)
        out["poster"] = "https://image.tmdb.org/t/p/w342" + show["poster_path"] if show.get("poster_path") else ""
        out["seasons"], out["season"] = numbers, number
        if not number:
            return out
        episodes = core.tmdb(cfg, f"/tv/{current['id']}/season/{number}", language="fr-FR").get("episodes", [])
        out["platforms"] = platforms(cfg, current["id"], number)
    except (RuntimeError, KeyError) as e:
        out["error"] = str(e)
        return out
    today = datetime.date.today().isoformat()
    cards = [{"number": e.get("episode_number"), "name": e.get("name", ""), "date": e.get("air_date") or "",
              "summary": e.get("overview", ""),
              "still": "https://image.tmdb.org/t/p/w300" + e["still_path"] if e.get("still_path") else ""}
             for e in episodes]
    out["episodes"] = [c for c in cards if c["date"] and c["date"] <= today][::-1]
    out["coming"] = [c for c in cards if c["date"] > today]
    return out
