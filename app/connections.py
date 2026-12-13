"""Toutes les connexions au même endroit : les tester, puis tout synchroniser."""
import time

import cache
import core
import household
import library
import news
import relay
import trakt
import tv

NAMES = {"plex": "Plex", "radarr": "Radarr", "sonarr": "Sonarr", "tmdb": "TMDB", "trakt": "Trakt",
         "youtube": "YouTube", "omdb": "OMDb", "jdownloader": "JDownloader", "tv": "Programme TV",
         "news": "Actualités", "ntfy": "Notifications", "cloudflare": "Adresse fixe du quiz"}


def plex(cfg):
    if not cfg["plex_url"]:
        return None
    return core.plural(len(core.Plex(cfg).call("/library/sections")["Directory"]), "bibliothèque")


def arr(cfg, app):
    if not cfg[app + "_url"]:
        return None
    status = core.Arr(cfg[app + "_url"], cfg[app + "_key"]).call("GET", "system/status")
    return "version " + str(status.get("version", "?"))


def tmdb(cfg):
    if not cfg["tmdb_key"]:
        return None
    core.tmdb(cfg, "/configuration")
    return "clé acceptée"


def youtube(cfg):
    if not cfg["youtube_key"]:
        return None
    # lecture à 1 unité de quota : une recherche en coûterait une des 100 du jour
    core.request("GET", "https://www.googleapis.com/youtube/v3/videos",
                 params={"key": cfg["youtube_key"], "part": "id", "chart": "mostPopular", "maxResults": 1})
    return "clé acceptée"


def omdb(cfg):
    if not cfg["omdb_key"]:
        return None
    data = core.request("GET", "https://www.omdbapi.com/", params={"apikey": cfg["omdb_key"], "i": "tt0111161"})
    if (data or {}).get("Response") != "True":
        raise RuntimeError((data or {}).get("Error") or "réponse inattendue")
    return "clé acceptée"


def watched_on_trakt(cfg):
    if not cfg["trakt_id"]:
        return None
    access = trakt.token(cfg)
    status, _ = trakt.call(f"{trakt.API}/users/settings", token=access, client=cfg["trakt_id"])
    if status != 200:
        raise RuntimeError(f"Trakt répond par une erreur {status}")
    return "compte connecté"


def jdownloader(cfg):
    if not cfg["jd_url"]:
        return None
    return core.plural(len(household.jdownloader(cfg["jd_url"])), "téléchargement")


def guide(cfg, fresh):
    if fresh:
        tv.refresh(force=True)
    data = tv.load()
    if data.get("error"):
        raise RuntimeError("téléchargement impossible : " + data["error"])
    if not data.get("programs"):
        return None
    when = time.strftime("%d/%m à %H:%M", time.localtime(data["time"]))
    return f"{core.plural(len(data['programs']), 'programme')}, mis à jour le {when}"


def feeds(cfg):
    found = news.latest()
    if not found["feeds"]:
        return None
    if found["failed"]:
        raise RuntimeError(f"{found['failed']} flux sur {found['feeds']} ne répondent pas")
    return core.plural(len(found["items"]), "article")


def ntfy(cfg, fresh):
    if not cfg["ntfy_url"]:
        return None
    if not fresh:                    # pas de notification à chaque « tout tester »
        return "adresse enregistrée, à tester avec son bouton"
    if not core.notify(cfg, "CinéMaison", "Les notifications fonctionnent."):
        raise RuntimeError("Envoi impossible, vérifie l'adresse")
    return "notification envoyée"


def cloudflare(cfg, fresh):
    if not cfg["cf_token"]:
        return None
    if not fresh:                    # « tout tester » ne republie pas le relais
        url = relay.saved().get("url")
        if not url:
            raise RuntimeError("relais pas encore installé : touche « Enregistrer et tester »")
        return url
    return relay.publish(cfg)


def check(only="", keys=()):
    """[{id, name, ok, info}] ; ok vaut None quand le service n'est pas configuré."""
    cfg = core.config()
    if only and only not in NAMES:
        raise RuntimeError("Service inconnu.")
    tests = {"plex": plex, "radarr": lambda c: arr(c, "radarr"), "sonarr": lambda c: arr(c, "sonarr"),
             "tmdb": tmdb, "trakt": watched_on_trakt, "youtube": youtube, "omdb": omdb,
             "jdownloader": jdownloader, "tv": lambda c: guide(c, bool(only)), "news": feeds,
             "ntfy": lambda c: ntfy(c, bool(only)), "cloudflare": lambda c: cloudflare(c, bool(only))}
    secrets = [cfg[k] for k in core.SECRETS if len(cfg[k]) >= 6]     # plus court : masquerait des mots
    out = []
    for key in [only] if only else list(keys or NAMES):
        try:
            info = tests[key](cfg)
            ok = None if info is None else True
            info = info or "non configuré"
        except Exception as e:                     # un service en panne ne masque pas les autres
            ok, info = False, str(e) or "échec"
        for secret in secrets:
            info = info.replace(secret, "•••")
        out.append({"id": key, "name": NAMES[key], "ok": ok, "info": info[:200]})
    return out


def sync():
    """Relit tout de suite le programme TV et Trakt, puis vide les mémoires ; l'analyse est lancée à part."""
    cfg, out = core.config(), check("tv")
    if cfg["trakt_id"] and trakt.status()["connected"]:
        try:
            done = trakt.sync()
            info = f"{core.plural(done['movies'], 'film')} et {core.plural(done['shows'], 'série')} vus"
            out.append({"id": "trakt", "name": "Trakt", "ok": True, "info": info})
        except RuntimeError as e:
            out.append({"id": "trakt", "name": "Trakt", "ok": False, "info": str(e)})
    cache.clear()
    library.forget_cache()
    return out
