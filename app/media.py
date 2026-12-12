"""Fiches complètes (TMDB) : logos, vidéos, acteurs, réalisateurs, saisons, épisodes, plateformes."""
import datetime
from concurrent.futures import ThreadPoolExecutor

import core
import discover
import wish

IMG = "https://image.tmdb.org/t/p/"
VIDEO_TYPES = {"Trailer": "Bande-annonce", "Teaser": "Teaser", "Clip": "Extrait",
               "Featurette": "Coulisses", "Behind the Scenes": "Coulisses"}
ORDER = list(VIDEO_TYPES)


def pic(path, size="w185"):
    return IMG + size + path if path else ""


def setup(kind=None):
    cfg = core.config()
    if not cfg["tmdb_key"]:
        raise RuntimeError("Saisis la clé TMDB dans les réglages.")
    if kind not in (None, "movie", "tv"):
        raise RuntimeError("Type inconnu.")
    return cfg


def videos(items):
    """Vidéos YouTube : le français d'abord, puis bandes-annonces avant extraits et coulisses."""
    found = [v for v in items if v.get("site") == "YouTube" and v.get("key") and v.get("type") in VIDEO_TYPES]
    found.sort(key=lambda v: (v.get("iso_639_1") != "fr", ORDER.index(v["type"])))
    return [{"key": v["key"], "name": v.get("name", ""), "kind": VIDEO_TYPES[v["type"]],
             "french": v.get("iso_639_1") == "fr"} for v in found[:12]]


def title_logo(images):
    logos = [x for x in images.get("logos", []) if x.get("file_path", "").endswith(".png")]
    logos.sort(key=lambda x: ({"fr": 0, "en": 1}.get(x.get("iso_639_1"), 2), -x.get("vote_average", 0)))
    return pic(logos[0]["file_path"], "w500") if logos else ""


def brands(items):
    return [{"name": x["name"], "logo": pic(x.get("logo_path"), "w92")} for x in items][:6]


def platforms(cfg, data):
    offers = data.get("results", {}).get(cfg["region"], {})

    def logos(*groups, mine=None):
        out = {p["provider_name"]: pic(p.get("logo_path"), "w92") for g in groups for p in offers.get(g, [])
               if mine is None or (p["provider_id"] in cfg["providers"]) == mine}
        return [{"name": n, "logo": out[n]} for n in sorted(out)]

    return {"included": logos("flatrate", mine=True), "free": logos("free", "ads"),
            "other": logos("flatrate", mine=False), "rent": logos("rent"), "buy": logos("buy")}


def certificate(cfg, kind, data):
    if kind == "tv":
        return next((r.get("rating", "") for r in data.get("content_ratings", {}).get("results", [])
                     if r.get("iso_3166_1") == cfg["region"]), "")
    for r in data.get("release_dates", {}).get("results", []):
        if r.get("iso_3166_1") == cfg["region"]:
            return next((d["certification"] for d in r.get("release_dates", []) if d.get("certification")), "")
    return ""


WRITING = ("Writer", "Screenplay", "Teleplay", "Story", "Scenario Writer")
SOURCE = ("Novel", "Book", "Comic Book", "Characters", "Original Story")


def credited(crew, jobs):
    """Les personnes de l'équipe ayant l'un de ces postes, une seule fois chacune."""
    unique = {p["id"]: p for p in crew if p.get("job") in jobs}
    return [{"id": p["id"], "name": p["name"], "photo": pic(p.get("profile_path"))} for p in unique.values()]


def over_series(crew, jobs):
    """Sur toute une série : qui a tenu ces postes, et sur combien d'épisodes (les plus présents d'abord)."""
    found = []
    for p in crew:
        count = sum(j.get("episode_count", 0) for j in p.get("jobs", []) if j.get("job") in jobs)
        if count:
            found.append({"id": p["id"], "name": p["name"], "photo": pic(p.get("profile_path")), "episodes": count})
    return sorted(found, key=lambda p: -p["episodes"])[:12]


