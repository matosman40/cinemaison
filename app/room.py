"""Quiz à plusieurs : un écran affiche les questions, chacun répond sur son téléphone.

Les parties vivent en mémoire. Un joueur ne connaît que le code de la partie et son jeton :
il n'a accès à rien d'autre dans l'application, et la bonne réponse ne lui est envoyée qu'à la fin.
"""
import random
import secrets
import threading
import time
import urllib.parse

import quiz
import quiz_awards
import quiz_match
import quiz_scores
import relay
import tunnel

MAX_PLAYERS = 12
IDLE = 2 * 3600                                          # une partie abandonnée s'efface
LIMITS = {"easy": 30, "normal": 20, "hard": 10}          # chrono, en secondes (+10 pour une vidéo ou un casse-tête)
BUZZ = 10                                                # secondes pour répondre après avoir buzzé
TEAMS = ("Rouges", "Bleus")
AWAY = 20                                                # secondes sans nouvelles d'un téléphone
GONE = "Cette partie est terminée."
AVATARS = ("🦊", "🐼", "🐸", "🦁", "🐨", "🐵", "🦄", "🐙", "🐧", "🐝", "🦖", "🐳", "🤖", "👻", "🧙", "🚀")
REACTIONS = ("👏", "😂", "😮", "😭", "🔥", "❤️", "👎", "🎉")
STAKES = (0, 25, 50, 100)                                # mise de la dernière question, en % des points
LIVES = 3
INTRO = 3.5                                              # secondes d'annonce d'une manche
BET = 20                                                 # secondes pour miser
lock = threading.Lock()
rooms = {}
_misses = []                                             # codes faux récents, contre les essais en série


def _room(code):
    room = rooms.get(str(code))
    if not room or time.time() - room["touched"] > IDLE:
        raise RuntimeError(GONE)
    return room


def _fresh():
    """Ce qu'un joueur remet à zéro à chaque partie."""
    return {"score": 0, "streak": 0, "pick": None, "win": False, "gained": 0, "half": 1, "thief": 1, "steal": False,
            "locked": False, "hidden": [], "hinted": False, "listed": False, "good": 0, "asked": 0, "before": 0,
            "stake": None, "bet": 0, "lives": LIVES, "times": [], "best_streak": 0, "types": {}, "written": 0,
            "mid_rank": 0, "reacted": 0}


def _alive(room, player):
    return not room["elimination"] or player["lives"] > 0


def _weight(room, player):
    """Ce qui classe un joueur : les vies restantes en élimination, puis les points."""
    return (player["lives"] if room["elimination"] else 0, player["score"])


def _ordered(room):
    return sorted(room["players"].values(), key=lambda p: _weight(room, p), reverse=True)


def _question(room):
    return room["questions"][room["n"]]


def _limit(room):
    q = _question(room)
    slow = q["type"] in ("video", "puzzle", "order", "intrus")
    base = room["seconds"] or LIMITS[q["level"]]
    return base + (10 if slow or q.get("free") else 0) if room["timer"] else None


def _move(room, phase):
    room["phase"] = phase
    room["paused"] = 0
    room["version"] += 1


def _hidden(q, player, half=False):
    """Les mauvaises réponses qu'un joueur ne voit pas : l'aide « enfant », puis le joker."""
    if q.get("ask"):
        return player["hidden"]
    wrong = [i for i in range(len(q["choices"])) if i != q["answer"] and i not in player["hidden"]]
    visible = len(q["choices"]) - len(player["hidden"])
    count = len(wrong) - len(wrong) // 2 if half else visible - min(3, visible - 1)
    return player["hidden"] + random.sample(wrong, max(0, min(count, len(wrong))))


def _writes(q, player):
    """Ce joueur écrit-il sa réponse ? Un enfant garde des propositions, et au choix on peut les afficher."""
    return bool(q.get("free")) and not player["junior"] and not player["listed"]


def _correct(q, player, value):
    if isinstance(value, str):
        return quiz_match.matches(value, q["accept"])
    if q.get("ask") == "year" and player["junior"]:
        q = {**q, "tolerance": q["tolerance"] + 2}
    return quiz.right(q, value)


