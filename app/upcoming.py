"""« À venir » : la suite des séries vues, les titres suivis et les dates de sortie."""
import calendar
import datetime
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import core
import foryou
import tv

FRESH = 6 * 3600          # TMDB est relu toutes les 6 heures
MAX_SERIES = 150          # les plus récemment regardées d'abord
MORNING = 9               # pas de notification avant cette heure
file_lock = threading.Lock()
_cache = {}


# ---------- titres suivis ----------

def store():
    return {"follow": [], "mute": [], "known": {}, "day": "", **core._load("agenda.json", {})}


def follow(kind, tmdb_id, on):
    if kind not in ("movie", "tv"):
        raise RuntimeError("Type inconnu.")
    key = f"{kind}:{int(tmdb_id)}"
    with file_lock:
        data = store()
        add, drop = ("follow", "mute") if on else ("mute", "follow")
        data[add] = [k for k in data[add] if k != key] + [key]
        data[drop] = [k for k in data[drop] if k != key]
        core._save("agenda.json", data)
    return {"ok": True, "followed": bool(on)}


def forget(kind, tmdb_id):
    """Retire un suivi sans masquer le titre (contrairement à « ne plus suivre »)."""
    with file_lock:
        data = store()
        data["follow"] = [k for k in data["follow"] if k != f"{kind}:{int(tmdb_id)}"]
        core._save("agenda.json", data)


def is_followed(data, seen, kind, tmdb_id):
    key = f"{kind}:{tmdb_id}"
    if key in data["mute"]:
        return False
    return key in data["follow"] or kind == "tv" and (str(tmdb_id) in seen["tv"] or key in seen["hidden"])


# ---------- TMDB ----------

def plus_months(day, months):
    d = datetime.date.fromisoformat(day)
    year, month = divmod(d.month - 1 + months, 12)
    year, month = d.year + year, month + 1
    return datetime.date(year, month, min(d.day, calendar.monthrange(year, month)[1])).isoformat()


def origin_of(info):
    countries = info.get("origin_country") or [c.get("iso_3166_1") for c in info.get("production_countries", [])]
    return countries[0] if countries and countries[0] else "US"


def movie_dates(cfg, info):
    """Sorties dans le pays d'origine et en France ; les estimations sont signalées comme telles."""
    region = cfg["region"]
    by = {r["iso_3166_1"]: r.get("release_dates", []) for r in info.get("release_dates", {}).get("results", [])}

    def first(country, *types):
        found = sorted(d["release_date"][:10] for d in by.get(country, [])
                       if d.get("type") in types and d.get("release_date"))
        return found[0] if found else ""

    lines = []

    def add(label, day, country="", estimate=False):
        if day:
            lines.append({"label": label, "date": day, "country": country, "estimate": estimate})

    origin = origin_of(info)
    if origin != region:
        add("Cinéma", first(origin, 3) or first(origin, 2), origin)
        add("VOD", first(origin, 4), origin)
    cinema, vod = first(region, 3) or first(region, 2), first(region, 4)
    add("Cinéma", cinema, region)
    add("VOD", vod, region)
    if cinema and region == "FR":           # délais légaux comptés depuis la sortie en salles
        if not vod:
            add("VOD, au plus tôt", plus_months(cinema, 4), region, True)
        add("Canal+, au plus tôt", plus_months(cinema, 6), region, True)
    return lines


def mine(cfg, providers):
    offers = providers.get("results", {}).get(cfg["region"], {}).get("flatrate", [])
    return sorted({p["provider_name"] for p in offers if p["provider_id"] in cfg["providers"]})


def episode(data):
    if not data or not data.get("air_date"):
        return None
    return {"date": data["air_date"], "season": data.get("season_number", 0),
            "episode": data.get("episode_number", 0), "name": data.get("name", "")}


