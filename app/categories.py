"""Catégories de découverte, modifiables : chacune est un jeu de critères TMDB."""
import datetime
import secrets

import core

# clé : (nom, identifiant pour les films, identifiant pour les séries)
GENRES = {
    "action": ("Action", 28, 10759), "adventure": ("Aventure", 12, 10759), "animation": ("Animation", 16, 16),
    "comedy": ("Comédie", 35, 35), "crime": ("Policier", 80, 80), "documentary": ("Documentaire", 99, 99),
    "drama": ("Drame", 18, 18), "family": ("Famille et jeunesse", 10751, 10762), "fantasy": ("Fantastique", 14, 10765),
    "history": ("Histoire", 36, None), "horror": ("Horreur", 27, None), "music": ("Musique", 10402, None),
    "mystery": ("Mystère", 9648, 9648), "romance": ("Romance", 10749, None), "scifi": ("Science-fiction", 878, 10765),
    "thriller": ("Thriller", 53, None), "war": ("Guerre", 10752, 10768), "western": ("Western", 37, 37),
    "reality": ("Téléréalité", None, 10764), "soap": ("Feuilleton", None, 10766),
}
LANGUAGES = {"": "Toutes les langues", "fr": "Français", "en": "Anglais", "ko": "Coréen", "ja": "Japonais",
             "id": "Indonésien", "zh": "Chinois", "th": "Thaï", "es": "Espagnol", "it": "Italien",
             "de": "Allemand", "hi": "Hindi", "tr": "Turc"}
AGES = (0, 6, 10, 12, 16)


def make(ident, name, **criteria):
    return {"id": ident, "name": name, "genres": [], "without": [], "language": "", "age": 0, "maxrun": 0, "min": 0,
            "year": 0, "keyword": None, "mine": False, "alert": False, **criteria}


BUILTIN = [
    make("enfants", "Enfants", genres=["family"], without=["horror", "thriller"], age=10),
    make("animes", "Animés", genres=["animation"], language="ja"),
    make("dramas", "K-dramas", genres=["drama"], without=["animation", "soap"], language="ko"),
    make("indonesien", "Indonésien", language="id"),
]


# profils enfants et soirée « avec les enfants » : filtre fixe, que l'on ne peut ni modifier ni supprimer
KIDS = "_jeunesse"


def all_of():
    saved = core._load("categories.json", None)
    return saved if isinstance(saved, list) else [dict(c) for c in BUILTIN]


def get(ident):
    """La catégorie enregistrée, sinon celle d'origine."""
    if ident == KIDS:
        return BUILTIN[0]
    return next((c for c in all_of() + BUILTIN if c["id"] == ident), None)


def params(category, kind):
    """Filtres TMDB ; None si la catégorie n'a aucun sens pour ce type."""
    column = 1 if kind == "movie" else 2
    out = {}
    wanted = [GENRES[g][column] for g in category["genres"] if GENRES[g][column]]
    if category["genres"] and not wanted:
        return None
    if wanted:
        out["with_genres"] = "|".join(map(str, dict.fromkeys(wanted)))
    unwanted = [GENRES[g][column] for g in category["without"] if GENRES[g][column]]
    if unwanted:
        out["without_genres"] = ",".join(map(str, unwanted))
    if category["language"]:
        out["with_original_language"] = category["language"]
    age = category["age"]
    if age and kind == "movie":
        out["certification_country"] = "FR"
        out["certification.lte"] = "U" if age < 10 else "10" if age < 12 else "12" if age < 16 else "16"
    if category["maxrun"] and kind == "movie":
        out["with_runtime.lte"] = category["maxrun"]
        out["with_runtime.gte"] = 40
    if category["year"]:
        date = "primary_release_date.gte" if kind == "movie" else "first_air_date.gte"
        out[date] = f"{category['year']}-01-01"
    if category["keyword"]:
        out["with_keywords"] = category["keyword"]["id"]
    return out


def overview():
    return {"items": all_of(), "genres": [{"key": k, "name": v[0]} for k, v in GENRES.items()],
            "languages": [{"key": k, "name": v} for k, v in LANGUAGES.items()], "ages": list(AGES)}


def keyword(text):
    text = " ".join(str(text).split())[:40]
    if not text:
        return None
    cfg = core.config()
    found = core.tmdb(cfg, "/search/keyword", query=text).get("results", [])
    if not found:
        raise RuntimeError(f"Mot-clé « {text} » inconnu : essaie en anglais (heist, zombie, christmas…).")
    exact = next((k for k in found if k["name"].lower() == text.lower()), found[0])
    return {"id": exact["id"], "name": exact["name"]}


def save(body):
    name = " ".join(str(body.get("name", "")).split())[:24]
    if not name:
        raise RuntimeError("Donne un nom à la catégorie.")

    def number(key, top):
        return max(0, min(top, int(float(body.get(key) or 0))))

    previous = get(str(body.get("id", "")))
    word = " ".join(str(body.get("keyword") or "").split())
    old = previous and previous["keyword"]
    year = number("year", datetime.date.today().year + 2)
    category = make(previous["id"] if previous else secrets.token_hex(4), name,
                    genres=[g for g in body.get("genres", []) if g in GENRES],
                    without=[g for g in body.get("without", []) if g in GENRES],
                    language=body.get("language") if body.get("language") in LANGUAGES else "",
                    age=number("age", 16), maxrun=number("maxrun", 400), min=number("min", 9),
                    year=year if year >= 1900 else 0,
                    keyword=old if old and word == old["name"] else keyword(word),
                    mine=bool(body.get("mine")), alert=bool(body.get("alert")))
    with core.file_lock:
        items = all_of()
        at = next((i for i, c in enumerate(items) if c["id"] == category["id"]), None)
        if at is None:
            if len(items) >= 16:
                raise RuntimeError("Seize catégories au maximum.")
            items.append(category)
        else:
            items[at] = category
        core._save("categories.json", items)
    return overview()


def remove(ident):
    with core.file_lock:
        core._save("categories.json", [c for c in all_of() if c["id"] != ident])
    return overview()


def reset():
    with core.file_lock:
        core._save("categories.json", [dict(c) for c in BUILTIN])
    return overview()
