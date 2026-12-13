"""Quiz : casse-têtes sans emoji, année, ordre de sortie, intrus, affiche mystère et médiathèque Plex."""
import datetime
import random
import time
import urllib.parse

import core
import quiz_years
import tv

# charades : (lignes, titre, pour toute la famille)
CHARADES = [
    (("est un rongeur", "est un adjectif possessif : « … maison »", "est ce qu'on fait à la salade pour la mélanger : il la …"),
     "Ratatouille", 1),
    (("est un gros rocher", "est un pronom relatif"), "Rocky", 1),
    (("sonne à l'église pour les morts", "est le passé de « il dit »", "ouvre l'alphabet", "est le contraire de raison"), "Gladiator", 0),
    (("est le bruit qui précède le « tac » à l'envers : « tic, … »", "est une note de musique"), "Taxi", 1),
    (("est la première lettre de l'alphabet", "vient du verbe aller : « il … »", "est le contraire de tôt"), "Avatar", 1),
    (("est la première lettre", "est une note de musique", "est le cousin du cerf"), "Aladdin", 1),
    (("est un long siège dans un parc", "veut dire deux fois"), "Bambi", 1),
    (("sert à avancer en barque", "est le contraire de laid"), "Rambo", 0),
    (("est le contraire de « b » dans « a, b »", "est le pluriel de « mon »", "est le contraire d'un bureau pour dormir"),
     "Amélie", 1),
    (("est le participe passé du verbe lire", "sort du four du boulanger"), "Lupin", 1),
    (("est le serpent du Livre de la jungle", "est un pronom : « il … regarde »", "est un poisson apprécié en médaillons"),
     "Kaamelott", 1),
    (("guide les bateaux la nuit", "est le contraire de « stop » en anglais"), "Fargo", 0),
    (("est le contraire de « bon marché »", "est un vieux chiffon"), "Sherlock", 0),
    (("commence à la naissance", "est « roi » en anglais"), "Vikings", 0),
    (("est une plaque de pierre au sol", "est la carte la plus forte"), "Dallas", 1),
]
# titres déguisés : chaque mot est remplacé par un cousin
DISGUISED = [
    ("Le Monarque des félins", "Le Roi lion", 1), ("La Souveraine des flocons", "La Reine des neiges", 1),
    ("Les Molaires de l'océan", "Les Dents de la mer", 0), ("Le Mutisme des ovins", "Le Silence des agneaux", 0),
    ("Le Maître des bagues", "Le Seigneur des anneaux", 1), ("La Ravissante et le Monstre", "La Belle et la Bête", 1),
    ("Demi-tour en direction de demain", "Retour vers le futur", 1), ("L'Immense Azur", "Le Grand Bleu", 1),
    ("La Vaste Balade", "La Grande Vadrouille", 1), ("Le Souper des imbéciles", "Le Dîner de cons", 0),
    ("Les Hâlés pratiquent la glisse", "Les Bronzés font du ski", 1), ("La Ville de l'effroi", "La Cité de la peur", 0),
    ("L'Astre des primates", "La Planète des singes", 1), ("L'Ère du givre", "L'Âge de glace", 1),
    ("Le Composant numéro cinq", "Le Cinquième Élément", 1), ("Le Trait émeraude", "La Ligne verte", 0),
    ("Les Flibustiers des Antilles", "Pirates des Caraïbes", 1), ("Le Démon se vêt chez un grand couturier", "Le Diable s'habille en Prada", 1),
    ("L'Existence est magnifique", "La vie est belle", 1), ("La Minuscule Naïade", "La Petite Sirène", 1),
    ("L'Ouvrage de la forêt vierge", "Le Livre de la jungle", 1), ("Le Trépas aux fesses", "La Mort aux trousses", 0),
    ("Les Vigiles de la Voie lactée", "Les Gardiens de la Galaxie", 1), ("Les Ténèbres à la pinacothèque", "La Nuit au musée", 1),
    ("Les Bêtes extraordinaires", "Les Animaux fantastiques", 1), ("La Ronde des rimeurs évanouis", "Le Cercle des poètes disparus", 0),
    ("Le Voûté de la cathédrale parisienne", "Le Bossu de Notre-Dame", 1), ("Le Siège royal métallique", "Le Trône de fer", 0),
    ("La Demeure en feuilles à écrire", "La Casa de Papel", 0), ("Le Conflit des astres", "La Guerre des étoiles", 1),
]
TOLERANCE = {"easy": 3, "normal": 1, "hard": 0}
_plex = {}