def _award(room, player, base):
    q = _question(room)
    player["win"] = True
    player["good"] += 1
    player["streak"] += 1
    player["best_streak"] = max(player["best_streak"], player["streak"])
    player["types"][q["type"]] = player["types"].get(q["type"], 0) + 1
    if player["pick"]:
        player["times"].append(player["pick"][1])
        player["written"] += int(isinstance(player["pick"][0], str))
    factor = 3 if player["streak"] >= 5 else 2 if player["streak"] >= 3 else 1      # les séries multiplient les points
    player["gained"] += base * factor * (2 if q.get("double") else 1)


def _points(delay):
    """100 points par bonne réponse, et jusqu'à 100 de plus pour la rapidité."""
    return 100 + max(0, round(100 * (1 - delay / 30)))


def _unveiled(room):
    """Image qui se dévoile : répondre tôt rapporte bien plus."""
    return room["unveil"] and _question(room)["type"] in ("image", "poster")


def _worth(room, delay):
    if not _unveiled(room):
        return _points(delay)
    window = _limit(room) or 20
    return 50 + round(250 * max(0, min(1, 1 - delay / window)))


def _bonus(room, value):
    """Au choix de chacun : écrire sans voir les propositions rapporte le double."""
    return 2 if room["both"] and isinstance(value, str) else 1


def _reveal(room):
    q = _question(room)
    if not room["buzzer"]:
        for p in room["players"].values():
            p["before"] = p["streak"]
            if p["pick"] and _correct(q, p, p["pick"][0]):
                _award(room, p, _worth(room, p["pick"][1]) * _bonus(room, p["pick"][0]))
            else:
                p["streak"] = 0
    for p in room["players"].values():
        if p["stake"] and room["n"] + 1 == len(room["questions"]) and _alive(room, p):
            p["bet"] = p["score"] * p["stake"] // 100          # la mise de la dernière question
            p["gained"] += p["bet"] if p["win"] else -p["bet"]
        p["score"] += p["gained"]
    # vol : un joueur qui a trouvé prend 100 points au mieux classé des autres
    for p in [p for p in room["players"].values() if p["steal"] and p["win"]]:
        others = [o for o in room["players"].values()
                  if o is not p and _alive(room, o) and (not room["teams"] or o["team"] != p["team"])]
        if others:
            target = max(others, key=lambda o: o["score"])
            taken = min(100, target["score"])
            target["score"] -= taken
            p["score"] += taken
            p["gained"] += taken
    if room["elimination"] and not room["buzzer"]:
        alive = [p for p in room["players"].values() if _alive(room, p)]
        failed = [p for p in alive if not p["win"]]
        if len(failed) == len(alive) and all(p["lives"] == 1 for p in failed):
            failed = []                                        # tous rateraient leur dernière vie : on rejoue
        for p in failed:
            p["lives"] -= 1
    right = [p for p in room["players"].values() if p["win"]]
    fastest = min((p for p in right if p["pick"]), key=lambda p: p["pick"][1], default=None)
    room["history"].append({"title": q["title"], "type": q["type"], "good": len(right), "players": len(room["players"]),
                            "fastest": (fastest["name"], round(fastest["pick"][1], 1)) if fastest else None})
    if room["n"] + 1 == (len(room["questions"]) + 1) // 2:     # à mi-parcours, pour saluer les remontées
        for i, p in enumerate(_ordered(room)):
            p["mid_rank"] = i + 1
    room["buzz"] = None
    room["revealed"] = time.time()
    _move(room, "reveal")


def _ask(room, n):
    q = room["questions"][n]
    intro = INTRO if room["rounds"] and q.get("round") else 0     # l'annonce de manche ne mange pas le chrono
    room.update(n=n, intro=intro, started=time.time() + intro, buzz=None, buzzed=0)
    for p in room["players"].values():
        p.update(pick=None, win=False, gained=0, bet=0, steal=False, locked=False, hidden=[], hinted=False, listed=False)
        if _alive(room, p):
            p["asked"] += 1
        if p["junior"] and not q.get("ask"):
            p["hidden"] = _hidden(q, p)
    _move(room, "question")


