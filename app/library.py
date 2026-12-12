"""Mes films : tout ce qui est sur le serveur, avec les notes, et la suppression à la main."""
import urllib.parse

import core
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

            notes = (managed or {}).get("ratings", {})
            value = lambda name: notes.get(name, {}).get("value") or None
            card = {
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
                "kept": mine, "kids": core.for_kids(m), "blocked": blocked}
            out[rk] = (card, action)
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
    return {"movies": cards, "live": cfg["live"], "max": cfg["max_delete"]}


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

    def add(title, ok, text):
        lines.append({"title": title, "ok": ok, "text": text})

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
            add(why[0].upper() + why[1:], None, f"{number} film(s)")
        add("Films jeunesse", None, f"{sum(c['kids'] for c in cards)}, "
            + ("jamais proposés au nettoyage" if cfg["protect_kids"] else "traités comme les autres"))
        add("Sans note IMDb dans Radarr", None, f"{sum(not c['imdb'] for c in cards)} film(s)")
    except (RuntimeError, KeyError, TypeError) as e:
        add("Lecture de la bibliothèque", False, str(e))
    notes = core.last_scan()["notes"]
    if notes:
        add("Remarques de la dernière analyse", None, "\n".join(notes[:40]))
    return lines
