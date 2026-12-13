"""Quiz : les profils des joueurs, leurs points d'une partie à l'autre et le classement."""
import time

import core

FILE = "quiz_players.json"


def _key(name):
    return " ".join(str(name).split()).casefold()


def _load():
    data = core._load(FILE, {})
    return data if isinstance(data, dict) else {}


def _month():
    return time.strftime("%Y-%m")


def record(rows):
    """Une partie terminée : rows = les joueurs, avec leur nom, score, rang, bonnes réponses et questions vues."""
    now, month = time.time(), _month()
    with core.file_lock:
        data = _load()
        for row in rows:
            p = data.setdefault(_key(row["name"]), {"name": row["name"], "points": 0, "games": 0, "wins": 0,
                                                     "good": 0, "asked": 0, "best": 0, "months": {}})
            p["points"] += row["score"]
            p["games"] += 1
            p["wins"] += int(len(rows) > 1 and row["rank"] == 1)      # seul, on ne gagne contre personne
            p["good"] += row["good"]
            p["asked"] += row["asked"]
            if row.get("avatar"):
                p["avatar"] = row["avatar"]
            for badge in row.get("badges", []):
                p.setdefault("badges", {})[badge] = p.get("badges", {}).get(badge, 0) + 1
            p["best"] = max(p["best"], row["score"])
            p["months"][month] = p["months"].get(month, 0) + row["score"]
            p["months"] = dict(sorted(p["months"].items())[-12:])
            p["last"] = now
        core._save(FILE, data)


def ranking():
    """Tous les profils, du plus grand total au plus petit."""
    month = _month()
    rows = [{"name": p["name"], "points": p["points"], "month": p["months"].get(month), "games": p["games"],
             "wins": p["wins"], "best": p["best"], "avatar": p.get("avatar", ""),
             "badges": sorted(p.get("badges", {}).items(), key=lambda b: -b[1])[:6], "rate": round(100 * p["good"] / p["asked"]) if p["asked"] else 0}
            for p in _load().values()]
    rows.sort(key=lambda r: (-r["points"], r["name"].casefold()))
    for r in rows:
        r["rank"] = 1 + sum(o["points"] > r["points"] for o in rows)
    return rows


def profile(name):
    return next((r for r in ranking() if _key(r["name"]) == _key(name)), None)


def names(limit=12):
    """Les derniers prénoms qui ont joué, à toucher au lieu de les retaper."""
    return [p["name"] for p in sorted(_load().values(), key=lambda p: -p.get("last", 0))[:limit]]


def avatars(known):
    """L'avatar que chaque habitué avait choisi."""
    data = _load()
    return {n: data[_key(n)]["avatar"] for n in known if data.get(_key(n), {}).get("avatar")}


def edit(body):
    """Renommer (ou fusionner avec un profil existant) et supprimer."""
    action, old = body.get("action"), _key(body.get("name", ""))
    with core.file_lock:
        data = _load()
        if old not in data:
            raise RuntimeError("Ce joueur n'existe plus.")
        if action == "delete":
            del data[old]
        elif action == "rename":
            name = " ".join(str(body.get("to", "")).split())[:16]
            if not name:
                raise RuntimeError("Écris le nouveau prénom.")
            moved, new = data.pop(old), _key(name)
            target = data.get(new)
            if target:                          # le même joueur sous deux prénoms : on additionne
                for field in ("points", "games", "wins", "good", "asked"):
                    target[field] += moved[field]
                target["best"] = max(target["best"], moved["best"])
                for badge, times in moved.get("badges", {}).items():
                    target.setdefault("badges", {})[badge] = target.get("badges", {}).get(badge, 0) + times
                for month, points in moved["months"].items():
                    target["months"][month] = target["months"].get(month, 0) + points
                target["last"] = max(target.get("last", 0), moved.get("last", 0))
            else:
                data[new] = moved
            data[new]["name"] = name
        else:
            raise RuntimeError("Action inconnue.")
        core._save(FILE, data)
    return {"players": ranking()}