def _miss(room, player):
    """Buzzer : une mauvaise réponse ou un silence coûte 50 points et passe la main."""
    player.update(locked=True, streak=0)
    if room["elimination"]:
        player["lives"] = max(0, player["lives"] - 1)
    player["score"] = max(0, player["score"] - 50)
    room["buzz"] = None
    room["version"] += 1


def _keep(room):
    """La partie est finie : bilan, récompenses, et les points rejoignent les profils."""
    rows = _ranking(room)
    players = _ordered(room)
    room["awards"] = quiz_awards.badges(players, room["history"], room["elimination"])
    room["recap"] = quiz_awards.recap(players, room["history"])
    try:
        quiz_scores.record([{**row, "good": p["good"], "asked": p["asked"],
                             "badges": [a["badge"] for a in room["awards"] if a["name"] == p["name"]]}
                            for row, p in zip(rows, players)])
    except OSError:
        pass                                             # disque plein : la partie se termine quand même


def _over(room):
    """Plus de question, ou un seul survivant."""
    if room["n"] + 1 >= len(room["questions"]):
        return True
    return room["elimination"] and len(room["players"]) > 1 and sum(_alive(room, p) for p in room["players"].values()) <= 1


def _step(room):
    """Passe à l'étape suivante : question, réponse, question… puis le classement."""
    if room["phase"] == "lobby":
        if not room["players"]:
            raise RuntimeError("Attendez qu'au moins un joueur ait rejoint la partie.")
        _ask(room, 0)
    elif room["phase"] == "question":
        _reveal(room)
    elif room["phase"] == "bet":
        _ask(room, room["n"] + 1)
    elif room["phase"] == "reveal":
        if _over(room):
            _move(room, "end")
            _keep(room)
        elif room["wager"] and room["n"] + 2 == len(room["questions"]):
            room["started"] = time.time()
            _move(room, "bet")
        else:
            _ask(room, room["n"] + 1)


def _tick(room):
    """Révèle la réponse dès que tout le monde a répondu ou que le temps est écoulé,
    puis, en enchaînement automatique, passe à la question suivante."""
    if room["paused"]:
        return
    if room["phase"] == "reveal" and room["auto"] and time.time() - room["revealed"] >= room["auto"]:
        return _step(room)
    if room["phase"] == "bet":
        playing = [p for p in room["players"].values() if _alive(room, p)]
        if all(p["stake"] is not None for p in playing) or time.time() - room["started"] >= BET:
            _step(room)
        return
    if room["phase"] != "question":
        return
    limit = _limit(room)
    now = time.time()
    playing = [p for p in room["players"].values() if _alive(room, p)]
    if room["buzzer"]:
        if room["buzz"] and now - room["buzzed"] >= BUZZ:
            _miss(room, room["players"][room["buzz"]])
        done = playing and all(p["locked"] or not _alive(room, p) for p in playing)
        if done or not room["buzz"] and limit and now - room["started"] >= limit:
            _reveal(room)
        return
    everyone = playing and all(p["pick"] for p in playing)
    if everyone or limit and now - room["started"] >= limit:
        _reveal(room)


def _wait(room):
    """Secondes d'annonce de manche avant que la question s'ouvre."""
    if room["phase"] != "question" or not room["intro"]:
        return 0
    return max(0, round(room["started"] - (room["paused"] or time.time()), 1))


def _left(room):
    now = room["paused"] or time.time()
    if room["phase"] == "bet":
        return max(0, round(BET - (now - room["started"])))
    if room["phase"] != "question":
        return None
    if room["buzz"]:
        return max(0, round(BUZZ - (now - room["buzzed"])))
    limit = _limit(room)
    return max(0, min(limit, round(limit - (now - room["started"])))) if limit else None


def _next_in(room):
    """Secondes avant la question suivante, en enchaînement automatique."""
    if room["phase"] != "reveal" or not room["auto"]:
        return None
    return max(0, round(room["auto"] - ((room["paused"] or time.time()) - room["revealed"])))


