"""Moteur : analyse Plex / Radarr / Sonarr / TMDB et suppression."""
import json
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from xml.etree import ElementTree

DATA_DIR = os.environ.get("DATA_DIR", "/data")
TMDB_URL = os.environ.get("TMDB_URL", "https://api.themoviedb.org/3")
APPS_DIR = os.environ.get("APPS_DIR", "/apps")
# grandes plateformes proposées en un geste : nom affiché -> noms possibles chez TMDB
BRANDS = {
    "Canal+": {"canal+"},
    "Prime Video": {"amazon prime video", "amazon prime video with ads"},
    "Netflix": {"netflix", "netflix standard with ads", "netflix basic with ads"},
    "Disney+": {"disney plus", "disney+"},
    "Apple TV+": {"apple tv", "apple tv+", "apple tv plus"},
    "Paramount+": {"paramount+", "paramount plus", "paramount plus premium",
                   "paramount plus essential", "paramount plus basic with ads"},
    "Max": {"max", "hbo max"},
    "OCS": {"ocs"},
    "Crunchyroll": {"crunchyroll"},
}
MY_PLATFORMS = ("Canal+", "Prime Video", "Apple TV+", "Paramount+", "OCS")   # pré-cochées
SECRETS = ("plex_token", "radarr_key", "sonarr_key", "tmdb_key", "family_code", "trakt_secret", "omdb_key", "youtube_key", "studio_code", "cf_token")

DEFAULTS = {
    "plex_url": "", "plex_token": "",
    "radarr_url": "", "radarr_key": "",
    "sonarr_url": "", "sonarr_key": "",
    "tmdb_key": "", "region": "FR", "providers": [],
    "rule_watched": True, "rule_streaming": True,
    "accounts": [],            # vide = compte propriétaire du token
    "watched_days": 7,         # délai après visionnage
    "grace_days": 7,           # délai entre détection et suppression auto
    "max_delete": 30,          # plafond par exécution
    "protect_label": "garder",
    "delete_unmanaged": False,  # fichiers hors Radarr/Sonarr, via Plex
    "live": False,             # False = simulation
    "auto": True, "auto_hours": 6,
    "ntfy_url": "",              # ex. https://ntfy.sh/mon-sujet-secret
    "providers_init": False,
    "skip_libraries": [],        # bibliothèques Plex à ne pas toucher
    "excluded_paths": "",        # un dossier par ligne (chemins vus par Plex)
    "apps_dir": "",              # vide = APPS_DIR
    "keep_rating": 8,            # abonnements : garder les titres notés au moins autant (0 = non)
    "streaming_days": 14,        # présence minimale sur une plateforme avant de proposer
    "allow_permanent": False,    # suppression réelle même sans corbeille Radarr / Sonarr
    "protect_kids": True,        # les titres jeunesse ne sont jamais proposés
    "family_code": "",           # second code : voir les films et demander à les garder
    "soon_collection": False,    # collection Plex « Bientôt supprimés »
    "radarr_profile": 0,         # ajout à Radarr : profil (0 = le premier)
    "radarr_root": "",           # et dossier (vide = le premier)
    "monthly_report": True,      # bilan mensuel par notification
    "trakt_id": "",              # application Trakt personnelle
    "trakt_secret": "",          # anciennes applications seulement
    "trakt_clean": False,        # un film vu sur Trakt compte comme vu pour le nettoyage
    "news_feeds": "https://www.allocine.fr/rss/news.xml\nhttps://www.ecranlarge.com/feed",
    "purchases_delete": False,   # supprimer du serveur les films achetés sur Apple TV
    "youtube_key": "",           # vidéos lore, théories et actus dans les fiches (API YouTube, gratuite)
    "omdb_key": "",              # notes Rotten Tomatoes et Metacritic (omdbapi.com, gratuit)
    "studio_code": "",           # code organisateur du Studio Quiz (vide : Studio fermé)
    "cf_token": "",              # jeton Cloudflare : adresse fixe du quiz
    "cf_account": "",            # identifiant du compte, si le jeton ne permet pas de le lire
    "jd_url": "",                # API locale de JDownloader (facultatif)
    "tv_url": "",                # programme TV au format XMLTV (vide = XML TV Fr)
    "tv_alerts": True,           # rappel avant un programme favori
    "cal_alerts": True,          # nouvel épisode, saison arrivée sur les abonnements
    "wish_alerts": True,         # ma liste : passage à la télé, arrivée dans un abonnement
    "gem_alerts": True,          # titres notés 8 et plus : ce soir ou nouveaux
    "weekly_report": True,       # résumé du vendredi
}
KIDS_GENRES = {"familial", "family", "famille", "jeunesse", "children", "kids", "enfants"}
KIDS_RATINGS = {"g", "tv-y", "tv-y7", "tv-g"}

lock = threading.Lock()      # une seule analyse/suppression à la fois
file_lock = threading.RLock()
_tmdb_cache = {}