def consonants(title):
    return "".join(c for c in tv.plain(title) if c.isalnum() and c not in "aeiou").upper()


def puzzle(prompt, text, title, pool, choices, detail=""):
    return {"type": "puzzle", "prompt": prompt, "text": text, "title": title, "kind": "puzzle", "detail": detail,
            **choices(title, pool)}


def brain_jobs(family, choices, films):
    """Casse-têtes : charades, titres déguisés et titres sans voyelles."""
    jobs = []
    ranks = ("Mon premier", "Mon deuxième", "Mon troisième", "Mon quatrième")
    charade_titles = [c[1] for c in CHARADES]
    for parts, title, ok in CHARADES:
        if ok or not family:
            text = "\n".join(f"{ranks[i]} {p}." for i, p in enumerate(parts)) + "\nMon tout est un film ou une série."
            jobs.append((f"charade:{title}", lambda t=text, n=title: puzzle("Charade", t, n, charade_titles, choices)))
    disguised_titles = [d[1] for d in DISGUISED]
    for hidden, title, ok in DISGUISED:
        if ok or not family:
            jobs.append((f"deguise:{title}", lambda h=hidden, n=title:
                         puzzle("Quel titre se cache sous ce déguisement ?", h, n, disguised_titles, choices)))
    long_titles = [f[1] for f in films if len(consonants(f[1])) >= 5]
    for _, title, ok in films:
        if (ok or not family) and title in long_titles:
            jobs.append((f"voyelles:{title}", lambda n=title:
                         puzzle("Ce titre a perdu ses voyelles et ses espaces.", consonants(n), n, long_titles, choices)))
    return jobs


def year_question(x, level, show):
    year = int(x["date"][:4])
    now = datetime.date.today().year
    start = min(year - random.randint(6, 24), now - 30)
    return {"type": "year", "ask": "year", "prompt": f"En quelle année est sorti « {x['title']} » ?",
            "image": "https://image.tmdb.org/t/p/w780" + x["backdrop"] if x["backdrop"] else "",
            "min": start, "max": min(now, start + 30) if start + 30 >= year else year, "tolerance": TOLERANCE[level],
            **show(x), "title": f"{x['title']} ({year})", "answer": year}


def order_question(films):
    """Trois films à remettre du plus ancien au plus récent, sortis des années différentes."""
    picked = []
    for x in random.sample(films, len(films)):
        if all(x["date"][:4] != y["date"][:4] for y in picked):
            picked.append(x)
        if len(picked) == 3:
            break
    if len(picked) < 3:
        return None
    by_date = sorted(picked, key=lambda x: x["date"])
    return {"type": "order", "ask": "order", "prompt": "Touchez ces films du plus ancien au plus récent.",
            "choices": [x["title"] for x in picked], "answer": [picked.index(x) for x in by_date],
            "title": " puis ".join(f"{x['title']} ({x['date'][:4]})" for x in by_date), "kind": "puzzle", "poster": ""}


def intruder_question(x, other, show):
    cfg = core.config()
    cast = core.tmdb(cfg, f"/{x['kind']}/{x['id']}/credits", language="fr-FR").get("cast", [])
    outside = core.tmdb(cfg, f"/{other['kind']}/{other['id']}/credits", language="fr-FR").get("cast", [])
    inside = {p["name"] for p in cast}
    intruder = next((p for p in outside[:5] if p["name"] not in inside), None)
    if len(cast) < 3 or not intruder:
        return None
    people = cast[:3] + [intruder]
    random.shuffle(people)
    names = [p["name"] for p in people]
    return {"type": "intrus", "prompt": f"Qui ne joue pas dans « {x['title']} » ?",
            "people": [{"name": p["name"], "photo": "https://image.tmdb.org/t/p/w342" + p["profile_path"]
                        if p.get("profile_path") else ""} for p in people],
            **show(x), "title": intruder["name"], "detail": f"Les trois autres jouent dans {x['title']}.",
            "choices": names, "answer": names.index(intruder["name"])}