def fetch(cfg, kind, tmdb_id):
    extra = "watch/providers" if kind == "tv" else "watch/providers,release_dates"
    info = core.tmdb(cfg, f"/{kind}/{tmdb_id}", language="fr-FR", append_to_response=extra)
    image = "https://image.tmdb.org/t/p/"
    date = info.get("release_date") or info.get("first_air_date") or ""
    out = {"type": kind, "id": tmdb_id, "title": info.get("title") or info.get("name", ""),
           "original": info.get("original_title") or info.get("original_name", ""),
           "summary": info.get("overview", ""), "date": date, "year": date[:4],
           "tmdb": info.get("vote_average") if info.get("vote_count", 0) >= 10 else None,
           "poster": image + "w342" + info["poster_path"] if info.get("poster_path") else "",
           "backdrop": image + "w780" + info["backdrop_path"] if info.get("backdrop_path") else "",
           "origin": origin_of(info), "genres": [g["id"] for g in info.get("genres", [])]}
    if not out["title"]:
        raise RuntimeError("Fiche TMDB vide.")
    if kind == "movie":
        out["dates"] = movie_dates(cfg, info)
        out["included"] = mine(cfg, info.get("watch/providers", {}))
        return out
    networks = info.get("networks") or [{}]
    out.update(status=info.get("status", ""), network=networks[0].get("name", ""),
               next=episode(info.get("next_episode_to_air")), last=episode(info.get("last_episode_to_air")))
    latest = out["next"] or out["last"]
    out["season"] = latest["season"] if latest else 0
    # la saison en cours peut manquer alors que les précédentes sont incluses : on regarde la bonne
    providers = core.tmdb(cfg, f"/tv/{tmdb_id}/season/{out['season']}/watch/providers") if out["season"] \
        else info.get("watch/providers", {})
    out["included"] = mine(cfg, providers)
    out["episodes"] = [out["next"]] if out["next"] else []
    if out["next"]:                      # tout le reste de la saison déjà daté
        today = datetime.date.today().isoformat()
        try:
            season = core.tmdb(cfg, f"/tv/{tmdb_id}/season/{out['season']}", language="fr-FR")
            coming = [e for e in map(episode, season.get("episodes", [])) if e and e["date"] >= today]
            out["episodes"] = coming[:15] or out["episodes"]
        except RuntimeError:
            pass
    return out


def entries(cfg, wanted):
    """Fiches demandées, avec cache. Une fiche en échec garde sa dernière version connue."""
    tag = (cfg["region"], tuple(cfg["providers"]))
    errors = []

    def one(item):
        kind, tmdb_id = item
        saved = _cache.get((tag, kind, tmdb_id))
        if saved and time.time() - saved[0] < FRESH:
            return saved[1]
        try:
            value = fetch(cfg, kind, tmdb_id)
        except (RuntimeError, KeyError, TypeError, ValueError) as e:     # une fiche bancale n'arrête rien
            errors.append(str(e))
            return saved[1] if saved else None
        _cache[(tag, kind, tmdb_id)] = time.time(), value
        return value

    with ThreadPoolExecutor(8) as pool:
        found = [v for v in pool.map(one, wanted) if v]
    return found, errors[0] if errors else ""


def in_guide(titles):
    """Prochain passage dans le programme TV (quelques jours à l'avance), titre exact."""
    data, hidden, now = tv.load(), tv.favorites()["hidden"], time.time()
    found = {}
    for p in data.get("programs", []):
        if p[0] < now or p[2] in hidden:
            continue
        name = tv.plain(p[3])
        if name in titles and (name not in found or p[0] < found[name]["start"]):
            found[name] = {"start": p[0], "channel": data["channels"][p[2]]["name"], "sub": p[4]}
    return found


# ---------- calendrier ----------

def wanted_titles(data, seen):
    """(type, id) à afficher : séries vues (les plus récentes d'abord), puis les titres suivis."""
    times = dict(seen["tv"])
    times.update((k[3:], times.get(k[3:], 0)) for k in seen["hidden"] if k.startswith("tv:"))
    series = [("tv", int(i)) for i in sorted(times, key=times.get, reverse=True)][:MAX_SERIES]
    extra = [(k.split(":")[0], int(k.split(":")[1])) for k in data["follow"]]
    return [w for w in dict.fromkeys(extra + series) if f"{w[0]}:{w[1]}" not in data["mute"]]


def overview():
    cfg = core.config()
    if not cfg["tmdb_key"]:
        raise RuntimeError("Saisis la clé TMDB dans les réglages.")
    seen, _, error = foryou.everything(cfg)
    data = store()
    found, failed = entries(cfg, wanted_titles(data, seen))
    tv.refresh_later()
    guide = in_guide({tv.plain(n) for e in found for n in (e["title"], e["original"]) if n})
    today = datetime.date.today().isoformat()
    soon, new, waiting, films, ended = [], [], [], [], 0
    for entry in found:
        item = {**entry, "seen": foryou.is_seen(seen, entry["type"], entry["id"]) and entry["type"] == "movie",
                "guide": guide.get(tv.plain(entry["title"])) or guide.get(tv.plain(entry["original"]))}
        if entry["type"] == "movie":
            coming = sorted((d for d in entry["dates"] if d["date"] >= today), key=lambda d: d["date"])
            # d'abord ce qui concerne la France
            local = [d for d in coming if d["country"] == cfg["region"]]
            item["coming"] = (local or coming or [None])[0]
            if item["coming"]:
                soon.append({**item, "when": item["coming"]["date"]})
            else:
                films.append(item)
            continue
        watched = seen["tv"].get(str(entry["id"]), 0)
        since = datetime.date.fromtimestamp(watched).isoformat() if watched else ""
        # saisons sorties au-delà de la dernière regardée, ou épisodes parus depuis le dernier visionnage
        reached = seen["season"].get(str(entry["id"]), 0)
        item["reached"] = reached
        item["unseen"] = bool(entry["last"] and entry["last"]["date"] <= today and (
            reached and entry["last"]["season"] > reached or since and since < entry["last"]["date"]))
        if entry["next"] and entry["next"]["date"] >= today:
            soon.append({**item, "when": entry["next"]["date"]})
        elif item["unseen"]:
            new.append(item)
        elif entry["status"] in ("Returning Series", "In Production", "Planned", "Pilot"):
            waiting.append(item)
        else:
            ended += 1
    soon.sort(key=lambda i: (i["when"], i["title"]))
    new.sort(key=lambda i: i["last"]["date"], reverse=True)
    return {"soon": soon, "new": new, "waiting": waiting, "films": films, "ended": ended,
            "error": error or failed}


