"""Quiz en famille sur les films, séries et émissions les plus connus."""
import contextvars
import random
import re
import time
from concurrent.futures import ThreadPoolExecutor

import core
import music
import quiz_custom
import quiz_extra
import quiz_kids
import quiz_match
import quiz_more
import quiz_years
import tv

MODES = ("mix", "video", "image", "poster", "cast", "intrus", "story", "year", "order", "music", "songs",
         "games", "rebus", "brain", "tv", "plex", "kids", "custom")
# nom de chaque manche, par identifiant de question
ROUNDS = {"video": "🎬 Extraits", "image": "🖼️ Images", "poster": "🧩 Affiches", "cast": "🎭 Acteurs",
          "intrus": "🕵️ L'intrus", "story": "📖 Résumés", "year": "📅 Années", "order": "⏳ Chronologie",
          "music": "🎵 Musiques de films", "song": "🎤 Chansons", "game": "🕹️ Jeux vidéo", "rebus": "🔤 Rébus",
          "brain": "🧠 Casse-tête", "tv": "📺 Émissions TV", "plex": "🏠 Notre Plex", "kids": "🧸 Les petits",
          "custom": "📸 Chez nous"}
NEEDS_TMDB = ("video", "image", "poster", "cast", "intrus", "story", "year", "order")

# rébus : (emojis, titre, pour toute la famille)
FILMS = [("🦁👑", "Le Roi lion", 1), ("❄️👸⛄", "La Reine des neiges", 1), ("🚢🧊💔", "Titanic", 1),
         ("🦖🏝️🔬", "Jurassic Park", 1), ("👽🚲🌕", "E.T. l'extra-terrestre", 1), ("🐠🔍🌊", "Le Monde de Nemo", 1),
         ("🐀👨‍🍳🗼", "Ratatouille", 1), ("🎈🏠👴", "Là-haut", 1), ("🤠🚀🧸", "Toy Story", 1),
         ("👻🚫🔫", "SOS Fantômes", 1), ("⚡👓🧙", "Harry Potter à l'école des sorciers", 1),
         ("💍🌋🧝", "Le Seigneur des anneaux", 1), ("🦈🏖️🚤", "Les Dents de la mer", 0), ("🕷️🧑🏙️", "Spider-Man", 1),
         ("🦇🃏🌃", "The Dark Knight", 0), ("🏃🍫🪶", "Forrest Gump", 1), ("💊🕶️💻", "Matrix", 0),
         ("🚗⚡⏰", "Retour vers le futur", 1), ("🌌🌽⏳", "Interstellar", 1), ("💤🌀🧠", "Inception", 0),
         ("👹🫏🏰", "Shrek", 1), ("👹👁️🚪", "Monstres et Cie", 1), ("🤖🌱🚀", "WALL·E", 1),
         ("🐼🥋🍜", "Kung Fu Panda", 1), ("🧞🪔🐒", "Aladdin", 1), ("🧜‍♀️🦀🔱", "La Petite Sirène", 1),
         ("🌹🥀🐻", "La Belle et la Bête", 1), ("🐘👂🎪", "Dumbo", 1), ("🥊🔔🏆", "Rocky", 1),
         ("🏠🎄🪤", "Maman, j'ai raté l'avion", 1), ("🏴‍☠️💀⚓", "Pirates des Caraïbes", 1),
         ("🦸👨‍👩‍👧‍👦🔴", "Les Indestructibles", 1), ("😀😢😡", "Vice-versa", 1), ("💀🎸🌼", "Coco", 1),
         ("🌊⛵🐔", "Vaiana", 1), ("🚕💨🇫🇷", "Taxi", 1), ("♿😄🤝", "Intouchables", 1),
         ("🧀🌧️🏤", "Bienvenue chez les Ch'tis", 1), ("⚔️🕰️🤢", "Les Visiteurs", 1),
         ("🧚🥄🍮", "Le Fabuleux Destin d'Amélie Poulain", 1), ("🏛️🐫👑", "Astérix et Obélix : Mission Cléopâtre", 1),
         ("👨‍🚀🥔🔴", "Seul sur Mars", 1), ("🗡️🏟️🐅", "Gladiator", 0), ("🦍🏙️✈️", "King Kong", 0),
         ("🎤🐨🎭", "Tous en scène", 1), ("🐶⚫⚪", "Les 101 Dalmatiens", 1), ("👱‍♀️💗🚗", "Barbie", 1),
         ("🐝🎬🍯", "Bee Movie", 1), ("🐧💃❄️", "Happy Feet", 1), ("🦕🥚🐿️", "L'Âge de glace", 1),
         ("🧊🗿🦌", "La Reine des neiges 2", 1),
         ("🌳🐱🚌", "Mon voisin Totoro", 1), ("👧🐉♨️", "Le Voyage de Chihiro", 1), ("👸🐺🌲", "Princesse Mononoké", 1),
         ("🏰🚶🔥", "Le Château ambulant", 1), ("🧹🐈‍⬛🥖", "Kiki la petite sorcière", 1), ("🐟👧🌊", "Ponyo sur la falaise", 1),
         ("🐷✈️🕶️", "Porco Rosso", 1), ("🕸️👦🌌", "Spider-Man : New Generation", 1),
         ("🐒👑🌴", "La Planète des singes", 1), ("🎩🍫🏭", "Charlie et la Chocolaterie", 1),
         ("🧙‍♀️👠🌪️", "Le Magicien d'Oz", 1), ("🚂❄️🎅", "Le Pôle express", 1), ("🐜🏗️🍃", "1001 pattes", 1),
         ("🦊🐰🚓", "Zootopie", 1), ("🔨⚡🛡️", "Thor", 1), ("🤵🍸🔫", "Skyfall", 0),
         ("🧔🏝️🏐", "Seul au monde", 1), ("🎹🚢🌊", "La Légende du pianiste sur l'océan", 1),
         ("🧤🏁🏎️", "Le Mans 66", 1), ("🐎🌾💂", "Cheval de guerre", 1), ("🪐🏜️🐛", "Dune", 0),
         ("💣☢️🎩", "Oppenheimer", 0), ("👨‍👦🐟🔫", "Le Parrain", 0), ("🛸🌎💥", "Independence Day", 1),
         ("👩‍🚀🛰️🌍", "Gravity", 1), ("🐕🚉⏳", "Hatchi", 1)]