def poster_question(x, pool, choices, show):
    """L'affiche sans son titre, découverte case par case."""
    found = core.tmdb(core.config(), f"/{x['kind']}/{x['id']}/images", include_image_language="null").get("posters", [])
    if not found:
        return None
    return {"type": "poster", "prompt": "À quel titre appartient cette affiche ?", "tiles": True,
            "image": "https://image.tmdb.org/t/p/w500" + random.choice(found[:5])["file_path"],
            **show(x), **choices(x["title"], [p["title"] for p in pool])}


def plex_items():
    cfg = core.config()
    key = (cfg["plex_url"], cfg["plex_token"])
    hit = _plex.get(key)
    if hit and time.time() - hit[0] < 900:
        return hit[1]
    plex = core.Plex(cfg)
    items = []
    for section in plex.call("/library/sections").get("Directory", []):
        if section.get("type") in ("movie", "show"):
            items += plex.paged(f"/library/sections/{section['key']}/all")
    _plex[key] = time.time(), items
    return items


def plex_image(path):
    return "/api/image?" + urllib.parse.urlencode({"w": 780, "h": 440, "p": path})


# noms des pays tels que Plex les écrit
PLEX_COUNTRIES = {"FR": ("france",), "US": ("united states of america", "united states", "usa"), "GB": ("united kingdom",),
                  "JP": ("japan",), "KR": ("south korea", "korea"), "ES": ("spain",), "IT": ("italy",), "ID": ("indonesia",)}


def plex_fits(item, eras=(), countries=(), worlds=()):
    year = int(item.get("year") or 0)
    if eras and not quiz_years.fits(year, eras):
        return False
    tags = lambda key: {str(x.get("tag", "")).lower() for x in item.get(key, [])}
    places = tags("Country")
    if countries and not places & {name for c in countries for name in PLEX_COUNTRIES[c]}:
        return False
    if not worlds:
        return True
    studio, drawn = str(item.get("studio", "")).lower(), bool(tags("Genre") & {"animation", "anime"})
    score = float(item.get("audienceRating") or item.get("rating") or 0)
    checks = {"cartoon": drawn, "manga": drawn and "japan" in places or "anime" in tags("Genre"),
              "disney": "disney" in studio, "pixar": "pixar" in studio, "ghibli": "ghibli" in studio,
              "cult": item.get("type") == "movie" and 0 < year <= 2012 and score >= 7.5}
    return any(checks[w] for w in worlds)


def plex_jobs(family, choices, masked, filters=((), (), ())):
    """Des questions sur la médiathèque de la maison : images et résumés."""
    try:
        items = plex_items()
    except (RuntimeError, OSError, ValueError, KeyError):
        return []
    if family:
        soft = {"animation", "family", "familial", "enfants"}
        items = [m for m in items if soft & {g.get("tag", "").lower() for g in m.get("Genre", [])}]
    if any(filters):
        items = [m for m in items if plex_fits(m, *filters)]
    titles = list(dict.fromkeys(m["title"] for m in items if m.get("title")))
    if len(titles) < 6:
        return []
    jobs = []
    for m in items:
        common = {"title": m.get("title", ""), "kind": "plex",
                  "poster": plex_image(m["thumb"]) if str(m.get("thumb", "")).startswith("/library/") else "",
                  "detail": f"Dans votre Plex, {m['year']}" if m.get("year") else "Dans votre Plex"}
        if str(m.get("art", "")).startswith("/library/"):
            jobs.append((f"plex:image:{m.get('ratingKey')}", lambda m=m, c=common: {
                "type": "image", "prompt": "De quel titre de votre Plex vient cette image ?",
                "image": plex_image(m["art"]), **c, **choices(m["title"], titles)}))
        if len(m.get("summary", "")) >= 80:
            jobs.append((f"plex:resume:{m.get('ratingKey')}", lambda m=m, c=common: {
                "type": "story", "prompt": "Quel titre de votre Plex raconte cette histoire ?",
                "text": masked(m["summary"], m["title"])[:420], **c, **choices(m["title"], titles)}))
    return jobs