def dates(kind, tmdb_id):
    """Dates d'un titre, pour sa fiche."""
    if kind not in ("movie", "tv"):
        raise RuntimeError("Type inconnu.")
    cfg = core.config()
    found, error = entries(cfg, [(kind, int(tmdb_id))])
    if not found:
        raise RuntimeError(error or "Dates indisponibles.")
    return {**found[0], "followed": is_followed(store(), foryou.store(), kind, int(tmdb_id))}


def ics():
    """Les dates à venir au format calendrier, pour le téléphone."""
    def text(value):
        return value.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", " ")

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//PlexNettoyeur//FR", "CALSCALE:GREGORIAN"]
    events = []
    for item in overview()["soon"]:
        if item["type"] == "tv":
            events += [(item, e["date"], f"saison {e['season']}, épisode {e['episode']}", item["origin"])
                       for e in item.get("episodes") or [item["next"]]]
        else:
            events.append((item, item["when"], item["coming"]["label"], item["coming"]["country"]))
    for item, when, what, country in events:
        day = datetime.date.fromisoformat(when)
        lines += ["BEGIN:VEVENT", f"UID:{item['type']}-{item['id']}-{day:%Y%m%d}@plexnettoyeur", f"DTSTAMP:{stamp}",
                  f"DTSTART;VALUE=DATE:{day:%Y%m%d}",
                  f"DTEND;VALUE=DATE:{day + datetime.timedelta(days=1):%Y%m%d}",
                  "SUMMARY:" + text(f"{item['title']} : {what} ({country})"), "END:VEVENT"]
    import follows                      # les matchs suivis, avec leur heure
    for follow in follows.store()["items"]:
        for a in follows.airings(follow, limit=40) if follow["kind"] == "tv" else []:
            start, stop = (time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(a[k])) for k in ("start", "stop"))
            lines += ["BEGIN:VEVENT", f"UID:{follow['id']}-{a['start']}@plexnettoyeur", f"DTSTAMP:{stamp}",
                      f"DTSTART:{start}", f"DTEND:{stop}",
                      "SUMMARY:" + text(f"{a['title']} {a['sub']}".strip() + f" ({a['channel']})"), "END:VEVENT"]
    return "\r\n".join(lines + ["END:VCALENDAR", ""])


# ---------- notifications ----------

def alerts(cfg):
    """Une fois par jour : épisode du jour et saison ou film arrivé sur les abonnements."""
    today = datetime.date.today().isoformat()
    if not (cfg["cal_alerts"] and cfg["ntfy_url"] and cfg["tmdb_key"]) or store()["day"] == today:
        return 0
    if time.localtime().tm_hour < MORNING:      # pas de réveil en pleine nuit
        return 0
    result = overview()
    known, news = dict(store()["known"]), []
    for item in result["soon"] + result["new"] + result["waiting"] + result["films"]:
        key = f"{item['type']}:{item['id']}"
        now = {"season": item.get("season", 0), "on": bool(item["included"])}
        before = known.get(key)
        following = item.get("next")
        if following and following["date"] == today:
            news.append(f"{item['title']} : saison {following['season']}, épisode {following['episode']} "
                        "sort aujourd'hui dans son pays d'origine")
        if before and now["on"] and (not before["on"] or before["season"] != now["season"]):
            what = f", saison {now['season']}" if now["season"] else ""
            news.append(f"{item['title']}{what} : disponible sur {', '.join(item['included'])}")
        known[key] = now
    sent = not news or core.notify(cfg, "Tes séries et films", "\n".join(news[:10]))
    with file_lock:
        data = store()
        data["day"] = today                  # ntfy en panne : nouvel essai demain, pas toutes les 30 s
        if sent:
            data["known"] = known
        core._save("agenda.json", data)
    return len(news) if sent else 0