def title(kind, tmdb_id):
    cfg = setup(kind)
    extra = "content_ratings,aggregate_credits" if kind == "tv" else "release_dates"
    d = core.tmdb(cfg, f"/{kind}/{int(tmdb_id)}", language="fr-FR", include_image_language="fr,en,null",
                  include_video_language="fr,en,null",
                  append_to_response=f"credits,videos,images,recommendations,watch/providers,{extra}")
    found = d.get("videos", {}).get("results", [])
    summary = d.get("overview", "")
    if not summary:                      # pas de résumé français : mieux vaut l'anglais que rien
        summary = core.tmdb(cfg, f"/{kind}/{int(tmdb_id)}", language="en-US").get("overview", "")
    card = discover.present(cfg, kind, [{**d, "id": int(tmdb_id), "overview": summary}])[0][0]
    credits = d.get("credits", {})

    def people(items):
        unique = {p["id"]: p for p in items}
        return [{"id": p["id"], "name": p["name"], "photo": pic(p.get("profile_path"))} for p in unique.values()]

    cast = [{"id": p["id"], "name": p["name"], "role": p.get("character", ""), "photo": pic(p.get("profile_path"))}
            for p in credits.get("cast", [])[:20]]
    stills = [pic(x["file_path"], "w780") for x in d.get("images", {}).get("backdrops", [])[:10]]
    similar = discover.present(cfg, kind, d.get("recommendations", {}).get("results", [])[:12])[0]
    import foryou
    runtime = d.get("runtime") or next(iter(d.get("episode_run_time") or []), 0)
    if kind == "tv":
        crew = d.get("aggregate_credits", {}).get("crew", [])
        directing, writers = over_series(crew, ("Director",)), over_series(crew, WRITING)
        authors = over_series(crew, SOURCE)
    else:
        crew = credits.get("crew", [])
        directing, writers, authors = [], credited(crew, WRITING), credited(crew, SOURCE)
    return {**foryou.flag([card])[0], "directing": directing, "writers": writers, "authors": authors, "wished": wish.has(kind, tmdb_id),
            "original": d.get("original_title") or d.get("original_name", ""),
            "tagline": d.get("tagline", ""), "runtime": runtime, "certificate": certificate(cfg, kind, d),
            "genres": [g["name"] for g in d.get("genres", [])],
            "logo": title_logo(d.get("images", {})),
            "studios": brands(d.get("networks") or d.get("production_companies") or []),
            "directors": people(d.get("created_by", []) if kind == "tv" else
                                [p for p in credits.get("crew", []) if p.get("job") == "Director"]),
            "cast": cast, "videos": videos(found), "stills": stills, "similar": foryou.flag(similar),
            "platforms": platforms(cfg, d.get("watch/providers", {})),
            "seasons": [{"number": s["season_number"], "count": s.get("episode_count", 0),
                         "year": (s.get("air_date") or "")[:4]}
                        for s in d.get("seasons", []) if s.get("season_number")]}


def season(tmdb_id, number):
    cfg = setup()
    d = core.tmdb(cfg, f"/tv/{int(tmdb_id)}/season/{int(number)}", language="fr-FR")
    return {"summary": d.get("overview", ""), "episodes": [
        {"number": e.get("episode_number"), "name": e.get("name", ""), "date": e.get("air_date") or "",
         "summary": e.get("overview", ""), "still": pic(e.get("still_path"), "w300"), "runtime": e.get("runtime") or 0,
         "rating": e.get("vote_average") if e.get("vote_count", 0) >= 5 else None,
         "directors": credited(e.get("crew", []), ("Director",)), "writers": credited(e.get("crew", []), WRITING),
         "guests": [{"id": p["id"], "name": p["name"]} for p in e.get("guest_stars", [])[:5]]}
        for e in d.get("episodes", [])]}


def people(query):
    """Réalisateurs, acteurs… dont le nom correspond."""
    cfg = setup()
    if len(query.strip()) < 3:
        return {"items": []}
    d = core.tmdb(cfg, "/search/person", query=query.strip(), language="fr-FR", include_adult="false")
    jobs = {"Directing": "Réalisation", "Acting": "Interprétation", "Writing": "Scénario",
            "Production": "Production", "Sound": "Musique"}
    found = sorted(d.get("results", []), key=lambda p: -p.get("popularity", 0))[:8]
    return {"items": [{"id": p["id"], "name": p["name"], "photo": pic(p.get("profile_path")),
                       "job": jobs.get(p.get("known_for_department"), "")} for p in found]}


