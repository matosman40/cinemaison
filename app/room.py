"""Quiz à plusieurs : un écran affiche les questions, chacun répond sur son téléphone.

Les parties vivent en mémoire. Un joueur ne connaît que le code de la partie et son jeton :
il n'a accès à rien d'autre dans l'application, et la bonne réponse ne lui est envoyée qu'à la fin.
"""
import secrets
import threading
import time

import quiz

MAX_PLAYERS = 12
IDLE = 2 * 3600                                          # une partie abandonnée s'efface
LIMITS = {"easy": 30, "normal": 20, "hard": 10}          # chrono, en secondes (+10 pour une vidéo)
GONE = "Cette partie est terminée."
lock = threading.Lock()
rooms = {}
_misses = []                                             # codes faux récents, contre les essais en série


def _room(code):
    room = rooms.get(str(code))
    if not room or time.time() - room["touched"] > IDLE:
        raise RuntimeError(GONE)
    return room


def _limit(room):
    q = room["questions"][room["n"]]
    return LIMITS[q["level"]] + (10 if q["type"] == "video" else 0) if room["timer"] else None


def _move(room, phase):
    room["phase"] = phase
    room["version"] += 1


def _reveal(room):
    answer = room["questions"][room["n"]]["answer"]
    for p in room["players"].values():
        picked, after = p["pick"] if p["pick"] else (None, 0)
        p["win"] = picked == answer
        # 100 points par bonne réponse, et jusqu'à 100 de plus pour la rapidité
        p["streak"] = p["streak"] + 1 if p["win"] else 0
        factor = 3 if p["streak"] >= 5 else 2 if p["streak"] >= 3 else 1       # les séries multiplient les points
        p["gained"] = (100 + max(0, round(100 * (1 - after / 30)))) * factor if p["win"] else 0
        p["score"] += p["gained"]
    _move(room, "reveal")


def _ask(room, n):
    room["n"] = n
    room["started"] = time.time()
    for p in room["players"].values():
        p.update(pick=None, win=False, gained=0)
    _move(room, "question")


def _tick(room):
    """Révèle la réponse dès que tout le monde a répondu ou que le temps est écoulé."""
    if room["phase"] != "question":
        return
    limit = _limit(room)
    everyone = room["players"] and all(p["pick"] for p in room["players"].values())
    if everyone or limit and time.time() - room["started"] >= limit:
        _reveal(room)


def _left(room):
    limit = _limit(room) if room["phase"] == "question" else None
    return max(0, round(limit - (time.time() - room["started"]))) if limit else None


def _ranking(room):
    rows = sorted(room["players"].values(), key=lambda p: -p["score"])
    return [{"name": p["name"], "score": p["score"], "gained": p["gained"], "win": p["win"],
             "answered": bool(p["pick"]), "rank": 1 + sum(o["score"] > p["score"] for o in rows)} for p in rows]


def _screen(code, room):
    """Ce que l'écran principal affiche."""
    _tick(room)
    out = {"code": code, "phase": room["phase"], "n": room["n"], "version": room["version"],
           "total": len(room["questions"]), "players": _ranking(room), "left": _left(room), "limit": None}
    if room["phase"] in ("question", "reveal"):
        q = dict(room["questions"][room["n"]])
        out["limit"] = _limit(room) if room["phase"] == "question" else None
        if room["phase"] == "question":
            for secret in ("answer", "title", "poster", "detail", "kind", "id"):
                q.pop(secret, None)
        else:
            picks = [p["pick"][0] for p in room["players"].values() if p["pick"]]
            out["counts"] = [picks.count(i) for i in range(len(q["choices"]))]
        out["question"] = q
    return out


