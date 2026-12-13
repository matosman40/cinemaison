"""Mes films : tout ce qui est sur le serveur, avec les notes, et la suppression à la main."""
import datetime
import os
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

import core
import foryou
import tv
import trakt
import discover


def tags(item, name, limit=8):
    return [t["tag"] for t in item.get(name, [])][:limit]


def collect(cfg):
    """(scanner, {ratingKey: (fiche, action de suppression ou None)})."""
    if not (cfg["plex_url"] and cfg["plex_token"]):
        raise RuntimeError("Plex n'est pas configuré (voir Réglages).")
    scanner = core.Scanner(cfg)
    if cfg["accounts"]:
        scanner.load_history()
    radarr = scanner.radarr_index()          # une panne Radarr arrête tout
    trakt_seen = trakt.movies(cfg)
    kept = core.kept_keys()
    waiting = {i["key"]: i for i in core.last_scan()["items"]}
    out = {}
    for section in scanner.plex.call("/library/sections").get("Directory", []):
        number = int(section["key"])
        if section["type"] != "movie" or number in cfg["skip_libraries"]:
            continue
        labelled = scanner.protected_ids(section["key"], 1)
        for m in scanner.plex.paged(f"/library/sections/{section['key']}/all", type=1, includeGuids=1):
            rk = str(m["ratingKey"])
            tmdb_id, imdb_id = core.guid(m, "tmdb"), core.guid(m, "imdb")
            managed = radarr.get(tmdb_id)
            paths = core.files_of(m)
            parts = [p for x in m.get("Media", []) for p in x.get("Part", [])]
            size = sum(p.get("size", 0) for p in parts)
            copy = managed and managed.get("movieFile")
            in_radarr = bool(copy) and any(core.same_file(p, copy) for p in paths)

            ids = core.stable_ids("movie", m)
            mine = "movie:" + rk in kept or any(i in kept for i in ids)
            kept_why = ("protégé dans l'application" if mine
                        else "étiquette Plex de protection" if rk in labelled
                        else "tag Radarr de protection" if managed and managed["protected"] else "")
            action, blocked = None, ""
            if kept_why:
                blocked = "Gardé : " + kept_why
            elif scanner.excluded(paths):
                blocked = "Dans un dossier protégé"
            elif in_radarr:
                action = {"type": "radarr", "movie": managed["id"], "file": copy["id"]}
                size = copy.get("size", 0) or size
            elif scanner.radarr and not tmdb_id:
                blocked = "Non identifié par Plex"
            elif cfg["delete_unmanaged"]:
                action = {"type": "plex", "ratingKey": rk, "section": section["key"]}
            else:
                blocked = "Hors Radarr (autorise-le dans les réglages)"

            if cfg["accounts"]:
                seen = [h[rk] for h in scanner.history if rk in h]
                watched, last_view = bool(seen), max(seen, default=0)
            else:
                watched, last_view = bool(m.get("viewCount")), m.get("lastViewedAt", 0)
            on_trakt = trakt_seen.get(str(tmdb_id))
            if on_trakt is not None:
                watched, last_view = True, max(last_view, on_trakt)

            notes = (managed or {}).get("ratings", {})
            value = lambda name: notes.get(name, {}).get("value") or None
            versions = []
            for x in m.get("Media", []):
                files = x.get("Part", [])
                versions.append({
                    "id": x.get("id"), "quality": str(x.get("videoResolution", "")),
                    "size": sum(p.get("size", 0) for p in files),
                    "file": (files[0].get("file", "") if files else "").replace("\\", "/").rsplit("/", 1)[-1],
                    "radarr": bool(copy) and any(core.same_file(p.get("file", ""), copy) for p in files)})
            card = {
                "versions": versions if len(versions) > 1 else [], "updated": m.get("updatedAt", 0),
                "id": rk, "title": m.get("title", "?"), "original": m.get("originalTitle", ""),
                "year": m.get("year"), "released": m.get("originallyAvailableAt", ""),
                "added": m.get("addedAt", 0), "watched": watched, "lastView": last_view,
                "minutes": int(m.get("duration", 0) / 60000), "size": size,
                "quality": str(m.get("Media", [{}])[0].get("videoResolution", "")),
                "copies": len(paths), "genres": tags(m, "Genre"), "directors": tags(m, "Director"),
                "actors": tags(m, "Role"), "summary": m.get("summary", ""), "thumb": m.get("thumb", ""),
                "art": m.get("art", ""), "tmdbId": tmdb_id, "imdbId": imdb_id or "",
                "imdb": value("imdb"), "tmdb": value("tmdb"), "rt": value("rottenTomatoes"),
                "meta": value("metacritic"), "audience": m.get("audienceRating"),
                "critic": m.get("rating"), "mine": m.get("userRating"),
                "streaming": [r.split(" : ", 1)[1] for r in
                              waiting.get("movie:" + rk, {}).get("reasons", []) if " : " in r],
                "kept": mine, "kids": core.for_kids(m), "certificate": m.get("contentRating", ""),
                "blocked": blocked}
            out[rk] = (card, action)
    foryou.remember({str(c["tmdbId"]): c["lastView"] for c, _ in out.values() if c["watched"] and c["tmdbId"]}, {})
    return scanner, out