SERIES = [("🧪👨‍🏫💰", "Breaking Bad", 0), ("🐉❄️👑", "Game of Thrones", 0), ("🙃🚲🔦", "Stranger Things", 0),
          ("🟢🔺🦑", "Squid Game", 0), ("🎭💰🏦", "La Casa de Papel", 0), ("☕🛋️👫", "Friends", 1),
          ("🟡👨‍👩‍👧‍👦🍩", "Les Simpson", 1), ("🧟🤠🚶", "The Walking Dead", 0), ("✈️🏝️❓", "Lost", 0),
          ("👨‍⚕️💊🦯", "Dr House", 0), ("🖤🖐️🏫", "Mercredi", 1), ("🧙🪙🐺", "The Witcher", 0),
          ("🕵️🎩💎", "Lupin", 1), ("👑🇬🇧📜", "The Crown", 1), ("🏴‍☠️👒🍖", "One Piece", 1),
          ("🍥🦊🥷", "Naruto", 1),
          ("🐲🟠💥", "Dragon Ball", 1), ("⚽👦🥅", "Olive et Tom", 1), ("🔍👦👓", "Détective Conan", 1),
          ("🧱👹🪽", "L'Attaque des Titans", 0), ("📓✍️💀", "Death Note", 0), ("🦸🏫💥", "My Hero Academia", 1),
          ("👹🗡️🌸", "Demon Slayer", 0), ("⚡🐭🔴", "Pokémon", 1)]