def _ranking(room):
    rows = _ordered(room)
    shown = room["phase"] == "reveal"                    # les réponses écrites ne se voient qu'à la correction
    return [{"name": p["name"], "score": p["score"], "gained": p["gained"], "win": p["win"], "team": p["team"],
             "junior": p["junior"], "locked": p["locked"], "answered": bool(p["pick"]), "avatar": p["avatar"],
             "streak": p["streak"], "lives": p["lives"] if room["elimination"] else None, "out": not _alive(room, p),
             "betted": p["stake"] is not None, "bet": p["bet"],
             "typed": p["pick"][0] if shown and p["pick"] and isinstance(p["pick"][0], str) else "",
             "rank": 1 + sum(_weight(room, o) > _weight(room, p) for o in rows)} for p in rows]


def _teams(room):
    """Le score d'une équipe est la moyenne de ses joueurs : elles n'ont pas besoin d'être égales."""
    if not room["teams"]:
        return None
    out = []
    for i, name in enumerate(TEAMS):
        scores = [p["score"] for p in room["players"].values() if p["team"] == i]
        out.append({"team": i, "name": name, "score": round(sum(scores) / len(scores)) if scores else 0, "players": len(scores)})
    return out


def _holder(room):
    return room["players"][room["buzz"]]["name"] if room["buzz"] else ""


def _screen(code, room):
    """Ce que l'écran principal affiche."""
    _tick(room)
    out = {"code": code, "public": room["public"], "problem": room["problem"], "phase": room["phase"], "n": room["n"], "version": room["version"],
           "total": len(room["questions"]), "players": _ranking(room), "teams": _teams(room), "left": _left(room),
           "next_in": _next_in(room), "paused": bool(room["paused"]), "auto": room["auto"], "wanted": room["wanted"],
           "limit": None, "buzzer": room["buzzer"], "buzz": _holder(room), "wait": _wait(room),
           "elimination": room["elimination"], "reactions": room["reactions"],
           "last": room["phase"] == "reveal" and _over(room)}
    if room["phase"] == "bet":
        out["next_type"] = room["questions"][room["n"] + 1]["type"]
    if room["phase"] == "question" and _unveiled(room):
        out["worth"] = _worth(room, max(0, (room["paused"] or time.time()) - room["started"]))
    if room["phase"] in ("question", "reveal"):
        q = dict(_question(room))
        out["limit"] = (BUZZ if room["buzz"] else _limit(room)) if room["phase"] == "question" else None
        if room["phase"] == "question":
            for secret in ("answer", "title", "poster", "detail", "kind", "id", "key", "accept", "hint", "original"):
                q.pop(secret, None)
            if q.get("free"):
                q.pop("choices", None)                   # l'écran ne souffle pas la réponse
        elif not q.get("ask") and not q.get("free"):
            picks = [p["pick"][0] for p in room["players"].values() if p["pick"]]
            out["counts"] = [picks.count(i) for i in range(len(q["choices"]))]
        if q.get("free") and room["both"]:
            q["both"] = True
        out["question"] = q
    if room["phase"] == "end":
        out.update(general=quiz_scores.ranking()[:10], awards=room["awards"], recap=room["recap"])
    return out


def _number(body, key, low, high):
    try:
        return max(low, min(high, int(body.get(key) or 0)))
    except (TypeError, ValueError):
        return 0


def _questions(body):
    modes = body.get("modes") if isinstance(body.get("modes"), list) else str(body.get("mode", "mix"))
    # réponses : propositions, à écrire, ou au choix de chaque joueur
    answers = str(body.get("answers") or ("write" if body.get("free") else "list"))
    questions = quiz.build(modes, body.get("each", 10), bool(body.get("family")),
                           str(body.get("level", "progressive")), final=bool(body.get("final")),
                           free=answers != "list", decades=body.get("decades"),
                           countries=body.get("countries"), worlds=body.get("worlds"),
                           rounds=bool(body.get("rounds")))["questions"]
    return questions, answers