def movies():
    cfg = core.config()
    _, found = collect(cfg)
    cards = [card for card, _ in found.values()]
    missing = [c["imdbId"] for c in cards if not c["imdb"] and c["imdbId"]]
    for start in range(0, len(missing), 900):
        notes = discover.ratings(missing[start:start + 900])
        for c in cards:
            if not c["imdb"] and c["imdbId"] in notes:
                c["imdb"] = notes[c["imdbId"]][0]
    seen = {}
    for c in cards:
        if c["tmdbId"]:
            seen[c["tmdbId"]] = seen.get(c["tmdbId"], 0) + 1
    for c in cards:
        c["duplicate"] = c["copies"] > 1 or seen.get(c["tmdbId"], 0) > 1
    out = {"movies": cards, "live": cfg["live"], "max": cfg["max_delete"],
           "keep": cfg["keep_rating"], "when": time.strftime("%d/%m à %H:%M")}
    core._save("library.json", out)
    return out


def delete(ids):
    """Supprime la sélection, avec les mêmes garde-fous que le nettoyage automatique."""
    if not core.lock.acquire(blocking=False):
        raise RuntimeError("Une analyse est en cours, réessaie dans un instant.")
    try:
        cfg = core.config()
        scanner, found = collect(cfg)
        playing = {str(m.get("ratingKey")) for m in
                   scanner.plex.call("/status/sessions").get("Metadata", [])}
        targets, refused = [], []
        for rk in dict.fromkeys(map(str, ids)):
            if rk not in found:
                refused.append({"title": "Titre " + rk, "why": "introuvable sur le serveur"})
                continue
            card, action = found[rk]
            title = f"{card['title']} ({card['year'] or '?'})"
            if rk in playing:
                refused.append({"title": title, "why": "lecture en cours"})
            elif not action:
                refused.append({"title": title, "why": card["blocked"]})
            elif len(targets) >= cfg["max_delete"]:
                refused.append({"title": title, "why": "plafond par exécution atteint"})
            else:
                targets.append({"id": rk, "title": title, "size": card["size"], "action": action})
        if not cfg["live"]:
            core.log(f"SIMULATION : {len(targets)} film(s) auraient été supprimés.")
            return {"simulated": True, "done": [t["id"] for t in targets], "refused": refused}
        done, sections = [], set()
        for t in targets:
            try:
                scanner.delete(t)
            except Exception as e:
                core.log(f"Échec pour {t['title']} : {e}")
                refused.append({"title": t["title"], "why": str(e)})
                continue
            done.append(t)
            sections.add(t["action"].get("section"))
            core.log(f"Supprimé à la main : {t['title']}")
        for section in sections - {None}:
            try:
                scanner.plex.call(f"/library/sections/{section}/refresh")
            except RuntimeError:
                pass
        data = core.last_scan()
        gone = {"movie:" + t["id"] for t in done}
        data["items"] = [i for i in data["items"] if i["key"] not in gone]
        core._save("scan.json", data)
        core.record(done)
        forget_cache()
        return {"simulated": False, "done": [t["id"] for t in done], "refused": refused}
    finally:
        core.lock.release()


