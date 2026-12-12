"""Mes alertes : équipes, sports, thèmes, acteurs et réalisateurs."""
import datetime
import re
import secrets
import time

import categories
import core
import discover
import tv
import upcoming

SPORTS = ("", "foot", "rugby", "f1", "moto", "tennis", "basket")
PRESETS = {
    "psg": {"label": "PSG", "sport": "foot", "words": ["psg", "paris saint-germain", "paris sg", "paris-sg"]},
    "bleus": {"label": "Équipe de France de foot", "sport": "foot", "words": [], "nation": True},
    "xv": {"label": "XV de France", "sport": "rugby", "words": [], "nation": True},
    "st": {"label": "Stade Toulousain", "sport": "rugby", "words": ["stade toulousain", "toulouse"]},
    "mont": {"label": "Stade Montois", "sport": "rugby", "words": ["stade montois", "mont-de-marsan"]},
    "ldc": {"label": "Ligue des champions", "sport": "foot", "words": ["ligue des champions"]},
    "f1": {"label": "Formule 1", "sport": "f1", "words": []},
    "moto": {"label": "MotoGP", "sport": "moto", "words": []},
    "rg": {"label": "Roland-Garros", "sport": "tennis", "words": ["roland-garros", "roland garros"]},
}
# émissions : suivies par leur nom, rediffusions comprises dans le calendrier
for key, name in (("pekin", "Pékin Express"), ("cauchemar", "Cauchemar en cuisine"), ("kohlanta", "Koh-Lanta"),
                  ("topchef", "Top Chef"), ("pre", "L'amour est dans le pré"), ("voice", "The Voice"),
                  ("patissier", "Le meilleur pâtissier"), ("boyard", "Fort Boyard")):
    PRESETS[key] = {"label": name, "sport": "", "words": [name], "show": True}

# « France » comme équipe d'une affiche, pas comme nom de chaîne (France 2, France Info…)
NATION = re.compile(r"equipe de france|\bfrance\b(?! ?\d| info| tv| inter)\s*[-/–]\s*\w|\w\s*[-/–]\s*\bfrance\b(?! ?\d| info| tv| inter)")


def store():
    return {"items": [], "told": {}, "day": "", **core._load("follows.json", {})}


def save(data):
    core._save("follows.json", data)


def matches(follow, program, replays=False):
    title, sub, cats, replay = program[3], program[4], program[6], program[7]
    head, kinds = tv.plain(f"{title} {sub}"), tv.plain(" ".join(cats))
    sport = follow.get("sport")
    if replay and not replays or (sport or follow.get("nation")) and "magazine" in kinds:
        return False
    if sport and not re.search(tv.THEMES[sport], f"{head} {kinds}"):
        return False
    if follow.get("nation"):
        return bool(NATION.search(head))
    words = follow.get("words") or []
    return tv.matcher(words)(head) if words else bool(sport)


def airings(follow, limit=6, replays=False):
    """Les prochains directs qui correspondent, une seule fois par affiche."""
    data, now = tv.load(), time.time()
    hidden, out, seen = tv.favorites()["hidden"], [], set()
    for p in data.get("programs", []):
        if p[1] <= now or p[2] in hidden or not matches(follow, p, replays):
            continue
        key = (tv.plain(f"{p[3]} {p[4]}"), p[0])
        if key not in seen:
            seen.add(key)
            out.append(tv.card(p, data, True, now))
        if len(out) >= limit:
            break
    return out


def listing():
    tv.refresh_later()
    items = [{**f, "next": airings(f) if f["kind"] == "tv" else []} for f in store()["items"]]
    used = {f.get("preset") for f in items}
    return {"items": items, "presets": [{"key": k, "label": v["label"], "show": bool(v.get("show"))}
                                        for k, v in PRESETS.items()
                                        if k not in used and v["label"] not in {f["label"] for f in items}]}


def tmdb_show(name):
    """La série TMDB qui porte exactement ce nom : ses dates vont plus loin que le guide TV."""
    cfg = core.config()
    if not cfg["tmdb_key"]:
        return 0
    try:
        found = core.tmdb(cfg, "/search/tv", query=name, language="fr-FR").get("results", [])
    except RuntimeError:
        return 0
    wanted = tv.plain(name)
    found = [x for x in found if isinstance(x, dict) and x.get("id")]
    same = [x for x in found if wanted in (tv.plain(x.get("name", "")), tv.plain(x.get("original_name", "")))]
    same.sort(key=lambda x: ("FR" not in x.get("origin_country", []), -x.get("popularity", 0)))
    return same[0]["id"] if same else 0


def credits(cfg, person):
    """Films et séries récents ou à venir d'une personne : {« movie:12 » : titre et date}."""
    data = core.tmdb(cfg, f"/person/{person}/combined_credits", language="fr-FR")
    since = str(datetime.date.today() - datetime.timedelta(30))
    out = {}
    for x in data.get("cast", []) + [c for c in data.get("crew", []) if c.get("job") in ("Director", "Creator")]:
        date = x.get("release_date") or x.get("first_air_date") or ""
        if x.get("media_type") in ("movie", "tv") and (not date or date >= since) \
                and not {10763, 10767} & set(x.get("genre_ids", [])):
            out[f"{x['media_type']}:{x['id']}"] = {"title": x.get("title") or x.get("name", ""), "date": date}
    return out