def _missing(body, questions):
    """Des filtres serrés ne donnent pas toujours le nombre demandé : on le dit à l'organisateur."""
    wanted = max(3, min(_number(body, "each", 0, 60) or 10, 60))
    return wanted if len(questions) < wanted else 0


def create(body, studio=False):
    seconds, auto = _number(body, "seconds", -1, 120), _number(body, "reveal", 0, 60)
    questions, answers = _questions(body)
    public, problem = tunnel.status()
    public = relay.address(public) or public            # l'adresse fixe, si le relais est à jour
    digits = 6 if public else 4                          # sur Internet, un code plus long
    with lock:
        now = time.time()
        for code in [c for c, r in rooms.items() if now - r["touched"] > IDLE]:
            del rooms[code]
        while len(rooms) >= 5:
            del rooms[min(rooms, key=lambda c: rooms[c]["touched"])]
        code = ""
        while not code or code in rooms:
            code = str(secrets.randbelow(9 * 10 ** (digits - 1)) + 10 ** (digits - 1))
        # sans chrono, un joueur absent bloquerait l'enchaînement automatique
        timer = seconds >= 0 or bool(auto) if studio else bool(body.get("timer")) or bool(auto)
        room = rooms[code] = {"questions": questions, "timer": timer, "seconds": max(0, seconds), "auto": auto, "studio": studio, "both": answers == "both", "settings": dict(body), "wanted": _missing(body, questions),
                              "paused": 0, "revealed": 0, "teams": bool(body.get("teams")),
                              "rounds": bool(body.get("rounds")), "unveil": bool(body.get("unveil")),
                              "wager": bool(body.get("wager")), "elimination": bool(body.get("elimination")),
                              "history": [], "awards": [], "recap": [], "reactions": [], "reaction": 0, "intro": 0,
                              "buzzer": bool(body.get("buzzer")), "phase": "lobby", "n": 0, "version": 0, "players": {},
                              "touched": now, "started": now, "buzz": None, "buzzed": 0, "public": public, "problem": problem}
        return _screen(code, room)


def again(body):
    """Revanche : mêmes joueurs, mêmes réglages, nouvelles questions. Les téléphones suivent tout seuls."""
    code = str(body.get("code"))
    with lock:
        settings = _room(code)["settings"]
    questions, _ = _questions(settings)                  # hors verrou : TMDB et Apple prennent leur temps
    with lock:
        room = _room(code)
        if room["phase"] == "end":
            room.update(questions=questions, wanted=_missing(settings, questions), n=0, paused=0, buzz=None, touched=time.time())
            room.update(history=[], awards=[], recap=[], reactions=[])
            for p in room["players"].values():
                p.update(_fresh())
            _move(room, "lobby")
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
            _step(room)
        return _screen(str(body.get("code")), room)


def close(code):
    with lock:
        rooms.pop(str(code), None)
    return {"ok": True}


def _guess(code):
    """La partie visée par un nouvel arrivant, avec un frein aux essais de codes au hasard."""
    now = time.time()
    _misses[:] = [t for t in _misses if now - t < 60]
    if len(_misses) >= 20:
        raise RuntimeError("Trop de codes faux. Réessaie dans une minute.")
    try:
        return _room(code)
    except RuntimeError:
        _misses.append(now)
        raise RuntimeError("Aucune partie avec ce code.") from None


def _smaller(room):
    """L'équipe qui a le moins de joueurs."""
    counts = [sum(p["team"] == i for p in room["players"].values()) for i in range(2)]
    return counts.index(min(counts))


def peek(code):
    """Avant de s'inscrire : la partie se joue-t-elle par équipes ?"""
    with lock:
        room = _guess(code)
        here = {p["name"].casefold() for p in room["players"].values()}
        known = [n for n in quiz_scores.names() if n.casefold() not in here]
        return {"teams": list(TEAMS) if room["teams"] else None, "suggest": _smaller(room), "known": known,
                "avatars": list(AVATARS), "mine": quiz_scores.avatars(known),
                "taken": [p["avatar"] for p in room["players"].values()]}