SHOWS = [("🏝️🔥🗿", "Koh-Lanta", 1), ("🎒🌏👍", "Pékin Express", 1), ("👨‍🍳🔪🏆", "Top Chef", 1),
         ("😱🍳🧯", "Cauchemar en cuisine", 1), ("🚜❤️🌾", "L'amour est dans le pré", 1),
         ("🎤🔴💺", "The Voice", 1), ("🏰🗝️🌊", "Fort Boyard", 1), ("🍰🧁🥇", "Le meilleur pâtissier", 1),
         ("🎶📝🤐", "N'oubliez pas les paroles", 1), ("🕛🌟💰", "Les 12 coups de midi", 1),
         ("💰❓📞", "Qui veut gagner des millions ?", 1), ("💃🕺⭐", "Danse avec les stars", 1),
         ("❓🏆🧠", "Questions pour un champion", 1), ("🎭🦄🎤", "Mask Singer", 1), ("💍👰🧪", "Mariés au premier regard", 0)]

# blind test : (titre, série ?, compositeur ou interprète attendu, recherche Apple, famille)
TUNES = [("Star Wars", 0, "williams", "star wars main title john williams", 1),
         ("Harry Potter", 0, "williams", "harry potter hedwig's theme john williams", 1),
         ("Jurassic Park", 0, "williams", "jurassic park theme john williams", 1),
         ("Indiana Jones", 0, "williams", "indiana jones raiders march john williams", 1),
         ("E.T. l'extra-terrestre", 0, "williams", "e.t. flying theme john williams", 1),
         ("Superman", 0, "williams", "superman main theme john williams", 1),
         ("Les Dents de la mer", 0, "williams", "jaws main title john williams", 0),
         ("Pirates des Caraïbes", 0, "badelt", "he's a pirate klaus badelt", 1),
         ("Titanic", 0, "horner", "titanic james horner", 1),
         ("Gladiator", 0, "zimmer", "gladiator now we are free hans zimmer", 0),
         ("Interstellar", 0, "zimmer", "interstellar cornfield chase hans zimmer", 1),
         ("Inception", 0, "zimmer", "inception time hans zimmer", 0),
         ("Retour vers le futur", 0, "silvestri", "back to the future alan silvestri", 1),
         ("Avengers", 0, "silvestri", "the avengers alan silvestri", 1),
         ("Rocky", 0, "conti", "gonna fly now bill conti", 1),
         ("Mission : Impossible", 0, "schifrin", "mission impossible theme lalo schifrin", 1),
         ("Le Seigneur des anneaux", 0, "shore", "lord of the rings concerning hobbits howard shore", 1),
         ("SOS Fantômes", 0, "parker", "ghostbusters ray parker", 1),
         ("Le Fabuleux Destin d'Amélie Poulain", 0, "tiersen", "amelie comptine d'un autre ete yann tiersen", 1),
         ("Le Bon, la Brute et le Truand", 0, "morricone", "the good the bad and the ugly morricone", 0),
         ("La Panthère rose", 0, "mancini", "pink panther theme henry mancini", 1),
         ("Top Gun", 0, "faltermeyer", "top gun anthem faltermeyer", 1),
         ("Game of Thrones", 1, "djawadi", "game of thrones main title ramin djawadi", 0),
         ("Stranger Things", 1, "dixon", "stranger things kyle dixon michael stein", 0),
         ("Friends", 1, "rembrandts", "i'll be there for you rembrandts", 1),
         ("La Casa de Papel", 1, "krull", "my life is going on cecilia krull", 0),
         ("Les Simpson", 1, "elfman", "the simpsons main title danny elfman", 1)]

# niveau : nombre de propositions, pages TMDB (films, séries) classées par nombre de votes
LEVELS = {"easy": (3, (1, 2), (1, 2)), "normal": (4, (1, 6), (1, 3)), "hard": (6, (4, 15), (3, 8))}
_level = contextvars.ContextVar("level", default="normal")
_filters = contextvars.ContextVar("filters", default=((), (), ()))       # époques, pays, univers
_posters = {}


