"""Réponses écrites à la main : on reconnaît le titre malgré les accents, les fautes et les mots oubliés."""
import re

import tv

SMALL = set("le la les l un une des de du d au aux a et en the an of and".split())
NUMBERS = {"ii": "2", "iii": "3", "iv": "4", "vi": "6", "vii": "7", "viii": "8",
           "deux": "2", "trois": "3", "quatre": "4", "cinq": "5", "six": "6", "sept": "7", "huit": "8", "neuf": "9"}
ALIASES = {
    "Le Trône de fer": ["Game of Thrones"], "Game of Thrones": ["Le Trône de fer"], "La Casa de Papel": ["Money Heist"],
    "La Guerre des étoiles": ["Star Wars"], "Les Dents de la mer": ["Jaws"], "La Reine des neiges": ["Frozen"],
    "E.T., l'extra-terrestre": ["E.T.", "ET"],
    "Retour vers le futur": ["Back to the Future"], "Le Roi lion": ["The Lion King"], "Zootopie": ["Zootopia"],
    "Mon voisin Totoro": ["Totoro"], "Le Voyage de Chihiro": ["Chihiro", "Spirited Away"], "Ponyo sur la falaise": ["Ponyo"],
    "Kiki la petite sorcière": ["Kiki"], "Princesse Mononoké": ["Mononoké"], "Détective Conan": ["Conan"],
    "Olive et Tom": ["Captain Tsubasa"], "L'Attaque des Titans": ["Attack on Titan", "Shingeki no Kyojin"],
    "Dragon Ball": ["Dragon Ball Z", "DBZ"], "My Hero Academia": ["MHA"], "Demon Slayer": ["Kimetsu no Yaiba"],
}


def words(text):
    return [NUMBERS.get(w, w) for w in re.findall(r"[a-z0-9]+", tv.plain(str(text).replace("&", " et ").replace("œ", "oe")))]


def distance(a, b):
    """Nombre de fautes (lettre fausse, oubliée, en trop ou deux lettres inversées)."""
    before, row = [], list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        new = [i]
        for j, y in enumerate(b, 1):
            cost = min(row[j] + 1, new[j - 1] + 1, row[j - 1] + (x != y))
            if i > 1 and j > 1 and x == b[j - 2] and a[i - 2] == y:
                cost = min(cost, before[j - 2] + 1)
            new.append(cost)
        before, row = row, new
    return row[-1]


def close(a, b):
    size = max(len(a), len(b))
    allowed = 0 if size <= 3 else 1 if size <= 6 else 2 if size <= 11 else size // 5
    return abs(len(a) - len(b)) <= allowed and distance(a, b) <= allowed


def variants(title):
    """Les façons d'écrire un titre : complet, sans sous-titre, sans parenthèse, ou sous un autre nom."""
    out = []
    for name in [title] + ALIASES.get(title, []):
        bare = re.sub(r"\s*\([^)]*\)", "", name)
        out += [name, bare]
        main = re.split(r"\s*:\s*|\s+[-–]\s+", bare)[0]
        if len(main) >= 4:
            out.append(main)
    return list(dict.fromkeys(out))


def _same(given, wanted):
    extra = {w for w in given if w.isdigit()} - {w for w in wanted if w.isdigit()} - {"1"}
    if extra:                                                   # « Taxi 3 » n'est pas « Taxi 2 »
        return False
    if not any(w.isdigit() for w in given):                     # le numéro peut être oublié
        wanted = [w for w in wanted if not w.isdigit()] or wanted
    given = [w for w in given if w != "1" or w in wanted]
    g = [w for w in given if w not in SMALL] or given
    t = [w for w in wanted if w not in SMALL] or wanted
    if not g or not t:
        return False
    if close("".join(g), "".join(t)) or close("".join(given), "".join(wanted)):
        return True
    if all(any(close(w, other) for other in g) for w in t) and len(g) <= len(t) + 2:
        return True                                             # tous les mots importants, dans n'importe quel ordre
    # une bonne moitié d'un long titre suffit : « Harry Potter », « Amélie Poulain »
    return (len(g) >= 2 and len("".join(g)) >= 9 and 2 * len(g) >= len(t)
            and all(any(close(w, other) for other in t) for w in g))


def matches(answer, accepted):
    given = words(str(answer)[:120])
    return bool(given) and any(_same(given, words(v)) for title in accepted for v in variants(title))


def shape(title):
    """L'indice : la première lettre et le nombre de lettres de chaque mot."""
    bare = re.sub(r"\s*\([^)]*\)", "", title)
    out = []
    for i, word in enumerate(bare.split()):
        seen = 0
        letters = []
        for c in word:
            if c.isalnum():
                letters.append(c.upper() if i == 0 and not seen else "_")
                seen += 1
            else:
                letters.append(c)
        out.append(" ".join(letters))
    return "   ".join(out)