def join(body):
    name = " ".join(str(body.get("name", "")).split())[:16]
    if not name:
        raise RuntimeError("Écris ton prénom.")
    with lock:
        room = _guess(body.get("code"))
        for old, p in list(room["players"].items()):
            if p["name"].casefold() == name.casefold():
                if time.time() - p["seen"] < AWAY:
                    raise RuntimeError("Ce prénom est déjà pris.")
                token = secrets.token_urlsafe(12)          # son téléphone ne répond plus : il reprend sa place
                room["players"][token] = room["players"].pop(old)
                p["seen"] = time.time()
                if room["buzz"] == old:
                    room["buzz"] = token
                return {"token": token}
        if len(room["players"]) >= MAX_PLAYERS:
            raise RuntimeError("La partie est complète.")
        token = secrets.token_urlsafe(12)
        team = body.get("team") if body.get("team") in (0, 1) else _smaller(room)
        avatar = body.get("avatar")
        if avatar not in AVATARS:
            taken = {p["avatar"] for p in room["players"].values()}
            avatar = secrets.choice([a for a in AVATARS if a not in taken])
        me = room["players"][token] = {**_fresh(), "name": name, "avatar": avatar, "junior": bool(body.get("junior")),
                                       "remote": bool(body.get("remote")), "team": team if room["teams"] else None, "seen": time.time()}
        if room["elimination"] and room["phase"] != "lobby":    # arrivé en route : autant de vies que le moins bien loti
            me["lives"] = min((p["lives"] for p in room["players"].values() if p is not me and p["lives"]), default=1)
        room["version"] += 1
        if room["phase"] in ("question", "reveal"):        # arrivé en cours de route
            me["asked"] = 1
            q = _question(room)
            if me["junior"] and not q.get("ask"):
                me["hidden"] = _hidden(q, me)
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
        me["seen"] = time.time()
        _tick(room)
        ranking = _ranking(room)
        out = {"phase": room["phase"], "n": room["n"], "total": len(room["questions"]), "left": _left(room),
               "version": room["version"], "name": me["name"], "score": me["score"], "streak": me["streak"],
               "players": len(ranking), "team": me["team"], "teams": _teams(room), "buzzer": room["buzzer"],
               "paused": bool(room["paused"]), "next_in": _next_in(room),
               "rank": next(r["rank"] for r in ranking if r["name"] == me["name"]),
               "avatar": me["avatar"], "wait": _wait(room), "elimination": room["elimination"],
               "lives": me["lives"] if room["elimination"] else None, "out": not _alive(room, me), "bet": me["bet"]}
        if room["phase"] == "bet":
            out.update(stakes=list(STAKES), stake=me["stake"], next_type=room["questions"][room["n"] + 1]["type"])
        if room["phase"] == "question" and _unveiled(room):
            out["worth"] = _worth(room, max(0, (room["paused"] or time.time()) - room["started"]))
        if room["phase"] in ("question", "reveal"):
            q = _question(room)
            out["question"] = {k: q[k] for k in ("type", "ask", "prompt", "choices", "emoji", "text", "level", "double",
                                                 "min", "max", "round") if k in q}
            if me["remote"]:
                out["media"] = _media(q, str(code), str(token), room["phase"] == "reveal")
                out["level"] = q["level"]
            if _writes(q, me):
                out["question"].pop("choices", None)
                out["question"]["free"] = True
                if room["both"]:
                    out["question"]["both"] = True
                if me["hinted"]:
                    out["question"]["hint"] = q["hint"]
            picked = me["pick"][0] if me["pick"] else None
            out.update(picked=picked, hidden=me["hidden"], half=me["half"], thief=me["thief"], stealing=me["steal"],
                       locked=me["locked"], buzz=_holder(room), mine=room["buzz"] == str(token))
            if room["phase"] == "reveal":
                out.update(answer=q["answer"], title=q["title"], win=me["win"], gained=me["gained"])
                if _writes(q, me):
                    out.pop("answer")
        if room["phase"] in ("lobby", "end"):
            out["profile"] = quiz_scores.profile(me["name"])
        if room["phase"] == "end":
            out["general"] = quiz_scores.ranking()[:10]
            out.update(awards=room["awards"], recap=room["recap"])
        if room["phase"] in ("reveal", "end"):
            out["ranking"] = [{k: r[k] for k in ("name", "score", "rank", "team", "avatar", "streak", "lives", "out")}
                              for r in ranking]
        return out