def reviews(rk):
    """Critiques publiées (Plex et TMDB) et liens vers les sites de critiques."""
    cfg = core.config()
    rk = str(int(rk))
    item = (core.Plex(cfg).call(f"/library/metadata/{rk}", includeGuids=1, includeReviews=1)
            .get("Metadata") or [{}])[0]
    out = [{"author": r.get("tag", ""), "source": r.get("source", "Plex"), "text": r.get("text", "")[:900]}
           for r in item.get("Review", []) if r.get("text")][:6]
    tmdb_id, imdb_id = core.guid(item, "tmdb"), core.guid(item, "imdb")
    if cfg["tmdb_key"] and tmdb_id:
        try:
            for language in ("fr-FR", "en-US"):
                found = core.tmdb(cfg, f"/movie/{tmdb_id}/reviews", language=language).get("results", [])
                if isinstance(found, list) and found:
                    out += [{"author": r.get("author", ""), "source": "TMDB",
                             "rating": r.get("author_details", {}).get("rating"),
                             "text": r.get("content", "")[:900]} for r in found[:6]]
                    break
        except RuntimeError:
            pass
    name = urllib.parse.quote_plus(item.get("title", ""))
    links = [{"name": "AlloCiné", "url": "https://www.allocine.fr/rechercher/?q=" + name},
             {"name": "SensCritique", "url": "https://www.senscritique.com/search?query=" + name}]
    if imdb_id:
        links.insert(0, {"name": "IMDb", "url": f"https://www.imdb.com/title/{imdb_id}/reviews"})
    return {"reviews": out, "links": links}


def diagnostic():
    """Ce que l'application reconnaît, ignore, et pourquoi."""
    cfg = core.config()
    lines = [{"title": s["name"], "ok": s["ok"], "text": s["info"]} for s in core.check_services()]
    import connections                     # ici : connections importe ce module
    lines += [{"title": s["name"], "ok": s["ok"], "text": s["info"]}
              for s in connections.check(keys=("youtube", "omdb", "jdownloader", "ntfy"))]

    def add(title, ok, text):
        lines.append({"title": title, "ok": ok, "text": text})

    state = trakt.status()
    if cfg["trakt_id"]:
        add("Trakt", state["connected"] and not state["error"], state["error"] or (
            f"{core.plural(state['movies'], 'film')}, {core.plural(state['shows'], 'série')}, mis à jour le {state['updated'] or 'jamais'}"
            if state["connected"] else "application saisie mais compte non connecté"))
    guide = tv.load()
    stale = "le site du guide n'a pas répondu à la dernière mise à jour" if guide.get("error") else ""
    add("Programme TV", bool(guide.get("programs")) and not stale, ", ".join(filter(None, [
        f"{len(guide['programs'])} programmes, {len(guide.get('channels', {}))} chaînes"
        if guide.get("programs") else "pas encore téléchargé", stale])))
    if not (cfg["plex_url"] and cfg["plex_token"]):
        return lines
    if cfg["delete_unmanaged"]:
        try:
            allowed = core.Plex(cfg).call("/").get("allowMediaDeletion")
            add("Suppression par Plex", bool(allowed), "autorisée" if allowed else
                "refusée : active « Autoriser la suppression de médias » dans les réglages Plex")
        except RuntimeError as e:
            add("Suppression par Plex", False, str(e))
    try:
        missing = core.missing_bins(cfg)
        add("Corbeille", not missing, "absente pour " + ", ".join(missing) if missing else "réglée")
        _, found = collect(cfg)
        cards = [c for c, _ in found.values()]
        add("Films vus par l'application", bool(cards), str(len(cards)))
        counts = {}
        for c in cards:
            why = c["blocked"] or "supprimables"
            counts[why] = counts.get(why, 0) + 1
        for why, number in sorted(counts.items(), key=lambda x: -x[1]):
            add(why[0].upper() + why[1:], None, core.plural(number, "film"))
        add("Films jeunesse", None, f"{sum(c['kids'] for c in cards)}, "
            + ("jamais proposés au nettoyage" if cfg["protect_kids"] else "traités comme les autres"))
        add("Sans note IMDb dans Radarr", None, core.plural(sum(not c['imdb'] for c in cards), "film"))
    except (RuntimeError, KeyError, TypeError) as e:
        add("Lecture de la bibliothèque", False, str(e))
    notes = core.last_scan()["notes"]
    if notes:
        add("Remarques de la dernière analyse", None, "\n".join(notes[:40]))
    return lines