def poster(kind, title):
    """Affiche pour la réponse ; rien si TMDB n'est pas réglé."""
    cfg = core.config()
    if not cfg["tmdb_key"]:
        return {}
    if (kind, title) not in _posters:
        try:
            found = core.tmdb(cfg, f"/search/{kind}", query=title, language="fr-FR").get("results", [])
        except RuntimeError:
            return {}
        x = next((x for x in found if x.get("poster_path")), None)
        _posters[(kind, title)] = {"id": x["id"],
                                   "poster": "https://image.tmdb.org/t/p/w342" + x["poster_path"]} if x else {}
    return _posters[(kind, title)]


def choices(answer, others):
    """Les propositions mélangées (3, 4 ou 6 selon le niveau), et la place de la bonne."""
    pool = [o for o in dict.fromkeys(others) if o != answer]
    if any(_filters.get()):          # des leurres du même genre, sinon le filtre trahit la réponse
        same = [o for o in pool if quiz_years.year_of(o) is None or quiz_years.matches(o, *_filters.get())]
        if len(same) >= LEVELS[_level.get()][0] - 1:
            pool = same
    wrong = random.sample(pool, min(LEVELS[_level.get()][0] - 1, len(pool)))
    out = wrong + [answer]
    random.shuffle(out)
    return {"choices": out, "answer": out.index(answer)}


def rebus(entry, pool, kind, what):
    emojis, title, _ = entry
    return {"type": "rebus", "prompt": f"Quel{'le' if what == 'émission' else ''} {what} se cache derrière ce rébus ?",
            "emoji": emojis, "title": title, "kind": kind,
            **choices(title, [e[1] for e in pool])}


def music_question(entry):
    title, series, who, term, _ = entry
    found = music.apple("search", term=term, media="music", entity="song", limit=15).get("results", [])
    for t in found:
        label = tv.plain(f"{t.get('collectionName', '')} {t.get('trackName', '')}")
        if t.get("previewUrl") and who in tv.plain(t.get("artistName", "")) and "karaoke" not in label:
            return {"type": "music", "prompt": "De quelle série vient cette musique ?" if series
                    else "De quel film vient cette musique ?", "audio": t["previewUrl"],
                    "detail": f"{t.get('trackName', '')}, {t.get('artistName', '')}",
                    "title": title, "kind": "tv" if series else "movie",
                    **choices(title, [x[0] for x in TUNES if x[1] == series] + ([x[1] for x in SERIES] if series else []))}
    return None


# univers chez TMDB : critères des films, puis des séries (None : sans objet)
UNIVERSES = {
    "cartoon": ({"with_genres": "16"}, {"with_genres": "16"}),
    "manga": ({"with_genres": "16", "with_origin_country": "JP"}, {"with_genres": "16", "with_origin_country": "JP"}),
    "disney": ({"with_companies": "2|6125"}, None),          # Walt Disney Pictures et ses studios d'animation
    "pixar": ({"with_companies": "3"}, None),
    "ghibli": ({"with_companies": "10342"}, None),
    "cult": ({"vote_average.gte": 7.4, "vote_count.gte": 3000, "primary_release_date.lte": "2012-12-31"}, None),
}


def _criteria(kind, family, era, countries, world):
    """Les critères d'une recherche ; None si les filtres se contredisent."""
    extra = {"with_genres": "16|10751"} if family else {}
    if countries:
        extra["with_origin_country"] = "|".join(countries)
    date = "primary_release_date" if kind == "movie" else "first_air_date"
    if era:
        low, high = quiz_years.ERAS[era]
        extra.update({date + ".gte": f"{low}-01-01", date + ".lte": f"{high}-12-31"})
    if not world:
        return extra
    wanted = UNIVERSES[world][0 if kind == "movie" else 1]
    if wanted is None:
        return None
    if countries and wanted.get("with_origin_country", countries[0]) not in countries:
        return None
    last = wanted.get(date + ".lte")
    if last and extra.get(date + ".gte", "") > last:         # aucun film culte si récent
        return None
    if last:
        last = min(last, extra.get(date + ".lte", last))
    return {**extra, **wanted, **({date + ".lte": last} if last else {})}