def person(person_id):
    cfg = setup()
    with ThreadPoolExecutor(2) as pool:
        info = pool.submit(core.tmdb, cfg, f"/person/{int(person_id)}", language="fr-FR")
        credits = pool.submit(core.tmdb, cfg, f"/person/{int(person_id)}/combined_credits", language="fr-FR")
        info, credits = info.result(), credits.result()

    def works(items):
        unique = {(x.get("media_type"), x["id"]): x for x in items if x.get("media_type") in ("movie", "tv")
                  and not {10763, 10767} & set(x.get("genre_ids", []))}   # ni journaux ni plateaux télé
        best = sorted(unique.values(), key=lambda x: -x.get("vote_count", 0))[:30]
        cards = {}
        for kind in ("movie", "tv"):
            same = [x for x in best if x["media_type"] == kind]
            cards.update(((kind, c["id"]), c) for c in discover.present(cfg, kind, same)[0])
        import foryou
        return foryou.flag([cards[(x["media_type"], x["id"])] for x in best])

    biography = info.get("biography") or ""
    if not biography:
        biography = core.tmdb(cfg, f"/person/{int(person_id)}", language="en-US").get("biography", "")
    return {"name": info.get("name", ""), "photo": pic(info.get("profile_path"), "h632"),
            "biography": biography, "born": info.get("birthday") or "", "place": info.get("place_of_birth") or "",
            "directed": works([x for x in credits.get("crew", []) if x.get("job") in ("Director", "Creator")]),
            "written": works([x for x in credits.get("crew", []) if x.get("job") in WRITING + SOURCE]),
            "music": works([x for x in credits.get("crew", []) if x.get("job") in ("Original Music Composer", "Music")]),
            "acted": works(credits.get("cast", []))}


# ---------- bandes-annonces des sorties à venir ----------

def trailer(cfg, kind, entry):
    """Bande-annonce d'un titre et date de sa sortie ; None si l'un des deux manque."""
    d = core.tmdb(cfg, f"/{kind}/{entry['id']}", language="fr-FR", append_to_response="videos",
                  include_video_language="fr,en,null")
    today = datetime.date.today().isoformat()
    if kind == "movie":
        date, label = entry.get("release_date") or "", "Au cinéma"
    else:
        following = d.get("next_episode_to_air") or {}
        if following.get("episode_number") == 1:
            date = following.get("air_date") or ""
            number = following.get("season_number")
            label = f"Saison {number}" if number and number > 1 else "Nouvelle série"
        else:
            date, label = d.get("first_air_date") or "", "Nouvelle série"
    found = [v for v in videos(d.get("videos", {}).get("results", [])) if v["kind"] in ("Bande-annonce", "Teaser")]
    if date <= today or not found:
        return None
    return {"type": kind, "id": entry["id"], "title": d.get("title") or d.get("name", ""), "date": date,
            "year": date[:4], "label": label, "summary": d.get("overview", ""), "video": found[0],
            "poster": pic(d.get("poster_path"), "w342")}


def trailers():
    cfg = setup()
    tomorrow = str(datetime.date.today() + datetime.timedelta(1))
    common = {"language": "fr-FR", "include_adult": "false", "sort_by": "popularity.desc"}
    films = core.tmdb(cfg, "/discover/movie", region=cfg["region"], **common,
                      **{"primary_release_date.gte": tomorrow, "with_release_type": "2|3"}).get("results", [])[:14]
    new = core.tmdb(cfg, "/discover/tv", **common, **{"first_air_date.gte": tomorrow}).get("results", [])[:10]
    back = core.tmdb(cfg, "/trending/tv/week", language="fr-FR").get("results", [])[:14]   # saisons annoncées
    jobs = [("movie", x) for x in films] + [("tv", x) for x in {x["id"]: x for x in new + back}.values()]

    def one(job):
        try:
            return trailer(cfg, *job)
        except (RuntimeError, KeyError):
            return None

    with ThreadPoolExecutor(8) as pool:
        found = [x for x in pool.map(one, jobs) if x]
    films = [x for x in found if x["type"] == "movie"]
    series = [x for x in found if x["type"] == "tv"]
    mixed = [x for pair in zip(films, series) for x in pair] + films[len(series):] + series[len(films):]
    return {"items": mixed[:20]}
