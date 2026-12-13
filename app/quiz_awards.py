"""Quiz : les badges et le bilan d'une partie."""

THEMES = {"video": "des extraits", "image": "des images", "poster": "des affiches", "cast": "des acteurs",
          "intrus": "de l'intrus", "story": "des résumés", "year": "des années", "order": "de la chronologie",
          "music": "de la musique", "rebus": "des rébus", "puzzle": "des casse-têtes", "kids": "des petits",
          "custom": "de la maison"}


def _best(players, value, least):
    """Le seul joueur en tête sur ce critère, s'il atteint le minimum ; pas de badge en cas d'égalité."""
    ranked = sorted(players, key=value, reverse=True)
    if not ranked or value(ranked[0]) < least or len(ranked) > 1 and value(ranked[1]) == value(ranked[0]):
        return None
    return ranked[0]


def badges(players, history, elimination=False):
    """players est dans l'ordre du classement final."""
    out = []

    def give(player, icon, label, why):
        if player:
            out.append({"name": player["name"], "avatar": player["avatar"], "icon": icon, "badge": f"{icon} {label}", "why": why})

    quick = [p for p in players if len(p["times"]) >= 2]
    if quick:
        p = min(quick, key=lambda p: sum(p["times"]) / len(p["times"]))
        give(p, "⚡", "Éclair", f"{sum(p['times']) / len(p['times']):.1f} s en moyenne".replace(".", ","))
    p = _best(players, lambda p: p["best_streak"], 3)
    give(p, "🔥", "En feu", f"{p['best_streak']} bonnes réponses d'affilée" if p else "")
    p = _best(players, lambda p: p["written"], 2)
    give(p, "✍️", "Sans filet", f"{p['written']} titres écrits" if p else "")
    if len(players) > 2:
        climbs = {p["name"]: p["mid_rank"] - i for i, p in enumerate(players, 1) if p["mid_rank"]}
        p = _best(players, lambda p: climbs.get(p["name"], 0), 1)
        give(p, "🚀", "Remontada", f"{climbs[p['name']]} place(s) gagnée(s)" if p else "")
    experts = 0
    for kind in dict.fromkeys(h["type"] for h in history):
        if experts < 2 and len(players) > 1 and sum(h["type"] == kind for h in history) >= 2:
            p = _best(players, lambda p: p["types"].get(kind, 0), 2)
            if p:
                experts += 1
                give(p, "🎯", "Expert " + THEMES.get(kind, "du thème"), f"{p['types'][kind]} trouvées")
    if elimination and len(players) > 1 and players[0]["lives"] and not players[1]["lives"]:
        give(players[0], "🛡️", "Survivant", "dernier debout")
    return out


def recap(players, history):
    """Les faits marquants, en une ligne chacun."""
    out = []
    if not history:
        return out
    if any(h["players"] > 1 for h in history):
        hard = min(history, key=lambda h: h["good"] / max(1, h["players"]))
        out.append({"icon": "🧗", "label": "La plus dure", "text": f"{hard['title']} : {hard['good']} sur {hard['players']}"})
    fast = [h for h in history if h["fastest"]]
    if fast:
        h = min(fast, key=lambda h: h["fastest"][1])
        out.append({"icon": "⏱️", "label": "Réponse éclair",
                    "text": f"{h['fastest'][0]} en {str(h['fastest'][1]).replace('.', ',')} s ({h['title']})"})
    streak = max(players, key=lambda p: p["best_streak"], default=None)
    if streak and streak["best_streak"] > 1:
        out.append({"icon": "🔗", "label": "Meilleure série", "text": f"{streak['name']} : {streak['best_streak']}"})
    total = sum(h["players"] for h in history)
    if total:
        out.append({"icon": "📊", "label": "Réussite de la table", "text": f"{round(100 * sum(h['good'] for h in history) / total)} %"})
    return out