def famous(family, level="normal", eras=(), countries=(), worlds=()):
    """Les films et séries les plus notés sur TMDB, donc les plus connus, selon les filtres."""
    cfg = core.config()
    searches = []
    for kind, (first, last) in zip(("movie", "tv"), LEVELS[level][1:]):
        for era in eras or [None]:
            for world in worlds or [None]:
                extra = _criteria(kind, family, era, countries, world)
                if extra is None:
                    continue
                if world:                                     # petit catalogue : les premières pages
                    pages = [random.randint(1, {"easy": 1, "normal": 2, "hard": 3}[level])]
                else:
                    pages = random.sample(range(first, last + 1), 2 if len(eras) < 2 else 1)
                searches += [(kind, extra, page) for page in pages]

    def ask(search):
        kind, extra, page = search
        def get(number):
            return core.tmdb(cfg, f"/discover/{kind}", language="fr-FR", sort_by="vote_count.desc",
                             include_adult="false", page=number, **extra).get("results", [])
        found = get(page)
        return kind, found or (get(1) if page > 1 else [])          # peu de titres : retour aux premiers

    out = {"movie": {}, "tv": {}}
    with ThreadPoolExecutor(6) as pool:
        for kind, found in pool.map(ask, searches):
            for x in found:
                out[kind][x["id"]] = {
                    "id": x["id"], "kind": kind, "title": x.get("title") or x.get("name", ""),
                    "summary": x.get("overview", ""), "backdrop": x.get("backdrop_path"),
                    "original": x.get("original_title") or x.get("original_name") or "",
                    "date": x.get("release_date") or x.get("first_air_date") or "", "poster": x.get("poster_path")}
    return {kind: list(found.values()) for kind, found in out.items()}


def reveal(x):
    return {"title": x["title"], "kind": x["kind"], "id": x["id"],
            "poster": "https://image.tmdb.org/t/p/w342" + x["poster"] if x["poster"] else ""}


def word(kind):
    return "série" if kind == "tv" else "film"


def image_question(x, pool):
    found = core.tmdb(core.config(), f"/{x['kind']}/{x['id']}/images", include_image_language="null").get("backdrops", [])
    paths = [b["file_path"] for b in found[:8]] or [x["backdrop"]]          # sans texte, pour ne pas donner le titre
    path = random.choice(paths)
    if not path:
        return None
    return {"type": "image", "prompt": f"De quel{'le' if x['kind'] == 'tv' else ''} {word(x['kind'])} vient cette image ?",
            "image": "https://image.tmdb.org/t/p/w780" + path, **reveal(x), **choices(x["title"], [p["title"] for p in pool])}


def video_question(x, pool):
    """Un extrait YouTube référencé par TMDB : une scène de préférence, sinon la bande-annonce."""
    found = core.tmdb(core.config(), f"/{x['kind']}/{x['id']}/videos", language="fr-FR",
                      include_video_language="fr,en").get("results", [])
    starts = {"Clip": 3, "Teaser": 3, "Trailer": 20}        # une bande-annonce commence souvent par le studio
    good = [v for v in found if v.get("site") == "YouTube" and v.get("type") in starts and v.get("key")]
    if not good:
        return None
    random.shuffle(good)
    good.sort(key=lambda v: (v["type"] != "Clip", v.get("iso_639_1") != "fr"))
    return {"type": "video", "prompt": f"De quel{'le' if x['kind'] == 'tv' else ''} {word(x['kind'])} vient cet extrait ?",
            "videos": [{"key": v["key"], "start": starts[v["type"]]} for v in good[:3]],
            **reveal(x), **choices(x["title"], [p["title"] for p in pool])}


