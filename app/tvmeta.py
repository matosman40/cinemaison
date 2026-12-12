"""Programme TV enrichi : affiche, note et fiche TMDB des films et séries, cherchées en arrière-plan."""
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import core
import discover
import foryou
import tv

MISS = 7 * 86400          # un titre introuvable est retenté au bout d'une semaine
LIMIT = 6000
lock = threading.Lock()
busy = threading.Lock()
_cache = None
_queue = {}


def kind_of(categories):
    """« movie », « tv » ou "" d'après les genres du programme."""
    for name in map(tv.plain, categories):
        if re.match(r"(serie|feuilleton|sitcom)", name):
            return "tv"
        if re.match(r"(film|telefilm|long[ -]metrage)\b", name):
            return "movie"
    return ""


def cache():
    global _cache
    if _cache is None:
        _cache = core._load("tvmeta.json", {})
    return _cache


def pick(results, title, year):
    """Le résultat qui porte exactement ce titre ; l'année départage les homonymes."""
    wanted = tv.plain(title)
    for r in results:
        if wanted not in (tv.plain(r.get(k, "")) for k in ("title", "name", "original_title", "original_name")):
            continue
        date = r.get("release_date") or r.get("first_air_date") or ""
        # pour une série, l'année du programme est celle de l'épisode, pas de la création
        if "title" in r and year and date and abs(int(date[:4]) - int(year)) > 1:
            continue
        return r
    return None


def lookup(cfg, kind, title, year):
    found = pick(core.tmdb(cfg, f"/search/{kind}", query=title, language="fr-FR",
                           include_adult="false").get("results", []), title, year)
    if not found:
        return {}
    cards = discover.present(cfg, kind, [found])[0]
    return {k: v for k, v in cards[0].items() if k not in ("owned", "votes")}


def work(cfg):
    if not busy.acquire(blocking=False):
        return
    try:
        while True:
            with lock:
                batch = list(_queue.items())[:40]
            if not batch:
                return

            def one(entry):
                key, (kind, title, year) = entry
                try:
                    return key, lookup(cfg, kind, title, year)
                except (RuntimeError, KeyError, TypeError, ValueError):
                    return key, None              # panne : on réessaiera

            with ThreadPoolExecutor(4) as pool:
                done = list(pool.map(one, batch))
            with lock:
                for key, meta in done:
                    _queue.pop(key, None)
                    if meta is not None:
                        cache()[key] = {"t": time.time(), "m": meta}
                for old in list(cache())[:max(0, len(cache()) - LIMIT)]:
                    del cache()[old]
                core._save("tvmeta.json", cache())
            if all(meta is None for _, meta in done):
                with lock:
                    _queue.clear()
                return
    finally:
        busy.release()


def server_has(cfg, kind, have):
    if kind not in have:
        try:
            have[kind] = discover.owned(cfg, kind)
        except (RuntimeError, KeyError, TypeError):
            have[kind] = set()
    return have[kind]


def enrich(items):
    """Ajoute la fiche connue à chaque film ou série ; renvoie combien restent à chercher."""
    cfg = core.config()
    if not cfg["tmdb_key"]:
        return 0
    seen, have, pending = foryou.store(), {}, 0
    with lock:
        for item in items:
            kind = kind_of(item["categories"])
            if not kind:
                continue
            key = f"{kind}|{tv.plain(item['title'])}|{item.get('year', '') if kind == 'movie' else ''}"
            hit = cache().get(key)
            if not hit or not hit["m"] and time.time() - hit["t"] > MISS:
                _queue[key] = (kind, item["title"], item.get("year", ""))
                pending += 1
            elif hit["m"]:
                item["meta"] = dict(hit["m"])
    for item in items:
        meta = item.get("meta")
        if meta:
            meta["owned"] = ("tmdb", meta["id"]) in server_has(cfg, meta["type"], have)
            meta["seen"] = meta["type"] == "movie" and foryou.is_seen(seen, "movie", meta["id"])
    if pending:
        threading.Thread(target=work, args=(cfg,), daemon=True).start()
    return pending
