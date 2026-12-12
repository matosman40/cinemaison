"""Fiche Wikipédia d'un film ou d'une série (trouvée par son identifiant IMDb) et liens vers d'autres sites."""
import re
import time
import urllib.parse

import core
import discover
import ratings

AGENT = {"User-Agent": "PlexNettoyeur (usage personnel)"}
SKIP = re.compile(r"notes|référence|reference|voir aussi|see also|liens? externe|external link|bibliograph|annexe|"
                  r"articles connexes", re.I)
SPOILER = re.compile(r"synopsis|résumé|intrigue|histoire|épisode|personnage|plot|premise|episode|character", re.I)
_cache = {}


def site_links(kind, tmdb_id, imdb_id, title):
    q = urllib.parse.quote(str(title)[:80])
    links = [("IMDb", f"https://www.imdb.com/title/{imdb_id}/" if imdb_id else f"https://www.imdb.com/find/?q={q}"),
             ("TMDB", f"https://www.themoviedb.org/{kind}/{int(tmdb_id)}?language=fr-FR"),
             ("SensCritique", f"https://www.senscritique.com/search?query={q}"),
             ("Rotten Tomatoes", f"https://www.rottentomatoes.com/search?search={q}"),
             ("Fandom (lore)", f"https://community.fandom.com/wiki/Special:Search?query={q}&scope=cross-wiki")]
    return [{"name": name, "url": url} for name, url in links]


def article(imdb_id):
    """(langue, titre de la page) d'après Wikidata : le français d'abord, l'anglais à défaut."""
    query = ('SELECT ?lang ?article WHERE { ?x wdt:P345 "%s" . VALUES (?lang ?site) '
             '{ ("fr" <https://fr.wikipedia.org/>) ("en" <https://en.wikipedia.org/>) } '
             '?article schema:about ?x ; schema:isPartOf ?site }' % imdb_id)
    data = core.request("GET", ratings.WIKIDATA_URL, {**AGENT, "Accept": "application/sparql-results+json"},
                        params={"query": query, "format": "json"})
    found = {r["lang"]["value"]: r["article"]["value"] for r in data["results"]["bindings"]}
    for lang in ("fr", "en"):
        if lang in found:
            return lang, urllib.parse.unquote(found[lang].rsplit("/", 1)[1]).replace("_", " ")
    return None


def split(text):
    """Texte brut de Wikipédia : l'introduction, puis les grandes rubriques qui ont du contenu."""
    parts = re.split(r"^==(?!=)\s*(.+?)\s*==\s*$", text, flags=re.M)
    sections = []
    for name, body in zip(parts[1::2], parts[2::2]):
        body = re.sub(r"^=+\s*(.+?)\s*=+\s*$", r"\1", body, flags=re.M)        # sous-titres
        body = re.sub(r"\n{2,}", "\n\n", body).strip()
        if len(body) < 60 or SKIP.search(name):
            continue
        if len(body) > 4000:
            body = body[:4000].rsplit(" ", 1)[0] + "…"
        sections.append({"title": name, "text": body, "spoiler": bool(SPOILER.search(name))})
    return parts[0].strip()[:2500], sections[:14]


def page(lang, name):
    data = core.request("GET", f"https://{lang}.wikipedia.org/w/api.php", AGENT, params={
        "action": "query", "prop": "extracts", "explaintext": 1, "redirects": 1, "titles": name,
        "format": "json", "formatversion": 2})
    intro, sections = split(data["query"]["pages"][0].get("extract", ""))
    return {"lang": lang, "title": name, "intro": intro, "sections": sections,
            "url": f"https://{lang}.wikipedia.org/wiki/" + urllib.parse.quote(name.replace(" ", "_"))}


def of(kind, tmdb_id, title):
    if kind not in ("movie", "tv"):
        raise RuntimeError("Type inconnu.")
    tmdb_id = int(tmdb_id)
    saved = _cache.get((kind, tmdb_id))
    if saved and time.time() - saved[0] < 86400:
        return saved[1]
    cfg = core.config()
    imdb_id = discover.external_ids(cfg, kind, tmdb_id)[0] if cfg["tmdb_key"] else None
    out = {"page": None, "error": "", "links": site_links(kind, tmdb_id, imdb_id, title),
           "search": "https://fr.wikipedia.org/w/index.php?search=" + urllib.parse.quote(str(title)[:80])}
    if imdb_id and re.fullmatch(r"tt\d+", imdb_id):
        try:
            found = article(imdb_id)
            out["page"] = page(*found) if found else None
        except (RuntimeError, KeyError, TypeError, IndexError) as e:
            out["error"] = "Wikipédia ne répond pas pour le moment."
            print("wikipedia :", e, flush=True)
            return out
    if len(_cache) > 300:
        _cache.clear()
    _cache[(kind, tmdb_id)] = time.time(), out
    return out
