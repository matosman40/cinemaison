"""Achats faits ailleurs (Apple TV…) : importés depuis une liste, faute d'accès automatique."""
import csv
import io
import re
from concurrent.futures import ThreadPoolExecutor

import core
import discover

MAX_LINES = 150
TITLE_COLUMNS = ("item description", "item reference", "title", "titre", "item name", "content name", "nom")


def store():
    return core._load("purchases.json", {"items": []})


def ids(kind="movie"):
    return {i["id"] for i in store()["items"] if i["type"] == kind}


def titles(text):
    """Une ligne par titre, ou un export CSV dont une colonne porte les titres."""
    lines = [x for x in text.lstrip("﻿").splitlines() if x.strip()]
    if not lines:
        return []
    delimiter = max(",;\t", key=lines[0].count)
    header = [h.strip().strip('"').lower() for h in next(csv.reader([lines[0]], delimiter=delimiter))]
    column = next((header.index(c) for c in TITLE_COLUMNS if c in header), None)
    if column is not None:
        rows = csv.reader(io.StringIO("\n".join(lines[1:])), delimiter=delimiter)
        lines = [row[column] for row in rows if len(row) > column]
    return list(dict.fromkeys(x.strip() for x in lines if x.strip()))


def parse(line):
    """« Dune (2021) », « Dune 2021 » ou « Dune » : titre et année."""
    found = re.match(r"^(.*?)[\s,;(\[-]+((?:19|20)\d\d)[)\]]?$", line)
    name, year = (found.group(1), found.group(2)) if found else (line, "")
    return re.sub(r"\s+(?:- )?(?:\(?VF\)?|\(?VOSTFR\)?|4K|HDR)$", "", name, flags=re.I).strip(), year


def match(cfg, line):
    name, year = parse(line)
    season = re.search(r"[,:-]?\s*(?:saison|season)\s*\d+.*$", name, re.I)
    kind = "tv" if season else "movie"
    name = name[:season.start()] if season else name
    if not name:
        return None
    query = {"query": name, "language": "fr-FR"}
    if year and kind == "movie":
        query["year"] = year
    try:
        results = core.tmdb(cfg, f"/search/{kind}", **query).get("results", [])
        if not results and "year" in query:                       # année du fichier parfois décalée
            results = core.tmdb(cfg, f"/search/{kind}", query=name, language="fr-FR").get("results", [])
    except RuntimeError:
        return None
    if not results:
        return None
    plain = name.casefold()
    best = next((r for r in results if plain in {str(r.get(k, "")).casefold() for k in
                                                 ("title", "original_title", "name", "original_name")}), results[0])
    poster = best.get("poster_path")
    return {"type": kind, "id": best["id"], "title": best.get("title") or best.get("name", ""),
            "year": (best.get("release_date") or best.get("first_air_date") or "")[:4],
            "poster": "https://image.tmdb.org/t/p/w342" + poster if poster else "", "line": line}


def add(text, shop="Apple TV"):
    cfg = core.config()
    if not cfg["tmdb_key"]:
        raise RuntimeError("Il faut d'abord une clé TMDB (réglages).")
    lines = titles(str(text))
    if not lines:
        raise RuntimeError("Aucun titre dans la liste.")
    with ThreadPoolExecutor(6) as pool:
        found = list(pool.map(lambda x: match(cfg, x), lines[:MAX_LINES]))
    with core.file_lock:
        data = store()
        have = {(i["type"], i["id"]) for i in data["items"]}
        for item in filter(None, found):
            if (item["type"], item["id"]) not in have:
                have.add((item["type"], item["id"]))
                data["items"].append({**item, "shop": str(shop)[:20]})
        core._save("purchases.json", data)
    return {**listing(), "added": len([f for f in found if f]),
            "missed": [x for x, f in zip(lines, found) if not f], "left": lines[MAX_LINES:]}


def remove(kind, tmdb_id):
    with core.file_lock:
        data = store()
        data["items"] = [i for i in data["items"] if (i["type"], i["id"]) != (kind, int(tmdb_id))]
        core._save("purchases.json", data)
    return listing()


def listing():
    cfg = core.config()
    have = {k: discover.owned(cfg, k) for k in ("movie", "tv")}
    items = sorted(store()["items"], key=lambda i: i["title"].casefold())
    return {"items": [{**i, "owned": ("tmdb", i["id"]) in have[i["type"]]} for i in items]}
