"""Ma liste « À voir » et les notifications qui évitent de rater quelque chose."""
import datetime
import time
from concurrent.futures import ThreadPoolExecutor

import core
import discover
import tv
import tvmeta
import upcoming

GREAT = 8
LIMIT = 200
_offers = {}              # (type, id) -> (heure, plateformes)


def store():
    return {"items": [], "told": {}, "included": {}, "days": {}, **core._load("wish.json", {})}


def save(data):
    core._save("wish.json", data)


def has(kind, tmdb_id):
    return any(i["type"] == kind and i["id"] == int(tmdb_id) for i in store()["items"])


def toggle(body):
    kind, tmdb_id = body.get("type"), int(body.get("id") or 0)
    if kind not in ("movie", "tv") or not tmdb_id:
        raise RuntimeError("Titre inconnu.")
    with core.file_lock:
        data = store()
        data["items"] = [i for i in data["items"] if (i["type"], i["id"]) != (kind, tmdb_id)]
        if body.get("on"):
            poster = str(body.get("poster") or "")
            data["items"].insert(0, {
                "type": kind, "id": tmdb_id, "title": str(body.get("title") or "?")[:120],
                "year": str(body.get("year") or "")[:4], "added": int(time.time()),
                "poster": poster if poster.startswith("https://image.tmdb.org/") else ""})
            data["items"] = data["items"][:LIMIT]
        else:
            data["included"].pop(f"{kind}:{tmdb_id}", None)
        save(data)
    return {"ok": True, "on": bool(body.get("on"))}


def included(cfg, kind, tmdb_id):
    """Abonnements qui proposent le titre ; None si on n'a pas pu le savoir."""
    hit = _offers.get((kind, tmdb_id))
    if hit and time.time() - hit[0] < 6 * 3600:
        return hit[1]
    found = discover.offers(cfg, kind, tmdb_id)
    if found is None:
        return None
    _offers[(kind, tmdb_id)] = (time.time(), found["included"])
    return found["included"]


def when(stamp):
    day, today = datetime.date.fromtimestamp(stamp), datetime.date.today()
    name = ("aujourd'hui" if day == today else "demain" if day == today + datetime.timedelta(1)
            else day.strftime("%d/%m"))
    return name + " à " + time.strftime("%H:%M", time.localtime(stamp))


def listing():
    cfg, items = core.config(), store()["items"]
    have = {kind: discover.owned(cfg, kind) for kind in {i["type"] for i in items}}

    def look(item):
        on = included(cfg, item["type"], item["id"]) if cfg["tmdb_key"] else []
        airing = next(iter(tv.airings(item["title"], 1)), None)
        server = ("tmdb", item["id"]) in have[item["type"]]
        where = (f"{airing['channel']}, {when(airing['start'])}" if airing
                 else "Sur " + ", ".join(on) if on else "Sur ton serveur" if server else "Pas encore disponible")
        return {**item, "owned": server, "imdb": None, "tmdb": None, "summary": "", "date": "", "backdrop": "",
                "sub": where, "soon": airing["start"] if airing else 0}

    with ThreadPoolExecutor(6) as pool:
        found = list(pool.map(look, items))
    return {"items": sorted(found, key=lambda i: (not i["soon"], i["soon"]))}


# ---------- notifications ----------

def mark(key, value):
    with core.file_lock:
        data = store()
        data[key].update(value)
        if key == "told":                      # on oublie les annonces de plus de 60 jours
            data["told"] = {k: t for k, t in data["told"].items() if time.time() - t < 60 * 86400}
        save(data)


def tv_alerts(cfg, data):
    """Un titre de ma liste passe à la télé dans les 12 heures : une annonce par jour de diffusion."""
    news, told, now = [], {}, time.time()
    for item in data["items"]:
        for airing in tv.airings(item["title"], 3):
            key = f"tv:{item['type']}:{item['id']}:{datetime.date.fromtimestamp(airing['start'])}"
            if airing["start"] - now < 12 * 3600 and key not in data["told"] and key not in told:
                told[key] = now
                news.append(f"{item['title']} : {airing['channel']}, {when(airing['start'])}")
                break
    if news:
        core.notify(cfg, "Ta liste à la télé", "\n".join(news[:8]))
        mark("told", told)