def cast_question(x, pool):
    cast = core.tmdb(core.config(), f"/{x['kind']}/{x['id']}/credits", language="fr-FR").get("cast", [])[:3]
    if len(cast) < 3:
        return None
    return {"type": "cast", "prompt": f"Dans quel{'le' if x['kind'] == 'tv' else ''} {word(x['kind'])} jouent-ils ensemble ?",
            "people": [{"name": p["name"], "photo": "https://image.tmdb.org/t/p/w342" + p["profile_path"]
                        if p.get("profile_path") else ""} for p in cast],
            **reveal(x), **choices(x["title"], [p["title"] for p in pool])}


def masked(summary, title):
    """Le résumé sans les mots du titre."""
    for part in re.findall(r"\w{3,}", title):
        if tv.plain(part) not in ("les", "the", "des", "une"):
            summary = re.sub(rf"\b{re.escape(part)}\b", "…", summary, flags=re.IGNORECASE)
    return summary


def story_question(x, pool):
    if len(x["summary"]) < 80:
        return None
    return {"type": "story", "prompt": f"Quel{'le' if x['kind'] == 'tv' else ''} {word(x['kind'])} raconte cette histoire ?",
            "text": masked(x["summary"], x["title"])[:420], **reveal(x), **choices(x["title"], [p["title"] for p in pool])}


def safely(job):
    try:
        return job()
    except (RuntimeError, KeyError, ValueError, TypeError, AttributeError, IndexError):
        return None


def right(q, value):
    """La réponse est-elle bonne ? L'année tolère un petit écart selon le niveau."""
    if q.get("ask") == "year":
        return isinstance(value, int) and abs(value - q["answer"]) <= q["tolerance"]
    return value == q["answer"]


def report(key):
    """Une question signalée comme ratée ne revient plus."""
    key = str(key)[:200]
    with core.file_lock:
        hidden = core._load("quiz_hidden.json", [])
        if key and key not in hidden:
            core._save("quiz_hidden.json", (hidden + [key])[-2000:])
    return {"ok": True}


def remember(questions):
    with core.file_lock:
        seen = core._load("quiz_seen.json", {})
        now = time.time()
        seen.update({q["key"]: now for q in questions})
        core._save("quiz_seen.json", dict(sorted(seen.items(), key=lambda kv: kv[1])[-6000:]))


def finale(questions, players):
    """La dernière manche compte double : un, deux ou trois tours selon la longueur."""
    rounds = len(questions) // players
    for q in questions[len(questions) - players * (1 if rounds <= 5 else 2 if rounds <= 10 else 3):]:
        q["double"] = True


def write_in(questions):
    """Sans propositions : les questions dont la réponse est un titre s'écrivent à la main."""
    for q in questions:
        if q.get("ask") or q.get("nowrite") or q["type"] == "intrus":
            continue
        title = q["choices"][q["answer"]]
        artist = re.search(r"\(([^)]*)\)$", title)
        accept = [title, q["title"], q.get("original", "")]
        if artist and q["kind"] == "song":
            accept.append(f"{title[:artist.start()]} {artist.group(1)}")
        q.update(free=True, accept=list(dict.fromkeys(a for a in accept if a)), hint=quiz_match.shape(title))


def in_rounds(questions):
    """Regroupe les questions par thème, du plus facile au plus dur ; la finale reste à la fin."""
    last = [q for q in questions if q.get("double")]
    groups = {}
    for q in questions:
        if not q.get("double"):
            groups.setdefault(q["key"].split(":")[0], []).append(q)
    if len(groups) < 2:
        return questions
    levels = list(LEVELS)
    out = []
    for n, (name, group) in enumerate(groups.items(), 1):
        group.sort(key=lambda q: levels.index(q["level"]))
        group[0]["round"] = {"n": n, "of": len(groups) + bool(last), "title": ROUNDS.get(name, "Manche")}
        out += group
    if last:
        last[0]["round"] = {"n": len(groups) + 1, "of": len(groups) + 1, "title": "🏁 Finale, points doublés"}
    return out + last