def busy_lock():
    if not core.lock.acquire(blocking=False):
        raise RuntimeError("Une analyse est en cours, réessaie dans un instant.")


def playing(plex):
    return {str(m.get("ratingKey")) for m in plex.call("/status/sessions").get("Metadata", [])}


def delete_version(rk, media_id):
    """Supprime une seule des versions d'un film ; il en reste toujours au moins une."""
    busy_lock()
    try:
        cfg = core.config()
        scanner, found = collect(cfg)
        rk, media_id = str(rk), int(media_id)
        if rk not in found:
            raise RuntimeError("Film introuvable sur le serveur.")
        card, action = found[rk]
        version = next((v for v in card["versions"] if v["id"] == media_id), None)
        if not version:
            raise RuntimeError("Ce film n'a pas plusieurs versions, ou celle-ci n'existe plus.")
        if card["blocked"].startswith(("Gardé", "Dans un dossier")):
            raise RuntimeError(card["blocked"])
        if rk in playing(scanner.plex):
            raise RuntimeError("Lecture en cours.")
        if not version["radarr"] and not cfg["delete_unmanaged"]:
            raise RuntimeError("Version hors Radarr : autorise-le dans les réglages.")
        title = f"{card['title']} ({version['file']})"
        if not cfg["live"]:
            core.log(f"SIMULATION : la version {title} aurait été supprimée.")
            return {"simulated": True}
        if version["radarr"] and action and action["type"] == "radarr":
            scanner.delete({"action": action})
        else:
            scanner.plex.call(f"/library/metadata/{rk}/media/{media_id}", method="DELETE")
        core.record([{"title": title, "size": version["size"]}])
        core.log(f"Version supprimée : {title}")
        forget_cache()
        return {"simulated": False}
    finally:
        core.lock.release()


# ---------- séries, saison par saison ----------