def _media(q, code, token, revealed):
    """Image, portraits, extrait ou musique : pour jouer sans voir l'écran principal."""
    def address(value, what):
        if not value.startswith("/api/image?"):
            return value
        return "/api/play/media?" + urllib.parse.urlencode({"code": code, "token": token, "what": what})
    out = {k: q[k] for k in ("videos", "audio", "people", "tiles", "sharp") if k in q}
    if q.get("image"):
        out["image"] = address(q["image"], "image")
    if revealed and q.get("poster"):
        out["poster"] = address(q["poster"], "poster")
    return out


def picture(code, token, what):
    """Le chemin Plex (et la taille) d'une image de la question en cours."""
    with lock:
        room, _ = _player(code, token)
        if room["phase"] not in ("question", "reveal") or what not in ("image", "poster"):
            return None
        if what == "poster" and room["phase"] != "reveal":
            return None
        value = str(_question(room).get(what, ""))
    found = urllib.parse.parse_qs(urllib.parse.urlsplit(value).query)
    return (found["p"][0], 780, 440) if value.startswith("/api/image?") else None


def kick(body):
    """Retire un joueur avant le début : un intrus, ou un prénom mal tapé."""
    with lock:
        room = _room(body.get("code"))
        if room["phase"] == "lobby":
            for token in [t for t, p in room["players"].items() if p["name"] == body.get("name")]:
                del room["players"][token]
                room["version"] += 1
        return _screen(str(body.get("code")), room)


def _active(body):
    """Le joueur et sa partie, si une question est bien en cours."""
    room, me = _player(body.get("code"), body.get("token"))
    _tick(room)
    open_ = room["phase"] == "question" and body.get("n") == room["n"] and not room["paused"]
    return room, me, open_ and not _wait(room) and _alive(room, me)


def buzz(body):
    with lock:
        room, me, open_ = _active(body)
        if open_ and room["buzzer"] and not room["buzz"] and not me["locked"]:
            room.update(buzz=str(body.get("token")), buzzed=time.time())
            room["version"] += 1
    return {"ok": True}


def joker(body):
    with lock:
        room, me, open_ = _active(body)
        if open_ and not me["pick"]:
            q = _question(room)
            if body.get("joker") == "half" and me["half"] and not q.get("ask"):
                if _writes(q, me):
                    me.update(half=0, hinted=True)       # sans propositions, le joker donne un indice
                else:
                    me.update(half=0, hidden=_hidden(q, me, half=True))
            elif body.get("joker") == "steal" and me["thief"]:
                me.update(thief=0, steal=True)
    return {"ok": True}


def listing(body):
    """Au choix : le joueur préfère voir les propositions, et renonce au double des points."""
    with lock:
        room, me, open_ = _active(body)
        if open_ and room["both"] and not me["pick"] and not me["listed"]:
            me["listed"] = True
            room["version"] += 1
    return {"ok": True}


def bet(body):
    """Avant la dernière question : chacun mise une part de ses points."""
    with lock:
        room, me = _player(body.get("code"), body.get("token"))
        _tick(room)
        if room["phase"] == "bet" and not room["paused"] and me["stake"] is None and body.get("stake") in STAKES and _alive(room, me):
            me["stake"] = body["stake"]
            room["version"] += 1
            _tick(room)
    return {"ok": True}


def react(body):
    """Un emoji lancé depuis un téléphone, qui traverse l'écran principal."""
    with lock:
        room, me = _player(body.get("code"), body.get("token"))
        now = time.time()
        if body.get("emoji") in REACTIONS and now - me["reacted"] >= 0.8:
            me["reacted"] = now
            room["reaction"] += 1
            room["reactions"] = (room["reactions"] + [{"id": room["reaction"], "emoji": body["emoji"], "name": me["name"]}])[-12:]
    return {"ok": True}