def add(body):
    known = sorted(credits(core.config(), int(body["person"]))) if body.get("person") else []
    show = PRESETS.get(body.get("preset"), {}).get("show") or body.get("show") and not body.get("person")
    name = PRESETS.get(body.get("preset"), {}).get("label") or " ".join(str(body.get("word", "")).split())[:60]
    series = tmdb_show(name) if show and len(name) > 1 else 0
    with core.file_lock:
        data = store()
        if len(data["items"]) >= 40:
            raise RuntimeError("Quarante alertes au maximum.")
        if body.get("preset") in PRESETS:
            key = body["preset"]
            item = {"kind": "tv", "preset": key, **PRESETS[key]}
        elif body.get("person"):
            person = int(body["person"])
            item = {"kind": "person", "person": person, "label": str(body.get("name", "?"))[:60],
                    "known": known}
        else:
            word = " ".join(str(body.get("word", "")).split())[:60]
            sport = body.get("sport") if body.get("sport") in SPORTS else ""
            if len(tv.plain(word)) < 2:
                raise RuntimeError("Écris au moins deux lettres.")
            item = {"kind": "tv", "label": word, "words": [word], "sport": "" if show else sport, "show": bool(show)}
        if series:
            item["tmdb"] = series
        if any(f["label"] == item["label"] and f.get("sport") == item.get("sport") for f in data["items"]):
            raise RuntimeError("Tu suis déjà " + item["label"] + ".")
        data["items"].append({"id": secrets.token_hex(4), **item})
        save(data)
    if series:
        upcoming.follow("tv", series, True)
    return listing()


def remove(follow_id):
    with core.file_lock:
        data = store()
        for f in data["items"]:
            if f["id"] == follow_id and f.get("tmdb"):
                upcoming.forget("tv", f["tmdb"])
        data["items"] = [f for f in data["items"] if f["id"] != follow_id]
        save(data)
    return listing()


# ---------- notifications ----------

def when(stamp):
    day, today = datetime.date.fromtimestamp(stamp), datetime.date.today()
    names = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
    name = ("aujourd'hui" if day == today else "demain" if day == today + datetime.timedelta(1)
            else f"{names[day.weekday()]} {day:%d/%m}")
    return name + " à " + time.strftime("%H:%M", time.localtime(stamp))


def tv_news(data, now):
    """Trois annonces par match : dès qu'il est au programme, le matin même, puis 30 minutes avant."""
    news = {"new": [], "today": [], "soon": []}
    told = {}
    moment = now.timestamp()
    for follow in data["items"]:
        if follow["kind"] != "tv":
            continue
        for a in airings(follow):
            base = f"{follow['id']}|{tv.plain(a['title'] + ' ' + a['sub'])}|{a['start']}"
            line = f"{a['title']} {a['sub']}".strip() + f" : {when(a['start'])}, {a['channel']}"
            left = a["start"] - moment
            stage = ("soon" if 0 < left <= 1800 else
                     "today" if now.hour >= 9 and datetime.date.fromtimestamp(a["start"]) == now.date() else "new")
            key = f"{stage}|{base}"
            if key in data["told"] or key in told or (stage != "soon" and not 8 <= now.hour < 22):
                continue
            told[key] = moment
            news[stage].append(line)
            if stage != "new":
                told[f"new|{base}"] = moment       # pas d'annonce « au programme » après coup
    return news, told


def daily(cfg, data):
    """Nouveautés des personnes suivies et des catégories avec alerte."""
    news, people = [], {}
    for follow in data["items"]:
        if follow["kind"] == "person":
            found = credits(cfg, follow["person"])
            for key in sorted(set(found) - set(follow["known"]))[:3]:
                date = found[key]["date"]
                news.append(f"{follow['label']} : {found[key]['title']}" + (f" ({date[8:]}/{date[5:7]}/{date[:4]})" if date else ""))
            people[follow["id"]] = sorted(set(found) | set(follow["known"]))
    told = {}
    for category in categories.all_of():
        if not category.get("alert"):
            continue
        since = str(datetime.date.today() - datetime.timedelta(14))
        for kind in ("movie", "tv"):
            query = {"type": kind, "cat": category["id"], "sort": "date", "all": "0" if category["mine"] else "1"}
            for card in discover.discover(query)["items"][:10]:
                key = f"cat|{category['id']}|{kind}:{card['id']}"
                if card["date"] >= since and key not in data["told"]:
                    told[key] = time.time()
                    news.append(f"{category['name']} : {card['title']}")
    return news, people, told


def alerts(cfg, now=None):
    if not cfg["ntfy_url"]:
        return
    now = now or datetime.datetime.now()
    data = store()
    news, told = tv_news(data, now)
    titles = {"soon": "Ça commence bientôt", "today": "Aujourd'hui", "new": "Au programme"}
    for stage, lines in news.items():
        if lines:
            core.notify(cfg, titles[stage], "\n".join(lines[:8]))
    people = {}
    today = now.date().isoformat()
    if cfg["tmdb_key"] and 10 <= now.hour < 22 and data["day"] != today:
        try:
            lines, people, more = daily(cfg, data)
            told.update(more)
            if lines:
                core.notify(cfg, "Du nouveau pour toi", "\n".join(lines[:8]))
        except (RuntimeError, KeyError) as e:
            core.log(f"Alertes du jour : {e}")
    else:
        today = data["day"]
    with core.file_lock:
        latest = store()
        latest["day"] = today
        latest["told"] = {k: t for k, t in {**latest["told"], **told}.items() if time.time() - t < 90 * 86400}
        for f in latest["items"]:
            if f["id"] in people:
                f["known"] = people[f["id"]]
        save(latest)