def show_data(cfg):
    """[(scanner, section, show, épisodes par saison, fiche Sonarr)] et identifiants gardés."""
    if not (cfg["plex_url"] and cfg["plex_token"]):
        raise RuntimeError("Plex n'est pas configuré (voir Réglages).")
    scanner = core.Scanner(cfg)
    if cfg["accounts"]:
        scanner.load_history()
    sonarr = scanner.sonarr_index()
    kept = core.kept_keys()
    out = []
    for section in scanner.plex.call("/library/sections").get("Directory", []):
        number = int(section["key"])
        if section["type"] != "show" or number in cfg["skip_libraries"]:
            continue
        shows_kept = scanner.protected_ids(section["key"], 2)
        eps_kept = scanner.protected_ids(section["key"], 4)
        shows = {str(s["ratingKey"]): s for s in scanner.plex.paged(
            f"/library/sections/{section['key']}/all", type=2, includeGuids=1)}
        seasons = {}
        for e in scanner.plex.paged(f"/library/sections/{section['key']}/all", type=4):
            seasons.setdefault(str(e.get("grandparentRatingKey")), {}).setdefault(
                e.get("parentIndex", 0), []).append(e)
        for rk, by_season in seasons.items():
            show = shows.get(rk)
            if not show:
                continue
            managed = sonarr.get(core.guid(show, "tvdb"))
            ids = core.stable_ids("show", show)
            why = ("protégée dans l'application" if "show:" + rk in kept or any(i in kept for i in ids)
                   else "étiquette Plex de protection" if rk in shows_kept
                   else "tag Sonarr de protection" if managed and managed["protected"] else "")
            out.append({"scanner": scanner, "section": section["key"], "rk": rk, "show": show,
                        "seasons": by_season, "managed": managed, "why": why, "kept": kept,
                        "eps_kept": eps_kept})
    return out


def season_seen(cfg, scanner, ep):
    rk = str(ep["ratingKey"])
    if cfg["accounts"]:
        times = [h[rk] for h in scanner.history if rk in h]
        return bool(times), max(times, default=0)
    return bool(ep.get("viewCount")), ep.get("lastViewedAt", 0)


def series():
    cfg = core.config()
    cards = []
    for s in show_data(cfg):
        show = s["show"]
        for number, eps in s["seasons"].items():
            seen = [season_seen(cfg, s["scanner"], e) for e in eps]
            watched, last = sum(w for w, _ in seen), max((t for _, t in seen), default=0)
            started = watched > 0 or any(e.get("viewOffset") for e in eps)
            state = ("vue" if watched == len(eps) else "jamais commencée" if not started
                     else "abandonnée" if last and time.time() - last > 60 * 86400 else "en cours")
            size = sum(p.get("size", 0) for e in eps for m in e.get("Media", []) for p in m.get("Part", []))
            blocked = ("Gardée : " + s["why"] if s["why"]
                       else "" if s["managed"] or cfg["delete_unmanaged"]
                       else "Hors Sonarr (autorise-le dans les réglages)")
            cards.append({
                "id": f"{s['rk']}:{number}", "show": s["rk"], "title": show.get("title", "?"),
                "season": number, "episodes": len(eps), "watched": watched, "state": state,
                "size": size, "lastView": last, "added": max(e.get("addedAt", 0) for e in eps),
                "year": show.get("year"), "rating": show.get("audienceRating"), "thumb": show.get("thumb", ""),
                "kids": core.for_kids(show), "kept": s["why"] == "protégée dans l'application",
                "blocked": blocked})
    return {"seasons": cards, "live": cfg["live"], "max": cfg["max_delete"]}