def _valid(q, player, value):
    if _writes(q, player):
        return isinstance(value, str) and 0 < len(value.strip()) <= 80
    if q.get("ask") == "year":
        return isinstance(value, int) and q["min"] <= value <= q["max"]
    if q.get("ask") == "order":
        return isinstance(value, list) and sorted(map(str, value)) == [str(i) for i in range(len(q["choices"]))]
    return isinstance(value, int) and value in range(len(q["choices"]))


def answer(body):
    with lock:
        room, me, open_ = _active(body)
        choice = body.get("choice")
        if not open_ or me["pick"] or not _valid(_question(room), me, choice):
            return {"ok": True}
        if room["buzzer"]:
            if room["buzz"] != str(body.get("token")):
                return {"ok": True}
            me["pick"] = (choice, time.time() - room["started"])
            if _correct(_question(room), me, choice):
                _award(room, me, (_worth(room, me["pick"][1]) if _unveiled(room) else 200) * _bonus(room, choice))
                _reveal(room)
            else:
                _miss(room, me)
        else:
            me["pick"] = (choice, time.time() - room["started"])
        _tick(room)
    return {"ok": True}


def accept(body):
    """Le maître du jeu compte juste une réponse écrite que la correction a refusée."""
    with lock:
        room = _room(body.get("code"))
        if room["phase"] == "reveal" and body.get("n") == room["n"] and not room["buzzer"]:
            for p in room["players"].values():
                if p["name"] == body.get("name") and not p["win"] and p["pick"] and isinstance(p["pick"][0], str):
                    p["streak"] = p["before"]
                    already = p["gained"]                       # une mise perdue a pu être retirée
                    p["gained"] = 0
                    _award(room, p, _worth(room, p["pick"][1]) * _bonus(room, p["pick"][0]))
                    p["gained"] += p["bet"]
                    p["score"] = max(0, p["score"] + p["gained"] - already)
                    if room["elimination"]:
                        p["lives"] = min(LIVES, p["lives"] + 1)     # la vie perdue est rendue
                    room["history"][-1]["good"] += 1
                    room["version"] += 1
        return _screen(str(body.get("code")), room)


def pause(body):
    """Met la partie en pause, ou la reprend là où elle en était."""
    with lock:
        room = _room(body.get("code"))
        _tick(room)
        now = time.time()
        if body.get("paused") and not room["paused"] and room["phase"] in ("question", "reveal", "bet"):
            room["paused"] = now
            room["version"] += 1
        elif not body.get("paused") and room["paused"]:
            for key in ("started", "revealed", "buzzed"):
                room[key] += now - room["paused"]
            room["paused"] = 0
            room["version"] += 1
        room["touched"] = now
        return _screen(str(body.get("code")), room)


# ---------- le Studio : un écran ouvert avec le code organisateur, à la maison ou par le tunnel ----------
def studio_room(code):
    """Le Studio ne pilote que les parties créées depuis le Studio."""
    with lock:
        if not _room(code)["studio"]:
            raise RuntimeError(GONE)


def studio_rooms():
    with lock:
        now = time.time()
        return [{"code": code, "phase": r["phase"], "players": len(r["players"])}
                for code, r in rooms.items() if r["studio"] and now - r["touched"] <= IDLE]


def studio_view(out):
    """Les images de Plex passent par la porte du Studio : /api/image demande la session de l'application."""
    q = out.get("question")
    if q:
        for what in ("image", "poster"):
            if str(q.get(what, "")).startswith("/api/image?"):
                q[what] = "/api/studio/media?" + urllib.parse.urlencode({"code": out["code"], "what": what, "n": out["n"]})
    return out


def studio_picture(code, what):
    with lock:
        room = _room(code)
        if not room["studio"] or room["phase"] not in ("question", "reveal") or what not in ("image", "poster"):
            return None
        if what == "poster" and room["phase"] != "reveal":
            return None
        value = str(_question(room).get(what, ""))
    found = urllib.parse.parse_qs(urllib.parse.urlsplit(value).query)
    return (found["p"][0], 780, 440) if value.startswith("/api/image?") else None
