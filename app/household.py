"""Serveur : ajout de séries, téléchargements en cours, place disque et sauvegarde des réglages."""
import datetime
import json
import os
import time
import urllib.parse

import core
import library

# tout ce qui a été saisi ou retenu ; le mot de passe (auth.json) n'en fait pas partie
FILES = ("config.json", "protected.json", "seen.json", "agenda.json", "tvfav.json", "wish.json", "trakt.json",
         "watched.json", "kids.json",
         "categories.json", "follows.json", "purchases.json", "quiz_players.json", "quiz_custom.json")


def sonarr_add(tmdb_id, mode="all"):
    """Ajoute une série à Sonarr : tout (« all ») ou seulement les prochains épisodes (« future »)."""
    cfg = core.config()
    if not cfg["sonarr_url"]:
        raise RuntimeError("Sonarr n'est pas configuré (voir Réglages).")
    mode = "future" if mode == "future" else "all"
    client = core.arr_client("sonarr")
    ids = core.tmdb(cfg, f"/tv/{int(tmdb_id)}/external_ids")
    if not ids.get("tvdb_id"):
        raise RuntimeError("Série sans identifiant TVDB : ajoute-la depuis Sonarr.")
    if client.call("GET", "series", tvdbId=ids["tvdb_id"]):
        raise RuntimeError("Cette série est déjà dans Sonarr.")
    found = client.call("GET", "series/lookup", term=f"tvdb:{ids['tvdb_id']}")
    profiles = client.call("GET", "qualityprofile")
    roots = client.call("GET", "rootfolder")
    if not (found and profiles and roots):
        raise RuntimeError("Sonarr ne trouve pas la série, ou n'a ni profil de qualité ni dossier.")
    show = found[0]
    client.call("POST", "series", {
        **show, "qualityProfileId": profiles[0]["id"], "rootFolderPath": roots[0]["path"], "monitored": True,
        "seasonFolder": True, "addOptions": {"monitor": mode, "searchForMissingEpisodes": mode == "all"}})
    core.log(f"Ajouté à Sonarr : {show.get('title', tmdb_id)}")
    return {"ok": True, "title": show.get("title", "")}


# ---------- téléchargements ----------

def arr_queue(app):
    records = core.arr_client(app).call("GET", "queue", pageSize=50, includeUnknownSeriesItems="false") or {}
    out = []
    for r in records.get("records", []):
        size, left = r.get("size") or 0, r.get("sizeleft") or 0
        out.append({"title": r.get("title", "?"), "from": app.capitalize(),
                    "progress": round(1 - left / size, 3) if size else 0, "size": size,
                    "note": r.get("errorMessage") or (r.get("timeleft") and f"reste {r['timeleft']}")
                    or r.get("status", "")})
    return out


def jdownloader(url):
    """API locale de JDownloader (à activer dans ses réglages avancés)."""
    fields = json.dumps({"bytesLoaded": True, "bytesTotal": True, "finished": True, "running": True,
                         "eta": True, "status": True, "maxResults": 50})
    try:
        data = core.request("GET", f"{url.rstrip('/')}/downloadsV2/queryPackages?{urllib.parse.quote(fields)}") or {}
    except RuntimeError as e:
        if "erreur HTTP 404" in str(e):
            raise RuntimeError("cette adresse n'est pas l'API : utilise le port 3128, pas celui de la page web") from None
        raise
    out = []
    for p in data.get("data", []):
        total = p.get("bytesTotal") or 0
        eta = p.get("eta") or 0
        note = ("terminé" if p.get("finished") else f"reste {eta // 3600}:{eta % 3600 // 60:02d}" if eta > 0
                else p.get("status") or ("en cours" if p.get("running") else "en attente"))
        out.append({"title": p.get("name", "?"), "from": "JDownloader", "size": total, "note": note,
                    "progress": round((p.get("bytesLoaded") or 0) / total, 3) if total else 0})
    return out


def downloads():
    cfg, items, errors = core.config(), [], []
    sources = [(app, lambda app=app: arr_queue(app)) for app in ("radarr", "sonarr") if cfg[app + "_url"]]
    if cfg["jd_url"]:
        sources.append(("JDownloader", lambda: jdownloader(cfg["jd_url"])))
    for name, read in sources:
        try:
            items += read()
        except (RuntimeError, KeyError, TypeError, AttributeError) as e:
            errors.append(f"{name.capitalize()} : {e}")
    return {"items": sorted(items, key=lambda i: (i["progress"] >= 1, -i["progress"])), "errors": errors}


# ---------- place disque ----------

def record_disks(cfg):
    """Une mesure par jour de la place libre, pour estimer la date de saturation."""
    today = datetime.date.today().isoformat()
    history = core._load("disks.json", {})
    if history.get("day") == today or not (cfg["radarr_url"] or cfg["sonarr_url"]):
        return
    found = library.disk()
    for d in found:
        points = history.setdefault("paths", {}).setdefault(d["path"], [])
        points.append([today, d["free"]])
        del points[:-60]
    if found:
        history["day"] = today
        core._save("disks.json", history)


def days_left(points, free, today=None):
    """Jours avant saturation au rythme des 30 derniers jours ; None si on ne peut pas le dire."""
    today = today or datetime.date.today()
    recent = [(datetime.date.fromisoformat(day), value) for day, value in points]
    recent = [(day, value) for day, value in recent if (today - day).days <= 30]
    if not recent:
        return None
    first_day, first_free = recent[0]
    span, used = (today - first_day).days, first_free - free
    if span < 7 or used <= 0:
        return None
    return int(free / (used / span))


def disks():
    history = core._load("disks.json", {}).get("paths", {})
    return [{**d, "days": days_left(history.get(d["path"], []), d["free"])} for d in library.disk()]


# ---------- sauvegarde ----------

def backup():
    files = {name: core._load(name, None) for name in FILES}
    return {"app": "plexnettoyeur", "version": 1, "date": time.strftime("%Y-%m-%d"),
            "files": {name: data for name, data in files.items() if data is not None}}


def auto_backup(cfg, keep=4):
    """Une sauvegarde par semaine dans /data/sauvegardes, les quatre dernières gardées."""
    folder = os.path.join(core.DATA_DIR, "sauvegardes")
    os.makedirs(folder, exist_ok=True)
    have = sorted(n for n in os.listdir(folder) if n.endswith(".json"))
    if have and time.time() - os.path.getmtime(os.path.join(folder, have[-1])) < 7 * 86400:
        return False
    data = backup()
    if not data["files"]:
        return False
    core._save(os.path.join("sauvegardes", time.strftime("%Y-%m-%d") + ".json"), data)
    for old in sorted(n for n in os.listdir(folder) if n.endswith(".json"))[:-keep]:
        os.remove(os.path.join(folder, old))
    return True


def restore(data):
    if not isinstance(data, dict) or data.get("app") != "plexnettoyeur" or not isinstance(data.get("files"), dict):
        raise RuntimeError("Ce fichier n'est pas une sauvegarde CinéMaison.")
    files = {n: v for n, v in data["files"].items() if n in FILES and isinstance(v, (dict, list))}
    if not files:
        raise RuntimeError("La sauvegarde est vide.")
    config = files.pop("config.json", None)
    if isinstance(config, dict):
        clean = {k: v for k, v in config.items()
                 if k in core.DEFAULTS and type(v) is type(core.DEFAULTS[k])}
        core._save("config.json", {**clean, "live": False})   # la suppression réelle se réactive à la main
    for name, value in files.items():
        core._save(name, value)
    library.forget_cache()
    return {"ok": True, "files": len(files) + bool(config)}