def delete_seasons(ids):
    busy_lock()
    try:
        cfg = core.config()
        data = {s["rk"]: s for s in show_data(cfg)}
        done, refused, sections, removed = [], [], set(), []
        now_playing = None
        for wanted in dict.fromkeys(map(str, ids)):
            rk, _, season = wanted.partition(":")
            s = data.get(rk)
            eps = s and s["seasons"].get(int(season or -1))
            title = f"{s['show']['title']} saison {season}" if eps else wanted
            if not eps:
                refused.append({"title": title, "why": "introuvable sur le serveur"})
                continue
            if s["why"]:
                refused.append({"title": title, "why": "Gardée : " + s["why"]})
                continue
            if len(done) >= cfg["max_delete"]:
                refused.append({"title": title, "why": "plafond par exécution atteint"})
                continue
            scanner = s["scanner"]
            now_playing = playing(scanner.plex) if now_playing is None else now_playing

            def verdict(ep):
                key = str(ep["ratingKey"])
                blocked = (key in s["eps_kept"] or key in now_playing or "ep:" + key in s["kept"]
                           or any(i in s["kept"] for i in core.stable_ids("ep", ep, s["show"]))
                           or scanner.excluded(core.files_of(ep)))
                return [] if blocked else ["Manuel"]

            scanner.items = []
            scanner.scan_episodes(s["section"], s["show"], eps, s["managed"], verdict)
            if not scanner.items:
                refused.append({"title": title, "why": "aucun fichier supprimable (gardé, en lecture ou hors Sonarr)"})
                continue
            if not cfg["live"]:
                done.append(wanted)
                continue
            count = 0
            for item in scanner.items:
                try:
                    scanner.delete(item)
                except Exception as e:
                    core.log(f"Échec pour {item['title']} : {e}")
                    refused.append({"title": item["title"], "why": str(e)})
                    continue
                count += 1
                removed.append(item)
            if count:
                done.append(wanted)
                sections.add(s["section"])
                core.log(f"Supprimé à la main : {title} ({count} fichier(s))")
        if not cfg["live"]:
            core.log(f"SIMULATION : {len(done)} saison(s) auraient été supprimées.")
            return {"simulated": True, "done": done, "refused": refused}
        core.record(removed)
        for s in data.values():
            if s["section"] in sections:
                try:
                    s["scanner"].plex.call(f"/library/sections/{s['section']}/refresh")
                except RuntimeError:
                    pass
                sections.discard(s["section"])
        gone = {i["key"] for i in removed}
        scan = core.last_scan()
        scan["items"] = [i for i in scan["items"] if i["key"] not in gone]
        core._save("scan.json", scan)
        return {"simulated": False, "done": done, "refused": refused}
    finally:
        core.lock.release()


# ---------- langues audio et sous-titres ----------

def languages():
    """{ratingKey: {"audio": [...], "subs": [...]}} ; seuls les films modifiés sont relus."""
    cfg = core.config()
    plex = core.Plex(cfg)
    cache = core._load("languages.json", {})
    films = {}
    for section in plex.call("/library/sections").get("Directory", []):
        if section["type"] == "movie" and int(section["key"]) not in cfg["skip_libraries"]:
            for m in plex.paged(f"/library/sections/{section['key']}/all", type=1):
                films[str(m["ratingKey"])] = m.get("updatedAt", 0)
    stale = [rk for rk, updated in films.items() if cache.get(rk, {}).get("updated") != updated]
    for start in range(0, len(stale), 40):
        batch = plex.call("/library/metadata/" + ",".join(stale[start:start + 40])).get("Metadata", [])
        for m in batch:
            found = {2: set(), 3: set()}
            for x in m.get("Media", []):
                for part in x.get("Part", []):
                    for stream in part.get("Stream", []):
                        if stream.get("streamType") in found:
                            found[stream["streamType"]].add(stream.get("language") or "Inconnue")
            rk = str(m["ratingKey"])
            cache[rk] = {"updated": films.get(rk, 0), "audio": sorted(found[2]), "subs": sorted(found[3])}
    cache = {rk: v for rk, v in cache.items() if rk in films}
    core._save("languages.json", cache)
    return cache


# ---------- espace disque ----------

