"""Calendrier : épisodes, sorties de films, émissions et matchs suivis, date par date."""
import datetime
import time

import core
import follows
import upcoming

SHOW_GENRES = {10763, 10764, 10767}        # actualité, téléréalité, plateau : des « émissions »


def event(day, kind, title, detail, **more):
    return {"date": day, "time": "", "kind": kind, "title": title, "detail": detail, **more}


def from_tmdb(data, today):
    out = []
    followed = {f["tmdb"]: f["label"] for f in follows.store()["items"] if f.get("tmdb")}
    for item in data["soon"]:
        ref = {"type": item["type"], "id": item["id"], "poster": item["poster"], "where": item["included"][:2]}
        if item["type"] == "tv":
            mine = followed.get(item["id"])
            kind = "show" if mine or SHOW_GENRES & set(item.get("genres", [])) else "series"
            for e in item.get("episodes") or [item["next"]]:
                out.append(event(e["date"], kind, mine or item["title"],
                                 f"Saison {e['season']}, épisode {e['episode']}", origin=item["origin"], **ref))
            continue
        for d in item["dates"]:
            if d["date"] >= today and d["country"] in ("FR", item["origin"]):
                label = d["label"] + ("" if d["country"] == "FR" else f" ({d['country']})")
                out.append(event(d["date"], "movie", item["title"], label, **ref))
    return out


def from_guide():
    """Passages du guide TV pour tout ce qu'on suit, avec leur heure."""
    out = []
    for follow in follows.store()["items"]:
        if follow["kind"] != "tv":
            continue
        show = bool(follow.get("show"))
        for a in follows.airings(follow, limit=40, replays=show):
            what = " ".join(x for x in (a.get("ep") or "", a["sub"]) if x)
            if a["replay"]:
                what = (what + " (rediffusion)").strip()
            out.append(event(datetime.date.fromtimestamp(a["start"]).isoformat(), "show" if show else "sport",
                             a["title"], what, time=time.strftime("%H:%M", time.localtime(a["start"])),
                             airing=a, where=[a["channel"]], replay=bool(a["replay"]),
                             show={"name": follow["words"][0], "code": follow.get("version", "FR")} if show else None))
    return out


def overview():
    today = datetime.date.today().isoformat()
    events, error = from_guide(), ""
    if core.config()["tmdb_key"]:
        try:
            data = upcoming.overview()
            events += from_tmdb(data, today)
            error = data["error"]
        except (RuntimeError, KeyError) as e:
            error = str(e)
    unique = {}
    for e in sorted((e for e in events if e["date"] >= today), key=lambda e: (e["date"], e["time"], e["title"])):
        unique.setdefault((e["date"], e["time"], e["title"], e["detail"]), e)
    mine = {f["tmdb"]: {"name": f["words"][0], "code": f.get("version", "FR")}
            for f in follows.store()["items"] if f.get("tmdb")}
    return {"events": list(unique.values()), "today": today, "error": error, "shows": mine}