def arrivals(cfg, data):
    """Un titre de ma liste arrive dans un abonnement."""
    news, known = [], {}
    for item in data["items"]:
        key = f"{item['type']}:{item['id']}"
        on = included(cfg, item["type"], item["id"])
        if on is None:
            continue
        if on and data["included"].get(key) == []:
            news.append(f"{item['title']} : disponible sur {', '.join(on)}")
        known[key] = on
    if news:
        core.notify(cfg, "Ta liste est arrivée", "\n".join(news[:8]))
    mark("included", known)


def great_new(cfg):
    """Sorties de la semaine dans les abonnements notées 8 et plus."""
    found = discover.releases({"period": "week", "source": "abos"})
    return [c for c in found["movies"] + found["series"] if (c["imdb"] or 0) >= GREAT and not c.get("seen")]


def gems(cfg, data, last_try):
    """Ce soir à la télé et nouveautés des abonnements : les titres très bien notés."""
    programs = tv.guide({"theme": "tonight"})["items"]
    if tvmeta.enrich(programs) and not last_try:
        return False                       # fiches encore en cours de recherche : on repasse
    news, told = [], {}
    for p in programs:
        meta = p.get("meta") or {}
        key = f"gem:{meta.get('type')}:{meta.get('id')}"
        if (meta.get("imdb") or 0) >= GREAT and not meta.get("seen") and key not in data["told"] and key not in told:
            told[key] = time.time()
            news.append(f"{p['title']} ({meta['imdb']:.1f}) : {p['channel']}, {when(p['start'])}")
    for card in great_new(cfg):
        key = f"gem:{card['type']}:{card['id']}"
        if key not in data["told"] and key not in told:
            told[key] = time.time()
            news.append(f"{card['title']} ({card['imdb']:.1f}) : dans tes abonnements")
    if news:
        core.notify(cfg, "À ne pas rater", "\n".join(news[:8]))
        mark("told", told)
    return True


def weekly(cfg):
    """Le point du vendredi : nouveautés, épisodes, liste et favoris des trois prochains jours."""
    now, horizon = time.time(), datetime.date.today() + datetime.timedelta(3)
    parts = []

    def part(title, lines):
        if lines:
            parts.append(title + "\n" + "\n".join("- " + x for x in lines[:5]))

    for title, build in (
            ("Nouveau et très bien noté", lambda: [f"{c['title']} ({c['imdb']:.1f})" for c in great_new(cfg)]),
            ("Épisodes à venir", lambda: [f"{i['title']}, {i['when'][8:]}/{i['when'][5:7]}" for i in
                                          upcoming.overview()["soon"] if i["when"] <= horizon.isoformat()]),
            ("Ta liste à la télé", lambda: [f"{i['title']} : {i['sub']}" for i in listing()["items"]
                                            if 0 < i["soon"] < now + 3 * 86400]),
            ("Tes favoris", lambda: [f"{p['title']} : {p['channel']}, {when(p['start'])}"
                                     for p in tv.guide({"theme": "fav"}, 20)["items"]
                                     if now < p["start"] < now + 3 * 86400 and not p["replay"]])):
        try:
            part(title, build())
        except (RuntimeError, KeyError, ValueError) as e:
            core.log(f"Résumé de la semaine, {title} : {e}")
    if parts:
        core.notify(cfg, "Ton week-end", "\n\n".join(parts))


def alerts(cfg, now=None):
    """Appelé par le planificateur ; chaque annonce a sa propre cadence."""
    if not (cfg["ntfy_url"] and cfg["tmdb_key"]):
        return
    now = now or datetime.datetime.now()
    if not 9 <= now.hour < 22:
        return
    data, today = store(), now.date().isoformat()
    days = data["days"]
    if cfg["wish_alerts"] and data["items"]:
        tv_alerts(cfg, data)
        if now.hour >= 10 and days.get("arrivals") != today:
            mark("days", {"arrivals": today})
            arrivals(cfg, store())
    if cfg["gem_alerts"] and now.hour >= 17 and days.get("gems") != today:
        if gems(cfg, store(), now.hour >= 19):
            mark("days", {"gems": today})
    week = "{}-{}".format(*now.isocalendar()[:2])
    if cfg["weekly_report"] and now.weekday() == 4 and now.hour >= 17 and days.get("week") != week:
        mark("days", {"week": week})
        weekly(cfg)