def _load(name, default):
    try:
        with open(os.path.join(DATA_DIR, name), encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default


def _save(name, value):
    with file_lock:
        os.makedirs(DATA_DIR, exist_ok=True)
        path = os.path.join(DATA_DIR, name)
        fd = os.open(path + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(value, f, ensure_ascii=False, indent=1)
        os.replace(path + ".tmp", path)


def config():
    return {**DEFAULTS, **_load("config.json", {})}


def save_config(new):
    with file_lock:
        cfg = config()
        for key, default in DEFAULTS.items():
            if key not in new or (key in SECRETS and new[key] == "********"):
                continue
            value = new[key]
            if isinstance(default, bool):
                value = bool(value)
            elif isinstance(default, int):
                if str(value).strip() == "":
                    continue
                value = max(0, int(float(value)))
            elif isinstance(default, list):
                value = [int(v) for v in value]
            else:
                value = str(value).strip().rstrip("/")
            cfg[key] = value
        _save("config.json", cfg)


def _protections():
    """{clé: {"title", "ids"}} ; les anciennes entrées ne contenaient que le titre."""
    return {k: v if isinstance(v, dict) else {"title": v, "ids": []}
            for k, v in _load("protected.json", {}).items()}


def protected():
    return {k: v["title"] for k, v in _protections().items()}


def kept_keys():
    """Clés Plex et identifiants stables (TMDB, TVDB) de tout ce qui est gardé."""
    out = set()
    for key, entry in _protections().items():
        out.add(key)
        out.update(entry["ids"])
    return out


def stable_ids(kind, item, show=None):
    """Identifiants qui survivent à une reconstruction de la bibliothèque Plex."""
    base = show or item
    found = [(source, guid(base, source)) for source in ("tmdb", "tvdb", "imdb")]
    if kind == "movie":
        return [f"movie-{s}:{v}" for s, v in found if v and s != "tvdb"]
    if kind == "show":
        return [f"show-{s}:{v}" for s, v in found if v]
    number = f"{item.get('parentIndex', 0)}:{item.get('index', 0)}"
    return [f"ep-{s}:{v}:{number}" for s, v in found if v]


def resolve_ids(key):
    cfg = config()
    kind, _, rk = key.partition(":")
    if kind not in ("movie", "show", "ep") or not rk.isdigit() or not cfg["plex_url"]:
        return []
    plex = Plex(cfg)

    def metadata(number):
        return (plex.call(f"/library/metadata/{number}", includeGuids=1).get("Metadata") or [{}])[0]

    try:
        item = metadata(rk)
        show = metadata(item["grandparentRatingKey"]) if kind == "ep" and item.get("grandparentRatingKey") else None
        return stable_ids(kind, item, show)
    except (RuntimeError, KeyError):
        return []


def set_protected(key, title, on, ids=None):
    ids = resolve_ids(key) if ids is None else ids
    with file_lock:
        items = _protections()
        if on:
            items[key] = {"title": title, "ids": ids}
        else:
            entry = items.pop(key, None)
            gone = set(ids) | set(entry["ids"] if entry else [])
            items = {k: v for k, v in items.items() if not gone & set(v["ids"])}
        _save("protected.json", items)


def complete_protections():
    """Ajoute les identifiants stables aux protections qui n'en ont pas encore."""
    for key, entry in _protections().items():
        if not entry["ids"]:
            ids = resolve_ids(key)
            if ids:
                set_protected(key, entry["title"], True, ids)


def is_kept(item, kept):
    return (item["key"] in kept or bool(item.get("show_rk")) and "show:" + item["show_rk"] in kept
            or any(i in kept for i in item.get("ids", [])))


def for_kids(item):
    return (any(g.get("tag", "").lower() in KIDS_GENRES for g in item.get("Genre", []))
            or str(item.get("contentRating", "")).lower() in KIDS_RATINGS)


def log(message):
    with file_lock:
        lines = _load("log.json", [])
        lines.append(time.strftime("%d/%m %H:%M  ") + message)
        _save("log.json", lines[-500:])
    print(message, flush=True)


def logs():
    return _load("log.json", [])


def record(items):
    """Historique des suppressions réelles, pour le bilan mensuel."""
    if not items:
        return
    with file_lock:
        history = _load("history.json", [])
        history += [{"time": time.time(), "title": i["title"], "size": i["size"]} for i in items]
        _save("history.json", history[-2000:])


def last_scan():
    return _load("scan.json", {"time": None, "items": [], "notes": []})


def request(method, url, headers=None, body=None, params=None):
    if params:
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Accept": "application/json", **(headers or {})}
    if data:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            raw = resp.read()
    except urllib.error.HTTPError as e:
        # l'URL n'est pas reprise : elle peut contenir la clé TMDB
        if e.code in (401, 403):
            host = urllib.parse.urlsplit(url).netloc
            raise RuntimeError(f"{host} : clé refusée, vérifie-la dans les réglages") from None
        raise RuntimeError(f"{urllib.parse.urlsplit(url).path} : erreur HTTP {e.code}") from None
    except (urllib.error.URLError, OSError) as e:
        host = urllib.parse.urlsplit(url).netloc
        print(f"{host} : {getattr(e, 'reason', e)}", flush=True)   # détail dans le journal Docker
        raise RuntimeError(f"{host} injoignable : vérifie que le service répond et son adresse dans les réglages") from None
    try:
        return json.loads(raw) if raw.strip() else None
    except ValueError:
        host = urllib.parse.urlsplit(url).netloc
        raise RuntimeError(f"{host} : réponse inattendue (vérifie l'adresse)") from None


class Plex:
    def __init__(self, cfg):
        self.url, self.token = cfg["plex_url"], cfg["plex_token"]

    def call(self, path, method="GET", **params):
        data = request(method, self.url + path, {"X-Plex-Token": self.token}, params=params)
        return (data or {}).get("MediaContainer", {})

    def paged(self, path, **params):
        start, out = 0, []
        while True:
            page = self.call(path, **params, **{"X-Plex-Container-Start": start,
                                                "X-Plex-Container-Size": 500})
            batch = page.get("Metadata", [])
            out += batch
            start += len(batch)
            if not batch or start >= page.get("totalSize", start):
                return out


class Arr:
    def __init__(self, url, key):
        self.url, self.key = url, key

    def call(self, method, endpoint, body=None, **params):
        return request(method, f"{self.url}/api/v3/{endpoint}", {"X-Api-Key": self.key}, body, params)

    def protected_tag(self, label):
        for tag in self.call("GET", "tag"):
            if tag["label"].lower() == label.lower():
                return tag["id"]
        return None


def plural(count, one, many=None):
    """« 1 film », « 3 films »."""
    return f"{count} {(many or one + 's') if count > 1 else one}"


def tmdb(cfg, path, **params):
    key = cfg["tmdb_key"]
    headers = {}
    if key.startswith("eyJ"):          # jeton v4
        headers["Authorization"] = "Bearer " + key
    else:
        params["api_key"] = key
    return request("GET", TMDB_URL + path, headers, params=params)


def brand(name):
    return next((label for label, names in BRANDS.items() if name.lower() in names), "")


def preselect():
    """Coche une seule fois les abonnements de départ, dès que la clé TMDB est connue."""
    cfg = config()
    if not cfg["tmdb_key"] or cfg["providers"] or cfg["providers_init"]:
        return
    try:
        ids = [p["id"] for p in provider_list(cfg) if p["brand"] in MY_PLATFORMS]
    except (RuntimeError, KeyError) as e:
        log(f"TMDB : {e}")
        return
    save_config({"providers": ids, "providers_init": True})


def provider_list(cfg):
    out = {}
    for kind in ("movie", "tv"):
        data = tmdb(cfg, f"/watch/providers/{kind}", watch_region=cfg["region"], language="fr-FR")
        for p in data["results"]:
            logo = p.get("logo_path")
            out[p["provider_id"]] = (p["provider_name"], "https://image.tmdb.org/t/p/w92" + logo if logo else "")
    return sorted(({"id": i, "name": n, "brand": brand(n), "logo": logo} for i, (n, logo) in out.items()),
                  key=lambda p: p["name"].lower())


def streaming_on(cfg, path):
    """Noms des plateformes cochées qui proposent le titre par abonnement."""
    cache_key = (cfg["region"], path)
    hit = _tmdb_cache.get(cache_key)
    if not hit or time.time() - hit[0] > 86400:
        data = tmdb(cfg, path + "/watch/providers")
        flat = data.get("results", {}).get(cfg["region"], {}).get("flatrate", [])
        hit = _tmdb_cache[cache_key] = (time.time(), flat)
    return [p["provider_name"] for p in hit[1] if p["provider_id"] in cfg["providers"]]


def guid(item, source):
    for g in item.get("Guid", []):
        if g.get("id", "").startswith(source + "://"):
            value = g["id"].split("://", 1)[1].split("?")[0]
            if source == "imdb":
                return value or None
            return int(value) if value.isdigit() else None
    return None


def files_of(item):
    return [p["file"] for m in item.get("Media", []) for p in m.get("Part", []) if p.get("file")]


def same_file(plex_path, sonarr_file):
    """Les racines diffèrent entre conteneurs, pas le chemin à partir du dossier de la série."""
    relative = (sonarr_file.get("relativePath") or "").replace("\\", "/")
    return bool(relative) and plex_path.replace("\\", "/").endswith("/" + relative)


def describe(item, show=None):
    base = show or item
    minutes = int(item.get("duration", 0) / 60000)
    return {"rk": str(item["ratingKey"]), "show_rk": str(show["ratingKey"]) if show else "",
            "thumb": base.get("thumb", ""), "year": base.get("year"), "minutes": minutes,
            "rating": item.get("audienceRating") or base.get("audienceRating") or base.get("rating"),
            "genres": [g["tag"] for g in base.get("Genre", [])][:3],
            "episode": item.get("title", "") if show else "",
            "summary": (item.get("summary") or base.get("summary") or "")[:300]}


def details(key):
    """Fiche complète : Plex d'abord, TMDB pour ce qui manque."""
    item = next((i for i in last_scan()["items"] if i["key"] == key), None)
    if not item:
        raise RuntimeError("Titre absent de la dernière analyse.")
    cfg = config()
    plex = Plex(cfg)

    def metadata(rk):
        return (plex.call(f"/library/metadata/{rk}", includeGuids=1).get("Metadata") or [{}])[0]

    ep = metadata(item["rk"])
    base = metadata(item["show_rk"]) if item["show_rk"] else ep
    out = {"title": item["title"], "name": base.get("title", item["title"]), "year": base.get("year"),
           "tagline": base.get("tagline", ""), "summary": base.get("summary", ""),
           "episode": ep.get("title", "") if item["show_rk"] else "",
           "episode_summary": ep.get("summary", "") if item["show_rk"] else "",
           "minutes": item["minutes"], "rating": item["rating"],
           "genres": [g["tag"] for g in base.get("Genre", [])],
           "directors": [d["tag"] for d in ep.get("Director", [])],
           "studio": base.get("studio", ""), "certificate": base.get("contentRating", ""),
           "art": base.get("art", ""), "poster": base.get("thumb", ""),
           "still": ep.get("thumb", "") if item["show_rk"] else "",
           "cast": [{"name": r["tag"], "role": r.get("role", ""), "photo": r.get("thumb", "")}
                    for r in base.get("Role", [])[:15]],
           "files": files_of(ep), "reasons": item["reasons"], "size": item["size"]}
    tmdb_id = guid(base, "tmdb")
    out["tmdb_id"], out["type"] = tmdb_id, "tv" if item["show_rk"] else "movie"
    if cfg["tmdb_key"] and tmdb_id and not (out["summary"] and out["cast"]):
        try:
            kind = "tv" if item["show_rk"] else "movie"
            data = tmdb(cfg, f"/{kind}/{tmdb_id}", language="fr-FR", append_to_response="credits")
            out["summary"] = out["summary"] or data.get("overview", "")
            image = "https://image.tmdb.org/t/p/"
            out["cast"] = out["cast"] or [
                {"name": p["name"], "role": p.get("character", ""),
                 "photo": image + "w185" + p["profile_path"] if p.get("profile_path") else ""}
                for p in data.get("credits", {}).get("cast", [])[:15]]
        except RuntimeError:
            pass                              # la fiche Plex suffit
    return out


def check_services():
    cfg = config()

    def test(label, url, call):
        if not url:
            return {"name": label, "ok": False, "info": "non configuré"}
        try:
            return {"name": label, "ok": True, "info": call()}
        except (RuntimeError, KeyError, TypeError, ValueError) as e:
            return {"name": label, "ok": False, "info": str(e)}

    def arr(app):
        status = Arr(cfg[app + "_url"], cfg[app + "_key"]).call("GET", "system/status")
        return "version " + str(status.get("version", "?"))

    return [
        test("Plex", cfg["plex_url"], lambda: plural(len(Plex(cfg).call('/library/sections')['Directory']), "bibliothèque")),
        test("Radarr", cfg["radarr_url"], lambda: arr("radarr")),
        test("Sonarr", cfg["sonarr_url"], lambda: arr("sonarr")),
        test("TMDB", cfg["tmdb_key"], lambda: tmdb(cfg, "/configuration") and "clé acceptée"),
    ]


def libraries():
    sections = Plex(config()).call("/library/sections").get("Directory", [])
    return [{"id": int(s["key"]), "name": s.get("title", s["key"]),
             "folders": [x["path"] for x in s.get("Location", [])]}
            for s in sections if s["type"] in ("movie", "show")]


def arr_client(app):
    cfg = config()
    if app not in ("radarr", "sonarr") or not cfg[app + "_url"]:
        raise RuntimeError("Service non configuré.")
    return Arr(cfg[app + "_url"], cfg[app + "_key"])


def missing_bins(cfg):
    """Services configurés dont la suppression serait définitive."""
    out = []
    for app in ("radarr", "sonarr"):
        if cfg[app + "_url"]:
            try:
                media = Arr(cfg[app + "_url"], cfg[app + "_key"]).call("GET", "config/mediamanagement")
                if not media.get("recycleBin"):
                    out.append(app.capitalize())
            except (RuntimeError, TypeError, AttributeError):
                out.append(app.capitalize() + " (injoignable)")
    return out


def recycle_bin(app, path=None):
    """Lit, ou règle si `path` est fourni, la corbeille de Radarr / Sonarr."""
    client = arr_client(app)
    media = client.call("GET", "config/mediamanagement")
    if path is not None:
        media["recycleBin"] = path
        client.call("PUT", f"config/mediamanagement/{media['id']}", media)
        log(f"Corbeille {app.capitalize()} : {path or 'désactivée'}")
    return media.get("recycleBin", "")


def folders(app, path):
    data = arr_client(app).call("GET", "filesystem", path=path or "/", includeFiles="false")
    return {"parent": data.get("parent"),
            "folders": [{"name": d["name"], "path": d["path"]} for d in data.get("directories", [])]}


def search(query):
    """Recherche de films et séries (TMDB), pour l'onglet « Où le voir ? »."""
    cfg = config()
    if not cfg["tmdb_key"]:
        raise RuntimeError("Saisis la clé TMDB dans les réglages.")
    if not query.strip():
        return []
    data = tmdb(cfg, "/search/multi", query=query.strip(), language="fr-FR", include_adult="false")
    results = data.get("results", [])
    if results and results[0].get("media_type") == "person":     # sa filmographie
        credits = tmdb(cfg, f"/person/{results[0]['id']}/combined_credits", language="fr-FR")
        jobs = credits.get("cast", []) + [x for x in credits.get("crew", []) if x.get("job") == "Director"]
        films = {(x.get("media_type"), x["id"]): x for x in jobs}
        results = sorted(films.values(), key=lambda x: x.get("vote_count", 0), reverse=True) + results[1:]
    return [r for r in results if r.get("media_type") in ("movie", "tv")][:30]


def where(kind, tmdb_id):
    """Offres légales dans le pays choisi et présence sur le serveur."""
    if kind not in ("movie", "tv"):
        raise RuntimeError("Type inconnu.")
    cfg = config()
    tmdb_id = int(tmdb_id)
    data = tmdb(cfg, f"/{kind}/{tmdb_id}/watch/providers")
    offers = data.get("results", {}).get(cfg["region"], {})

    def names(*groups, mine=None):
        return sorted({p["provider_name"] for g in groups for p in offers.get(g, [])
                       if mine is None or (p["provider_id"] in cfg["providers"]) == mine})

    info = tmdb(cfg, f"/{kind}/{tmdb_id}", language="fr-FR", append_to_response="external_ids")
    return {"included": names("flatrate", mine=True), "other": names("flatrate", mine=False),
            "free": names("free", "ads"), "rent": names("rent"), "buy": names("buy"),
            "server": on_server(cfg, kind, tmdb_id, info)}


def on_server(cfg, kind, tmdb_id, info):
    """True / False, ou None si aucun service n'a pu répondre."""
    answered = False
    try:                                   # Radarr / Sonarr : identification sûre
        if kind == "movie" and cfg["radarr_url"]:
            found = arr_client("radarr").call("GET", "movie", tmdbId=tmdb_id)
            answered = True
            if any(m.get("tmdbId") == tmdb_id and m.get("hasFile") for m in found):
                return True
        tvdb_id = info.get("external_ids", {}).get("tvdb_id")
        if kind == "tv" and tvdb_id and cfg["sonarr_url"]:
            found = arr_client("sonarr").call("GET", "series", tvdbId=tvdb_id)
            answered = True
            if any(s.get("tvdbId") == tvdb_id and s.get("statistics", {}).get("episodeFileCount")
                   for s in found):
                return True
    except RuntimeError:
        pass
    try:                                   # Plex : voit aussi les fichiers JDownloader
        if cfg["plex_url"]:
            wanted = {str(info.get(k, "")).casefold()
                      for k in ("title", "name", "original_title", "original_name")} - {""}
            year = (info.get("release_date") or info.get("first_air_date") or "")[:4]
            plex_type = "movie" if kind == "movie" else "show"
            for title in [info.get("title") or info.get("name", "")]:
                for m in Plex(cfg).call("/search", query=title).get("Metadata", []):
                    if (m.get("type") == plex_type and str(m.get("title", "")).casefold() in wanted
                            and str(m.get("year", "")) == year):
                        return True
            answered = True
    except RuntimeError:
        pass
    return False if answered else None


class Scanner:
    def __init__(self, cfg):
        self.cfg = cfg
        self.plex = Plex(cfg)
        self.radarr = Arr(cfg["radarr_url"], cfg["radarr_key"]) if cfg["radarr_url"] else None
        self.sonarr = Arr(cfg["sonarr_url"], cfg["sonarr_key"]) if cfg["sonarr_url"] else None
        self.notes = set()
        self.items = []
        self.history = None
        self.seen_on_trakt = None
        self.since = _load("streaming.json", {})

    def trakt_movies(self):
        if self.seen_on_trakt is None:
            import trakt                # trakt s'appuie sur ce module
            self.seen_on_trakt = trakt.movies(self.cfg)
        return self.seen_on_trakt

    def load_history(self):
        self.history = []
        for account in self.cfg["accounts"]:
            seen = {}
            for h in self.plex.paged("/status/sessions/history/all", accountID=account):
                rk = str(h.get("ratingKey"))
                seen[rk] = max(seen.get(rk, 0), h.get("viewedAt", 0))
            self.history.append(seen)

    def watched(self, item):
        """Vrai si vu (par tous les comptes cochés) depuis assez longtemps."""
        if not self.cfg["rule_watched"]:
            return False
        if self.cfg["trakt_clean"] and item.get("type") == "movie":
            when = self.trakt_movies().get(str(guid(item, "tmdb")))
            if when and time.time() - when >= self.cfg["watched_days"] * 86400:
                return True
        if self.cfg["accounts"]:
            times = [h.get(str(item["ratingKey"])) for h in self.history]
            if not all(times):
                return False
            when = max(times)
        else:
            if not item.get("viewCount"):
                return False
            when = item.get("lastViewedAt", 0)
        return time.time() - when >= self.cfg["watched_days"] * 86400

    def on_streaming(self, path, title="", rating=None):
        if not (self.cfg["rule_streaming"] and self.cfg["tmdb_key"] and self.cfg["providers"]):
            return []
        try:
            found = streaming_on(self.cfg, path)
        except RuntimeError as e:
            # dans le doute, on garde
            self.notes.add(f"TMDB : {e} (titres concernés conservés)")
            return []
        if not found:
            self.since.pop(path, None)
            return []
        first = self.since.setdefault(path, time.time())
        if self.cfg["keep_rating"] and rating and rating >= self.cfg["keep_rating"]:
            self.notes.add(f"Bien noté ({rating:.1f}), gardé malgré l'abonnement : {title}")
            return []
        if time.time() - first < self.cfg["streaming_days"] * 86400:
            self.notes.add(f"Sur une plateforme depuis peu, gardé pour l'instant : {title}")
            return []
        return found

    def protected_ids(self, section, plex_type):
        """ratingKey des éléments portant le label Plex de protection."""
        label = self.cfg["protect_label"].lower()
        for d in self.plex.call(f"/library/sections/{section}/label", type=plex_type).get("Directory", []):
            if label and d.get("title", "").lower() == label:
                return {str(m["ratingKey"]) for m in self.plex.paged(
                    f"/library/sections/{section}/all", type=plex_type, label=d["key"])}
        return set()

    def reasons(self, item, providers):
        out = []
        if self.watched(item):
            out.append("Vu")
        if providers:
            out.append("Disponible : " + ", ".join(sorted(providers)))
        return out

    def excluded(self, paths):
        folders = [f.strip().rstrip("/") for f in self.cfg["excluded_paths"].splitlines() if f.strip()]
        return any(p == f or p.startswith(f + "/") for p in paths for f in folders)

    def add(self, key, kind, title, reasons, size, action, meta):
        self.items.append({"key": key, "kind": kind, "title": title, "reasons": reasons,
                           "size": size, "action": action, **meta})

    def scan(self):
        if not (self.cfg["plex_url"] and self.cfg["plex_token"]):
            raise RuntimeError("Plex n'est pas configuré (URL et token).")
        if self.cfg["accounts"]:
            self.load_history()
        sections = self.plex.call("/library/sections").get("Directory", [])
        movies = self.radarr_index()
        series = self.sonarr_index()
        playing = self.plex.call("/status/sessions").get("Metadata", [])
        self.playing = {str(m.get("ratingKey")) for m in playing}
        for section in sections:
            if int(section["key"]) in self.cfg["skip_libraries"]:
                continue
            if section["type"] == "movie":
                self.scan_movies(section["key"], movies)
            elif section["type"] == "show":
                self.scan_shows(section["key"], series)
        _save("streaming.json", self.since)
        return self.items

    def radarr_index(self):
        if not self.radarr:
            return {}
        tag = self.radarr.protected_tag(self.cfg["protect_label"])
        return {m["tmdbId"]: {**m, "protected": tag in m.get("tags", [])}
                for m in self.radarr.call("GET", "movie")}

    def sonarr_index(self):
        if not self.sonarr:
            return {}
        tag = self.sonarr.protected_tag(self.cfg["protect_label"])
        return {s["tvdbId"]: {**s, "protected": tag in s.get("tags", [])}
                for s in self.sonarr.call("GET", "series")}

    def scan_movies(self, section, radarr):
        keep = self.protected_ids(section, 1)
        self.bought = ({i["id"] for i in _load("purchases.json", {"items": []})["items"] if i["type"] == "movie"}
                       if self.cfg["purchases_delete"] else set())
        for m in self.plex.paged(f"/library/sections/{section}/all", type=1, includeGuids=1):
            rk = str(m["ratingKey"])
            if rk in keep or rk in self.playing or m.get("viewOffset") or self.excluded(files_of(m)):
                continue                              # protégé ou lecture en cours
            tmdb_id = guid(m, "tmdb")
            if self.radarr and not tmdb_id:
                self.notes.add(f"Non identifié par Plex, conservé : {m['title']}")
                continue
            managed = radarr.get(tmdb_id)
            if managed and managed["protected"]:
                continue
            if self.cfg["protect_kids"] and for_kids(m):
                continue
            rating = ((managed or {}).get("ratings", {}).get("imdb", {}).get("value")
                      or m.get("audienceRating"))
            reasons = self.reasons(m, self.on_streaming(f"/movie/{tmdb_id}", m["title"], rating)
                                   if tmdb_id else [])
            if tmdb_id in self.bought:
                reasons.append("Acheté sur Apple TV")
            if not reasons:
                continue
            title = f"{m['title']} ({m.get('year', '?')})"
            copy = managed and managed.get("movieFile")
            if copy and any(same_file(path, copy) for path in files_of(m)):
                f = managed["movieFile"]
                self.add(f"movie:{rk}", "film", title, reasons, f.get("size", 0),
                         {"type": "radarr", "movie": managed["id"], "file": f["id"]},
                         {**describe(m), "ids": stable_ids("movie", m), "section": section})
            elif self.cfg["delete_unmanaged"]:
                size = sum(p.get("size", 0) for x in m.get("Media", []) for p in x.get("Part", []))
                self.add(f"movie:{rk}", "film", title, reasons, size,
                         {"type": "plex", "ratingKey": rk, "section": section},
                         {**describe(m), "ids": stable_ids("movie", m), "section": section})
            else:
                self.notes.add(f"Hors Radarr, conservé : {title}")

    def tv_tmdb_id(self, show, tvdb_id):
        found = guid(show, "tmdb")
        if found or not tvdb_id or not self.cfg["tmdb_key"]:
            return found
        try:
            res = tmdb(self.cfg, f"/find/{tvdb_id}", external_source="tvdb_id")["tv_results"]
        except RuntimeError as e:
            self.notes.add(f"TMDB : {e}")
            return None
        return res[0]["id"] if res else None

    def scan_shows(self, section, sonarr):
        keep_shows = self.protected_ids(section, 2)
        keep_eps = self.protected_ids(section, 4)
        shows = {str(s["ratingKey"]): s for s in
                 self.plex.paged(f"/library/sections/{section}/all", type=2, includeGuids=1)}
        episodes = {}
        for e in self.plex.paged(f"/library/sections/{section}/all", type=4):
            episodes.setdefault(str(e.get("grandparentRatingKey")), []).append(e)

        for show_key, eps in episodes.items():
            show = shows.get(show_key)
            if not show or show_key in keep_shows:
                continue
            tvdb_id = guid(show, "tvdb")
            if self.sonarr and not tvdb_id:
                self.notes.add(f"Non identifié par Plex, conservé : {show['title']}")
                continue
            managed = sonarr.get(tvdb_id)
            if managed and managed["protected"]:
                continue
            if self.cfg["protect_kids"] and for_kids(show):
                continue
            tmdb_id = self.tv_tmdb_id(show, tvdb_id)
            seasons = {}

            def verdict(ep):
                rk = str(ep["ratingKey"])
                if rk in keep_eps or rk in self.playing or ep.get("viewOffset") or self.excluded(files_of(ep)):
                    return []
                n = ep.get("parentIndex")
                if n not in seasons:
                    # disponibilité vérifiée saison par saison ; spéciaux ignorés
                    seasons[n] = (self.on_streaming(f"/tv/{tmdb_id}/season/{n}",
                                                    f"{show['title']} saison {n}",
                                                    show.get("audienceRating"))
                                  if tmdb_id and n else [])
                return self.reasons(ep, seasons[n])

            self.scan_episodes(section, show, eps, managed, verdict)

    def scan_episodes(self, section, show, eps, managed, verdict):
        # rapprochement par chemin relatif : insensible aux écarts de numérotation
        sonarr_files, by_file = [], {}
        if managed:
            sonarr_files = self.sonarr.call("GET", "episodefile", seriesId=managed["id"])
            for e in self.sonarr.call("GET", "episode", seriesId=managed["id"]):
                by_file.setdefault(e.get("episodeFileId"), []).append(e)

        groups = {}                                  # fichier -> épisodes Plex qu'il contient
        for ep in eps:
            for path in files_of(ep):
                groups.setdefault(path, []).append(ep)

        done = set()
        for path, members in sorted(groups.items()):
            verdicts = [verdict(e) for e in members]
            if not all(verdicts):                    # un épisode du fichier à garder
                continue
            matches = [x for x in sonarr_files if same_file(path, x)]
            if len(matches) > 1:
                longest = max(len(x.get("relativePath", "")) for x in matches)
                matches = [x for x in matches if len(x.get("relativePath", "")) == longest]
            f = matches[0] if len(matches) == 1 else None
            first = members[0]
            label = "-".join(f"E{e.get('index', 0):02d}" for e in members)
            title = f"{show['title']} S{first.get('parentIndex', 0):02d}{label}"
            reasons = sorted({r for v in verdicts for r in v})
            if f:
                linked = by_file.get(f["id"], [])
                if len(linked) > len(members):       # Plex ne voit pas tout le fichier
                    continue
                if f["id"] in done:
                    continue
                done.add(f["id"])
                self.add(f"ep:{first['ratingKey']}", "série", title, reasons, f.get("size", 0),
                         {"type": "sonarr", "file": f["id"], "episodes": [e["id"] for e in linked]},
                         self.meta(first, show, members))
            elif self.cfg["delete_unmanaged"]:
                if any(len(files_of(e)) > 1 for e in members):
                    self.notes.add(f"Plusieurs versions hors Sonarr, conservé : {title}")
                    continue
                size = sum(p.get("size", 0) for x in first.get("Media", [])
                           for p in x.get("Part", []) if p.get("file") == path)
                self.add(f"ep:{first['ratingKey']}", "série", title, reasons, size,
                         {"type": "plex", "ratingKey": str(first["ratingKey"]), "section": section},
                         self.meta(first, show, members))
            else:
                self.notes.add(f"Hors Sonarr, conservé : {title}")

    @staticmethod
    def meta(first, show, members):
        ids = stable_ids("show", show)
        for e in members:
            ids += stable_ids("ep", e, show)
        return {**describe(first, show), "ids": ids}

    def delete(self, item):
        a = item["action"]
        if a["type"] == "radarr":
            # d'abord ne plus surveiller, sinon Radarr retélécharge
            self.radarr.call("PUT", "movie/editor", {"movieIds": [a["movie"]], "monitored": False})
            self.radarr.call("DELETE", f"moviefile/{a['file']}")
        elif a["type"] == "sonarr":
            self.sonarr.call("PUT", "episode/monitor",
                             {"episodeIds": a["episodes"], "monitored": False})
            self.sonarr.call("DELETE", f"episodefile/{a['file']}")
        else:
            self.plex.call(f"/library/metadata/{a['ratingKey']}", method="DELETE")


def _scan(cfg):
    import foryou                       # retient ce qui est vu avant qu'un fichier disparaisse
    foryou.everything(cfg)
    complete_protections()
    scanner = Scanner(cfg)
    items = scanner.scan()
    now = time.time()
    pending = _load("pending.json", {})
    kept = kept_keys()
    items = [i for i in items if not is_kept(i, kept)]
    pending = {i["key"]: pending.get(i["key"], now) for i in items}
    for i in items:
        wait = cfg["grace_days"] * 86400 - (now - pending[i["key"]])
        i["days_left"] = max(0, -int(-wait // 86400))
    items.sort(key=lambda i: (pending[i["key"]], i["title"]))
    _save("pending.json", pending)
    try:
        soon_collection(cfg, scanner.plex, items)
    except (RuntimeError, KeyError) as e:             # jamais bloquant
        scanner.notes.add(f"Collection « {SOON} » non mise à jour : {e}")
    _save("scan.json", {"time": time.strftime("%d/%m/%Y %H:%M"), "items": items,
                        "notes": sorted(scanner.notes)[:200]})
    return scanner, items


SOON = "Bientôt supprimés"


def soon_collection(cfg, plex, items):
    """Tient à jour, dans Plex, la liste des films que le prochain nettoyage emportera."""
    ours = _load("soon.json", {})          # section -> identifiant des collections créées ici
    wanted = {}
    if cfg["live"] and cfg["auto"] and cfg["soon_collection"]:
        for i in items:
            if i["key"].startswith("movie:") and i.get("section"):
                wanted.setdefault(str(i["section"]), []).append(i["key"].split(":", 1)[1])
    if not wanted and not ours:
        return
    machine = plex.call("/identity")["machineIdentifier"]
    uri = lambda ids: f"server://{machine}/com.plexapp.plugins.library/library/metadata/{','.join(ids)}"
    for section in sorted(set(ours) | set(wanted)):
        existing = {str(x["ratingKey"]): x for x in
                    plex.call(f"/library/sections/{section}/collections").get("Metadata", [])}
        key = ours.get(section)
        if key not in existing:
            key = None
            ours.pop(section, None)
        ids = wanted.get(section, [])
        if not ids:
            if key:                        # supprime la collection, jamais les films
                plex.call(f"/library/collections/{key}", method="DELETE")
                ours.pop(section)
        elif not key:
            made = plex.call("/library/collections", method="POST", type=1, title=SOON, smart=0,
                             sectionId=section, uri=uri(ids)).get("Metadata", [])
            if made:
                ours[section] = str(made[0]["ratingKey"])
        else:
            current = {str(m["ratingKey"]) for m in
                       plex.call(f"/library/collections/{key}/children").get("Metadata", [])}
            added = [i for i in ids if i not in current]
            if added:
                plex.call(f"/library/collections/{key}/items", method="PUT", uri=uri(added))
            for gone in current - set(ids):
                plex.call(f"/library/collections/{key}/items/{gone}", method="DELETE")
    _save("soon.json", ours)


def monthly_report(cfg):
    """Une notification par mois : ce qui a été libéré et ce qui attend."""
    month = time.strftime("%Y-%m")
    previous = _load("report.json", "")
    if previous == month:
        return False
    _save("report.json", month)
    if not previous or not cfg["monthly_report"] or not cfg["ntfy_url"]:
        return False                        # pas de bilan le jour de l'installation
    gone = [h for h in _load("history.json", [])
            if time.strftime("%Y-%m", time.localtime(h["time"])) == previous]
    waiting = last_scan()["items"]
    return notify(cfg, "CinéMaison : bilan du mois",
                  f"{plural(len(gone), 'suppression')}, {sum(h['size'] for h in gone) / 1e9:.1f} Go libérés.\n"
                  f"{plural(len(waiting), 'titre')} en attente, {sum(i['size'] for i in waiting) / 1e9:.1f} Go.")


def radarr_options():
    client = arr_client("radarr")
    return {"profiles": [{"id": p["id"], "name": p["name"]} for p in client.call("GET", "qualityprofile")],
            "roots": [r["path"] for r in client.call("GET", "rootfolder")]}


def radarr_add(tmdb_id):
    """Ajoute un film à Radarr et lance sa recherche."""
    cfg, client, tmdb_id = config(), arr_client("radarr"), int(tmdb_id)
    if client.call("GET", "movie", tmdbId=tmdb_id):
        raise RuntimeError("Ce film est déjà dans Radarr.")
    movie = client.call("GET", "movie/lookup/tmdb", tmdbId=tmdb_id)
    options = radarr_options()
    profile = cfg["radarr_profile"] or (options["profiles"] or [{}])[0].get("id")
    root = cfg["radarr_root"] or (options["roots"] or [""])[0]
    if not (movie and profile and root):
        raise RuntimeError("Radarr n'a ni profil de qualité ni dossier configuré.")
    client.call("POST", "movie", {**movie, "qualityProfileId": profile, "rootFolderPath": root,
                                  "monitored": True, "addOptions": {"searchForMovie": True}})
    log(f"Ajouté à Radarr : {movie.get('title', tmdb_id)}")
    return {"ok": True, "title": movie.get("title", "")}


def notify(cfg, title, message):
    if not cfg["ntfy_url"].startswith(("http://", "https://")):
        return False
    req = urllib.request.Request(cfg["ntfy_url"], data=message.encode(), method="POST",
                                 headers={"Title": title})
    try:
        urllib.request.urlopen(req, timeout=20).close()
        return True
    except (urllib.error.URLError, OSError) as e:
        log(f"Notification non envoyée : {getattr(e, 'reason', e)}")
        return False


def names(items):
    text = "\n".join(i["title"] for i in items[:8])
    return text + (f"\n… et {plural(len(items) - 8, 'autre')}" if len(items) > 8 else "")


def detect(host):
    """Lit les clés dans les dossiers CasaOS (montés en lecture seule) et vérifie chaque service."""
    found, cfg, new = [], config(), {}
    skip = {"metadata", "media", "cache", "mediacover", "logs", "backups", "codecs", "crash reports"}
    apps = cfg["apps_dir"] or APPS_DIR
    for root, dirs, files in os.walk(apps):
        depth = root[len(apps):].count(os.sep)
        dirs[:] = [] if depth >= 7 else [d for d in dirs if d.lower() not in skip]
        for name in files:
            if name not in ("config.xml", "Preferences.xml"):
                continue
            try:
                xml = ElementTree.parse(os.path.join(root, name)).getroot()
                if name == "Preferences.xml":
                    token = xml.get("PlexOnlineToken")
                    if not token or cfg["plex_token"] or "plex_token" in new:
                        continue
                    url = f"http://{host}:32400"
                    Plex({"plex_url": url, "plex_token": token}).call("/library/sections")
                    new.update(plex_url=url, plex_token=token)
                    found.append("Plex")
                else:
                    key, port = xml.findtext("ApiKey"), xml.findtext("Port")
                    label = (xml.findtext("InstanceName") or "") + root[len(apps):]
                    for app in ("radarr", "sonarr"):
                        if app in label.lower() and key and port and not cfg[app + "_key"] \
                                and app + "_key" not in new:
                            base = (xml.findtext("UrlBase") or "").strip("/")
                            url = f"http://{host}:{int(port)}" + (f"/{base}" if base else "")
                            Arr(url, key).call("GET", "system/status")
                            new.update({app + "_url": url, app + "_key": key})
                            found.append(app.capitalize())
            except (OSError, ValueError, RuntimeError, ElementTree.ParseError):
                continue
    if new:
        save_config(new)
        log("Détection automatique : " + ", ".join(found))
    return found


def run(keys=None, scheduled=False):
    """Analyse, puis supprime : la sélection `keys`, ou en mode planifié les éléments mûrs."""
    with lock:
        preselect()
        cfg = config()
        try:
            scanner, items = _scan(cfg)
        except Exception as e:
            log(f"Analyse interrompue, rien n'a été supprimé : {e}")
            if scheduled and _load("error.json", "") != str(e):   # une seule alerte par panne
                notify(cfg, "CinéMaison : analyse en echec", str(e))
            _save("error.json", str(e))
            raise
        _save("error.json", "")
        fresh = []
        if scheduled:                    # une analyse manuelle ne "consomme" pas l'alerte
            seen = set(_load("notified.json", []))
            fresh = [i for i in items if i["key"] not in seen]
            _save("notified.json", [i["key"] for i in items])
        if fresh:
            when = (f"Suppression automatique dans {cfg['grace_days']} j."
                    if cfg["live"] and cfg["auto"] else "Rien n'est supprimé sans toi.")
            notify(cfg, f"CinéMaison : {len(fresh)} nouveau(x)", names(fresh) + "\n" + when)
        log(f"Analyse terminée : {len(items)} élément(s) candidat(s).")
        if keys is not None:
            targets = [i for i in items if i["key"] in keys]
            if len(targets) < len(keys):
                log(f"{len(keys) - len(targets)} titre(s) sélectionné(s) ne remplissent plus les critères.")
        elif scheduled:
            targets = [i for i in items if i["days_left"] == 0]
        else:
            return
        if not cfg["live"]:
            log(f"SIMULATION : {len(targets)} élément(s) auraient été supprimés.")
            return
        if len(targets) > cfg["max_delete"]:
            log(f"Plafond atteint : {cfg['max_delete']} suppressions sur {len(targets)}.")
            targets = targets[:cfg["max_delete"]]
        removed, sections, done = set(), set(), []
        for i in targets:
            if is_kept(i, kept_keys()):
                continue
            try:
                scanner.delete(i)
                removed.add(i["key"])
                done.append(i)
                sections.add(i["action"].get("section"))
                log(f"Supprimé : {i['title']} ({' · '.join(i['reasons'])})")
            except Exception as e:
                log(f"Échec pour {i['title']} : {e}")
        for s in sections - {None}:
            try:
                scanner.plex.call(f"/library/sections/{s}/refresh")
            except Exception:
                pass
        if done:
            freed = sum(i["size"] for i in done) / 1e9
            record(done)
            notify(cfg, f"CinéMaison : {plural(len(done), 'supprimé')}, {freed:.1f} Go", names(done))
        data = last_scan()
        data["items"] = [i for i in data["items"] if i["key"] not in removed]
        _save("scan.json", data)