def disk():
    """Disques qui portent les films et les séries, d'après Radarr et Sonarr."""
    cfg, out = core.config(), {}
    for app in ("radarr", "sonarr"):
        if not cfg[app + "_url"]:
            continue
        try:
            client = core.arr_client(app)
            disks = client.call("GET", "diskspace")
            for root in client.call("GET", "rootfolder"):
                matches = [d for d in disks if (root["path"].rstrip("/") + "/").startswith(
                    d["path"].rstrip("/") + "/")]
                if matches:
                    d = max(matches, key=lambda x: len(x["path"]))
                    # même disque vu par les deux applications : une seule jauge
                    out[(d["totalSpace"], d["freeSpace"] // 10 ** 9)] = {
                        "path": root["path"], "free": d["freeSpace"], "total": d["totalSpace"]}
        except (RuntimeError, KeyError, TypeError):
            continue
    return list(out.values())


# ---------- accès famille : voir et garder, rien d'autre ----------

def family():
    data = cached_movies()
    soon = {i["key"] for i in core.last_scan()["items"]}
    return {"movies": [{"id": c["id"], "title": c["title"], "year": c["year"], "thumb": c["thumb"],
                        "kept": c["blocked"].startswith("Gardé"), "soon": "movie:" + c["id"] in soon}
                       for c in data["movies"]]}


def family_keep(rk, who):
    movie = next((c for c in cached_movies()["movies"] if c["id"] == str(rk)), None)
    if not movie:
        raise RuntimeError("Film inconnu.")
    who = " ".join(str(who).split())[:30] or "la famille"
    core.set_protected("movie:" + movie["id"], f"{movie['title']} (gardé par {who})", True)
    core.log(f"{who} a demandé à garder {movie['title']}")
    movie["kept"], movie["blocked"] = True, "Gardé : protégé dans l'application"
    data = core._load("library.json", None)
    if data:
        for c in data["movies"]:
            if c["id"] == movie["id"]:
                c.update(kept=True, blocked=movie["blocked"])
        core._save("library.json", data)
    return {"ok": True}


def cached_movies():
    return core._load("library.json", None) or movies()


def forget_cache():
    foryou.forget()
    import history
    history.forget()
    try:
        os.remove(os.path.join(core.DATA_DIR, "library.json"))
    except FileNotFoundError:
        pass


# ---------- sagas incomplètes ----------

_parts = {}


def sagas():
    """Sagas dont il manque des films déjà sortis."""
    cfg = core.config()
    if not cfg["tmdb_key"]:
        raise RuntimeError("Saisis la clé TMDB dans les réglages.")
    cards = [c for c in cached_movies()["movies"] if c["tmdbId"]]
    have = {c["tmdbId"] for c in cards}
    member = core._load("sagas.json", {})           # id TMDB du film -> id de saga (0 = aucune)

    def lookup(tmdb_id):
        try:
            info = core.tmdb(cfg, f"/movie/{tmdb_id}", language="fr-FR")
        except RuntimeError:
            return tmdb_id, None
        return tmdb_id, (info.get("belongs_to_collection") or {}).get("id", 0)

    with ThreadPoolExecutor(8) as pool:
        for tmdb_id, saga in pool.map(lookup, [i for i in have if str(i) not in member]):
            if saga is not None:
                member[str(tmdb_id)] = saga
    core._save("sagas.json", member)

    out, today = [], datetime.date.today().isoformat()
    for saga in sorted({member.get(str(i)) for i in have} - {0, None}):
        hit = _parts.get(saga)
        if not hit or time.time() - hit[0] > 86400:
            try:
                hit = _parts[saga] = (time.time(), core.tmdb(cfg, f"/collection/{saga}", language="fr-FR"))
            except RuntimeError:
                continue
        data = hit[1]
        parts = [p for p in data.get("parts", []) if p.get("release_date") and p["release_date"] <= today]
        missing = [p for p in parts if p["id"] not in have]
        if missing and len(missing) < len(parts):
            out.append({"name": data.get("name", "Saga"), "have": len(parts) - len(missing), "total": len(parts),
                        "missing": [{"type": "movie", "id": p["id"], "title": p.get("title", ""),
                                     "date": p["release_date"], "year": p["release_date"][:4],
                                     "summary": p.get("overview", ""),
                                     "poster": "https://image.tmdb.org/t/p/w342" + p["poster_path"]
                                     if p.get("poster_path") else ""}
                                    for p in sorted(missing, key=lambda p: p["release_date"])]})
    for saga in out:                       # « vu » aussi sur les films qui manquent
        saga["missing"] = foryou.flag(saga["missing"])
    return sorted(out, key=lambda s: len(s["missing"]))