def _few(mode, count):
    """En manches, « tout mélangé » se limite à quelques thèmes pour que chaque manche compte."""
    modes = [m for m in (mode.split(",") if isinstance(mode, str) else mode) if m]
    if "mix" not in modes:
        return modes
    kinds = ["rebus", "brain", "music", "songs", "games", "tv"] + (["image", "poster", "cast", "story", "year", "video"]
                                                                  if core.config()["tmdb_key"] else [])
    return random.sample(kinds, max(2, min(4, count // 3)))


def build(mode="mix", count=10, family=False, level="normal", players=1, final=False, free=False, decades=(), countries=(), worlds=(),
          rounds=False):
    """La partie : un niveau fixe, ou « progressive » (de facile à difficile, tour après tour)."""
    count = max(3, min(int(count), 60))
    players = max(1, min(int(players), 6))
    filters = (quiz_years.parse(decades), quiz_years.parse_countries(countries), quiz_years.parse_worlds(worlds))
    if rounds:
        mode = _few(mode, count)
    if level != "progressive":
        out = draw(mode, count, family, level, set(), filters)
        remember(out)
        if free:
            write_in(out)
        if final:
            finale(out, players)
        return {"questions": in_rounds(out) if rounds else out}
    turns = max(1, count // players)
    steps = [r * 3 // turns for r in range(turns)]            # le même niveau pour tous les joueurs d'un tour
    out, seen = [], set()
    for step, name in enumerate(LEVELS):
        if step in steps:
            try:
                out += draw(mode, steps.count(step) * players, family, name, seen, filters)
            except RuntimeError:
                if not out and step == steps[-1]:
                    raise
    for name in ("normal", "easy", "hard"):          # filtres serrés : un autre niveau complète la partie
        missing = turns * players - len(out)
        if missing <= 0:
            break
        try:
            out += draw(mode, missing, family, name, seen, filters)
        except RuntimeError:
            if not out:
                raise
    remember(out)
    if free:
        write_in(out)
    if final:
        finale(out, players)
    return {"questions": in_rounds(out) if rounds else out}


def draw(mode, count, family, level, seen, filters=((), (), ())):
    """Des questions prêtes à jouer, les jamais vues d'abord ; celles qui échouent sont remplacées."""
    modes = [m for m in (mode.split(",") if isinstance(mode, str) else mode) if m]     # un jeu, ou plusieurs mélangés
    if not modes or any(m not in MODES for m in modes):
        raise RuntimeError("Jeu inconnu.")
    level = level if level in LEVELS else "normal"
    _level.set(level)
    _filters.set(filters)
    eras, countries, worlds = filters
    cfg = core.config()
    keep = lambda rows: [r for r in rows if r[-1] or not family]
    if "mix" in modes:
        kinds = ["rebus", "brain", "music", "songs", "games", "tv"] + (list(NEEDS_TMDB) if cfg["tmdb_key"] else [])
        kinds += ["custom"] if not any(filters) and quiz_custom.jobs() else []
        random.shuffle(kinds)
    else:
        kinds = list(dict.fromkeys(modes))
        random.shuffle(kinds)
        if not cfg["tmdb_key"]:
            kinds = [k for k in kinds if k not in NEEDS_TMDB]
    if not kinds:
        raise RuntimeError("Ce jeu a besoin de la clé TMDB (Réglages > Connexions et clés).")
    pools = famous(family, level, *filters) if set(NEEDS_TMDB) & set(kinds) else {"movie": [], "tv": []}
    every = pools["movie"] + pools["tv"]
    dated = [x for x in every if x["date"][:4].isdigit()]
    stock = {}                  # par jeu : des (identifiant, préparation de la question)
    stock["rebus"] = ([(f"rebus:{e[1]}", lambda e=e: rebus(e, FILMS, "movie", "film")) for e in keep(FILMS)]
                      + [(f"rebus:{e[1]}", lambda e=e: rebus(e, SERIES, "tv", "série")) for e in keep(SERIES)])
    stock["tv"] = [(f"tv:{e[1]}", lambda e=e: rebus(e, SHOWS, "show", "émission")) for e in keep(SHOWS)]
    stock["music"] = [(f"music:{e[0]}", lambda e=e: music_question(e)) for e in keep(TUNES)]
    stock["brain"] = quiz_more.brain_jobs(family, choices, FILMS)
    stock["kids"], stock["custom"] = quiz_kids.jobs(), quiz_custom.jobs()
    stock.update(quiz_extra.jobs(family, choices))
    for name, make in (("video", video_question), ("image", image_question), ("cast", cast_question), ("story", story_question)):
        stock[name] = [(f"{name}:{x['kind']}:{x['id']}", lambda x=x, make=make: make(x, pools[x["kind"]])) for x in every]
    stock["poster"] = [(f"poster:{x['kind']}:{x['id']}", lambda x=x: quiz_more.poster_question(x, pools[x["kind"]], choices, reveal))
                       for x in every]
    stock["intrus"] = [(f"intrus:{x['kind']}:{x['id']}", lambda x=x, o=o: quiz_more.intruder_question(x, o, reveal))
                       for kind in pools for x, o in zip(pools[kind], pools[kind][1:] + pools[kind][:1])]
    stock["year"] = [(f"year:{x['kind']}:{x['id']}", lambda x=x: quiz_more.year_question(x, level, reveal)) for x in dated]
    films = [x for x in pools["movie"] if x["date"][:4].isdigit()]
    stock["order"] = [("order:" + str(x["id"]), lambda: quiz_more.order_question(films)) for x in films]
    stock["plex"] = quiz_more.plex_jobs(family, choices, masked, filters) if "plex" in kinds else []
    if any(filters):            # les listes écrites à la main ; TMDB et Plex sont déjà filtrés
        for name in ("rebus", "tv", "music", "brain", "songs", "games"):
            stock[name] = [] if worlds and name in ("songs", "games") else [j for j in stock[name] if quiz_years.matches(
                j[0].split(":", 2 if name == "games" else 1)[-1], *filters)]
    history, hidden = core._load("quiz_seen.json", {}), set(core._load("quiz_hidden.json", []))
    for name, jobs in stock.items():
        random.shuffle(jobs)
        # la fin de la liste est servie en premier : les jamais vues, puis les plus anciennes
        stock[name] = sorted((j for j in jobs if j[0] not in hidden), key=lambda j: -history.get(j[0], 0))
    out = []
    with ThreadPoolExecutor(6) as pool:
        while len(out) < count and any(stock[k] for k in kinds):
            batch = []
            while len(batch) < count - len(out) and any(stock[k] for k in kinds):
                kind = kinds[(len(out) + len(batch)) % len(kinds)]
                if not stock[kind]:
                    kind = next(k for k in kinds if stock[k])
                batch.append(stock[kind].pop())
            contexts = [contextvars.copy_context() for _ in batch]
            for (key, _), q in zip(batch, pool.map(lambda c, job: c.run(safely, job[1]), contexts, batch)):
                if q and q.get("unique", q["title"]) not in seen:
                    seen.add(q.get("unique", q["title"]))
                    out.append({**q, "key": key, "level": level})
        for q in out:
            if q["type"] in ("rebus", "music") and q["kind"] in ("movie", "tv"):
                q.update(safely(lambda q=q: poster(q["kind"], q["title"])) or {})
    if not out and any(filters):
        raise RuntimeError("Rien avec ces filtres : élargissez les époques, les pays, l'univers ou les thèmes.")
    if not out and modes == ["custom"]:
        raise RuntimeError("Ajoutez d'abord des questions : Studio Quiz > Nos questions.")
    if not out:
        raise RuntimeError("Il faut au moins six titres dans Plex, et Plex réglé dans les connexions." if modes == ["plex"]
                           else "Aucune question disponible pour le moment (Apple ou TMDB ne répond pas).")
    random.shuffle(out)
    return out