def create(body):
    questions = quiz.build(str(body.get("mode", "mix")), body.get("each", 10), bool(body.get("family")),
                           str(body.get("level", "progressive")))["questions"]
    with lock:
        now = time.time()
        for code in [c for c, r in rooms.items() if now - r["touched"] > IDLE]:
            del rooms[code]
        while len(rooms) >= 5:
            del rooms[min(rooms, key=lambda c: rooms[c]["touched"])]
        code = str(secrets.randbelow(9000) + 1000)
        while code in rooms:
            code = str(secrets.randbelow(9000) + 1000)
        room = rooms[code] = {"questions": questions, "timer": bool(body.get("timer")), "phase": "lobby",
                              "n": 0, "version": 0, "players": {}, "touched": now, "started": now}
        return _screen(code, room)


def screen(code):
    with lock:
        room = _room(code)
        room["touched"] = time.time()
        return _screen(str(code), room)


def advance(body):
    """L'écran principal passe à la suite ; une demande en retard ne fait rien sauter."""
    with lock:
        room = _room(body.get("code"))
        _tick(room)
        room["touched"] = time.time()
        if body.get("phase") == room["phase"] and body.get("n") == room["n"]:
            if room["phase"] == "lobby":
                if not room["players"]:
                    raise RuntimeError("Attends qu'au moins un joueur ait rejoint la partie.")
                _ask(room, 0)
            elif room["phase"] == "question":
                _reveal(room)
            elif room["phase"] == "reveal":
                if room["n"] + 1 < len(room["questions"]):
                    _ask(room, room["n"] + 1)
                else:
                    _move(room, "end")
        return _screen(str(body.get("code")), room)


def close(code):
    with lock:
        rooms.pop(str(code), None)
    return {"ok": True}


def join(body):
    name = " ".join(str(body.get("name", "")).split())[:16]
    if not name:
        raise RuntimeError("Écris ton prénom.")
    with lock:
        now = time.time()
        _misses[:] = [t for t in _misses if now - t < 60]
        if len(_misses) >= 20:
            raise RuntimeError("Trop de codes faux. Réessaie dans une minute.")
        try:
            room = _room(body.get("code"))
        except RuntimeError:
            _misses.append(now)
            raise RuntimeError("Aucune partie avec ce code.") from None
        if any(p["name"].casefold() == name.casefold() for p in room["players"].values()):
            raise RuntimeError("Ce prénom est déjà pris.")
        if len(room["players"]) >= MAX_PLAYERS:
            raise RuntimeError("La partie est complète.")
        token = secrets.token_urlsafe(12)
        room["players"][token] = {"name": name, "score": 0, "streak": 0, "pick": None, "win": False, "gained": 0}
        return {"token": token}


def _player(code, token):
    room = _room(code)
    player = room["players"].get(str(token))
    if not player:
        raise RuntimeError(GONE)
    return room, player


def view(code, token):
    """Ce que voit le téléphone d'un joueur."""
    with lock:
        room, me = _player(code, token)
        _tick(room)
        ranking = _ranking(room)
        out = {"phase": room["phase"], "n": room["n"], "total": len(room["questions"]), "left": _left(room),
               "name": me["name"], "score": me["score"], "streak": me["streak"], "players": len(ranking),
               "rank": next(r["rank"] for r in ranking if r["name"] == me["name"])}
        if room["phase"] in ("question", "reveal"):
            q = room["questions"][room["n"]]
            out["question"] = {k: q[k] for k in ("type", "prompt", "choices", "emoji", "text", "level") if k in q}
            out["picked"] = me["pick"][0] if me["pick"] else None
            if room["phase"] == "reveal":
                out.update(answer=q["answer"], title=q["title"], win=me["win"], gained=me["gained"])
        if room["phase"] in ("reveal", "end"):
            out["ranking"] = [{k: r[k] for k in ("name", "score", "rank")} for r in ranking]
        return out


def answer(body):
    with lock:
        room, me = _player(body.get("code"), body.get("token"))
        _tick(room)
        choice = body.get("choice")
        if (room["phase"] == "question" and body.get("n") == room["n"] and not me["pick"]
                and choice in range(len(room["questions"][room["n"]]["choices"]))):
            me["pick"] = (int(choice), time.time() - room["started"])
            _tick(room)
    return {"ok": True}
