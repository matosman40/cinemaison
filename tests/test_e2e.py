"""Test de bout en bout avec de faux serveurs Plex, Radarr, Sonarr et TMDB."""
import datetime
import gzip
import json
import os
import re
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

CALLS = []          # requêtes qui modifient quelque chose
OLD = int(time.time()) - 30 * 86400
PLAYING = []        # lectures en cours, tous comptes confondus
SOON_EXISTS = []    # collection déjà créée dans Plex


def media(path):
    return [{"Part": [{"file": path, "size": 1000}]}]


def movie(rk, title, tmdb, **kw):
    return {"ratingKey": rk, "title": title, "year": 2020, "Guid": [{"id": f"tmdb://{tmdb}"}, {"id": "imdb://tt2"}],
            "Media": media(f"/m/{title}.mkv"), **kw}


MOVIES = [
    movie(1, "Vu", 101, viewCount=1, lastViewedAt=OLD),
    movie(2, "SurCanal", 102),
    movie(3, "NiVuNiStream", 103),
    movie(4, "Protege", 104, viewCount=1, lastViewedAt=OLD),
    movie(5, "EnCours", 105, viewOffset=500),
    movie(6, "VuHier", 106, viewCount=1, lastViewedAt=int(time.time()) - 86400),
    movie(7, "JDownloader", 107, viewCount=1, lastViewedAt=OLD),
]


def ep(rk, season, num, path, **kw):
    return {"ratingKey": rk, "grandparentRatingKey": 50, "parentIndex": season, "index": num,
            "Media": media(path), **kw}


EPISODES = [
    ep(51, 1, 1, "/tv/Season/S01E01.mkv", viewCount=1, lastViewedAt=OLD),
    ep(52, 1, 2, "/tv/Season/S01E02.mkv"),
    ep(53, 1, 3, "/tv/Season/S01E03-04.mkv", viewCount=1, lastViewedAt=OLD),   # fichier double
    ep(54, 1, 4, "/tv/Season/S01E03-04.mkv"),                                  # 2e moitié non vue
    ep(55, 2, 1, "/tv/Season/S02E01.mkv"),                                     # saison 2 sur Canal+
]


class Fake(BaseHTTPRequestHandler):
    def send(self, body):
        data = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        u = urlsplit(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        p = u.path
        mc = lambda **kw: self.send({"MediaContainer": kw})
        if p == "/library/sections":
            return mc(Directory=[{"key": "1", "type": "movie"}, {"key": "2", "type": "show"}])
        if p == "/library/sections/1/label":
            return mc(Directory=[{"key": "9", "title": "Garder"}])
        if p.endswith("/label"):
            return mc(Directory=[])
        if p == "/library/sections/1/all":
            items = [MOVIES[3]] if q.get("label") else MOVIES
            return mc(Metadata=items, totalSize=len(items))
        if p == "/library/sections/2/all":
            items = EPISODES if q["type"] == "4" else [
                {"ratingKey": 50, "title": "Serie", "Guid": [{"id": "tvdb://900"}, {"id": "tmdb://200"}]}]
            return mc(Metadata=items, totalSize=len(items))
        if p == "/status/sessions/history/all":
            seen = {"1": [1, 2], "2": [1]}[q["accountID"]]
            items = [{"ratingKey": str(k), "viewedAt": OLD} for k in seen]
            return mc(Metadata=items, totalSize=len(items))
        if p.endswith("/system/status"):
            return self.send({})
        if p == "/status/sessions":
            return mc(Metadata=[{"ratingKey": k} for k in PLAYING])
        if p == "/library/metadata/1":
            return mc(Metadata=[{"ratingKey": 1, "title": "Vu", "summary": "Un resume.", "Guid": MOVIES[0]["Guid"], "Role": [{"tag": "Actrice", "role": "Elle"}]}])
        if p == "/radarr/api/v3/config/mediamanagement":
            return self.send({"id": 1, "recycleBin": "", "autre": True})
        if p == "/tmdb/search/multi":
            return self.send({"results": [{"media_type": "movie", "id": 102, "title": "SurCanal",
                                           "release_date": "2020-01-01", "overview": "x", "poster_path": None},
                                          {"media_type": "person", "id": 1, "name": "Quelqu'un"}]})
        if p == "/tmdb/movie/102":
            return self.send({"title": "SurCanal", "release_date": "2020-01-01"})
        if p == "/search":
            return mc(Metadata=[])
        if p == "/imdb":
            data = gzip.compress(b"tconst\taverageRating\tnumVotes\ntt1\t6.1\t900\ntt2\t8.4\t5000\n")
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            return self.wfile.write(data)
        if p.startswith("/trakt/sync/watched/"):
            kind = "movie" if p.endswith("movies") else "show"
            if q.get("page") != "1":
                return self.send([])
            number = 101 if kind == "movie" else 555
            return self.send([{"last_watched_at": "2026-01-02T10:00:00.000Z", kind: {"ids": {"trakt": 1, "tmdb": number}}}])
        if p.endswith("/recommendations"):
            return self.send({"results": [{"id": 101, "title": "Déjà vu"}, {"id": 902, "title": "Proche"}]})
        if p.startswith("/tmdb/trending/"):
            return self.send({"results": []})
        if p == "/tmdb/discover/movie":
            return self.send({"total_pages": 1, "results": [
                {"id": 102, "title": "SurCanal", "release_date": "2020-01-01"},
                {"id": 900, "title": "Mieux", "release_date": "2024-05-02"}]})
        if p == "/tmdb/discover/tv":
            return self.send({"total_pages": 1, "results": [{"id": 901, "name": "Episode"}]})
        if p == "/identity":
            return mc(machineIdentifier="abc")
        if p == "/library/sections/1/collections":
            made = any(c[0] == "POST" and c[1] == "/library/collections" for c in CALLS)
            return mc(Metadata=[{"ratingKey": 555}] if made or SOON_EXISTS else [])
        if p == "/radarr/api/v3/qualityprofile":
            return self.send([{"id": 4, "name": "HD"}])
        if p == "/radarr/api/v3/movie/lookup/tmdb":
            return self.send({"tmdbId": 900, "title": "Mieux"})
        if p == "/tmdb/movie/101":
            return self.send({"belongs_to_collection": {"id": 10}})
        if p == "/tmdb/collection/10":
            return self.send({"name": "Saga", "parts": [{"id": 101, "release_date": "2001-01-01"},
                                                       {"id": 999, "release_date": "2003-01-01", "title": "Suite"}]})
        if p.startswith("/library/metadata/1,"):
            streams = [{"streamType": 2, "language": "Français"}, {"streamType": 2, "language": "Indonesia"}]
            return mc(Metadata=[{"ratingKey": int(k), "Media": [{"Part": [{"Stream": streams}]}]}
                                for k in p.rsplit("/", 1)[1].split(",")])
        if p.endswith("/api/v3/diskspace"):
            return self.send([{"path": "/", "freeSpace": 1, "totalSpace": 2},
                              {"path": "/data", "freeSpace": 5 * 10 ** 11, "totalSpace": 10 ** 12}])
        if p.endswith("/api/v3/rootfolder"):
            return self.send([{"path": "/data/films"}])
        if p.endswith("/api/v3/filesystem"):
            return self.send({"parent": "/", "directories": [{"name": "corbeille", "path": "/data/corbeille/"}]})
        if p.endswith("/external_ids"):
            return self.send({"imdb_id": "tt1" if "/102/" in p else "tt2"})
        if p == "/accounts":
            return mc(Account=[{"id": 0, "name": ""}, {"id": 1, "name": "Papa"}, {"id": 2, "name": "Maman"}])
        if p in ("/tmdb/watch/providers/movie", "/tmdb/watch/providers/tv"):
            return self.send({"results": [{"provider_id": 381, "provider_name": "Canal+"},
                                          {"provider_id": 531, "provider_name": "Paramount Plus"},
                                          {"provider_id": 8, "provider_name": "Netflix"},
                                          {"provider_id": 337, "provider_name": "Disney Plus"}]})
        if p == "/tmdb/tv/555":
            day = datetime.date.today()
            return self.send({"name": "Suite", "origin_country": ["US"], "status": "Returning Series",
                              "networks": [{"name": "HBO"}],
                              "next_episode_to_air": {"air_date": str(day + datetime.timedelta(days=12)),
                                                      "season_number": 3, "episode_number": 1},
                              "last_episode_to_air": {"air_date": str(day - datetime.timedelta(days=90)),
                                                      "season_number": 2, "episode_number": 8}})
        if p == "/tmdb/tv/555/season/3":
            day = datetime.date.today()
            return self.send({"episodes": [{"air_date": str(day + datetime.timedelta(days=n)), "season_number": 3,
                                            "episode_number": e} for e, n in ((1, 12), (2, 19))]})
        if p == "/tmdb/movie/900":
            return self.send({"id": 900, "title": "Riche", "overview": "Résumé", "release_date": "2024-01-01", "runtime": 125,
                              "poster_path": "/p.jpg", "genres": [{"name": "Drame"}], "production_companies": [{"name": "Studio", "logo_path": "/s.png"}],
                              "credits": {"cast": [{"id": 1, "name": "Bo", "character": "Héros", "profile_path": "/b.jpg"}],
                                          "crew": [{"id": 2, "name": "Ana", "job": "Director"}]},
                              "videos": {"results": [{"site": "YouTube", "key": "clip", "type": "Clip", "iso_639_1": "fr"},
                                                     {"site": "YouTube", "key": "trailer-en", "type": "Trailer", "iso_639_1": "en"},
                                                     {"site": "YouTube", "key": "trailer", "type": "Trailer", "iso_639_1": "fr"},
                                                     {"site": "Vimeo", "key": "x", "type": "Trailer"}]},
                              "images": {"logos": [{"file_path": "/en.png", "iso_639_1": "en"}, {"file_path": "/fr.png", "iso_639_1": "fr"}]},
                              "release_dates": {"results": [{"iso_3166_1": "FR", "release_dates": [{"certification": "12"}]}]},
                              "watch/providers": {"results": {"FR": {"flatrate": [{"provider_id": 8, "provider_name": "Netflix", "logo_path": "/n.jpg"}]}}}})
        if p == "/tmdb/search/person":
            return self.send({"results": [{"id": 2, "name": "Ana", "known_for_department": "Directing", "popularity": 3}]})
        if p == "/tmdb/person/2":
            return self.send({"name": "Ana", "biography": "Bio"})
        if p == "/tmdb/person/2/combined_credits":
            return self.send({"cast": [{"id": 7, "media_type": "tv", "name": "Plateau", "genre_ids": [10767]}],
                              "crew": [{"id": 101, "media_type": "movie", "title": "Film", "job": "Director"}]})
        if p == "/tmdb/movie/556":
            day = datetime.date.today()
            dated = lambda n, kind: {"type": kind, "release_date": f"{day + datetime.timedelta(days=n)}T00:00:00.000Z"}
            return self.send({"title": "Bientôt", "origin_country": ["US"], "release_dates": {"results": [
                {"iso_3166_1": "US", "release_dates": [dated(-30, 3)]},
                {"iso_3166_1": "FR", "release_dates": [dated(-20, 3)]}]}})
        if p.startswith("/tmdb/"):
            on = p in ("/tmdb/movie/102/watch/providers", "/tmdb/tv/200/season/2/watch/providers")
            return self.send({"results": {"FR": {"flatrate": [
                {"provider_id": 381, "provider_name": "Canal+"}] if on else []}}})
        if p == "/radarr/api/v3/tag":
            return self.send([])
        if p == "/radarr/api/v3/movie" and q.get("tmdbId") == "900":
            return self.send([])
        if p == "/radarr/api/v3/movie":
            return self.send([{"id": i, "tmdbId": 100 + i, "tags": [],
                               "hasFile": True, "movieFile": {"id": 700 + i, "size": 5000,
                                             "relativePath": MOVIES[i - 1]["title"] + ".mkv"}} for i in range(1, 7)])
        if p == "/sonarr/api/v3/tag":
            return self.send([])
        if p == "/sonarr/api/v3/series":
            return self.send([{"id": 9, "tvdbId": 900, "tags": []}])
        if p == "/sonarr/api/v3/episodefile":
            return self.send([{"id": i, "relativePath": f"Season/{n}.mkv", "size": 10}
                              for i, n in ((801, "S01E01"), (802, "S01E02"), (803, "S01E03-04"), (805, "S02E01"))])
        if p == "/sonarr/api/v3/episode":
            return self.send([{"id": i, "episodeFileId": f} for i, f in
                              ((1, 801), (2, 802), (3, 803), (4, 803), (5, 805))])
        self.send_error(404)

    def change(self):
        length = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(length)) if length else None
        CALLS.append((self.command, urlsplit(self.path).path, body))
        if self.command == "POST" and urlsplit(self.path).path == "/library/collections":
            SOON_EXISTS.append(1)
            return self.send({"MediaContainer": {"Metadata": [{"ratingKey": 555}]}})
        self.send({})

    do_PUT = do_DELETE = do_POST = change

    def log_message(self, *a):
        pass


def test_revanche():
    """Mêmes joueurs, mêmes réglages : les téléphones gardent leur jeton."""
    import room
    code = room.create({"modes": ["rebus"], "each": 3, "level": "easy", "reveal": 0, "seconds": -1}, studio=True)["code"]
    token = room.join({"code": code, "name": "Revanche"})["token"]
    r = room.rooms[code]
    try:
        room.join({"code": code, "name": "revanche"})
        raise AssertionError("prénom pris par un joueur présent")
    except RuntimeError:
        pass
    r["players"][token]["seen"] -= 60                      # téléphone perdu : le joueur reprend sa place
    r["players"][token]["score"] = 42
    token = room.join({"code": code, "name": "revanche"})["token"]
    assert len(r["players"]) == 1 and r["players"][token]["score"] == 42
    room.advance({"code": code, "phase": "lobby", "n": 0})
    late = room.join({"code": code, "name": "Retard", "junior": True})["token"]
    assert r["players"][late]["asked"] == 1 and r["players"][late]["hidden"], "arrivé en cours de question"
    room.again({"code": code})
    assert r["phase"] == "question", "pas de revanche au milieu d'une partie"
    while r["phase"] != "end":
        room.advance({"code": code, "phase": r["phase"], "n": r["n"]})
    assert room.again({"code": code})["phase"] == "lobby"
    assert room.view(code, token)["phase"] == "lobby" and r["players"][token]["score"] == 0 and len(r["players"]) == 2
    room.close(code)


def test_animation():
    """Manches, mise, élimination, image dévoilée, badges, réactions, thème des petits et quiz maison."""
    import base64, room, quiz, quiz_custom, quiz_scores
    def play(code, picks, n):
        r = room.rooms[code]
        r["started"] = min(r["started"], time.time())
        q = r["questions"][r["n"]]
        for token, good in picks.items():
            room.answer({"code": code, "token": token, "n": r["n"], "choice": q["answer"] if good else (q["answer"] + 1) % len(q["choices"])})
    qs = quiz.build(["rebus", "kids"], 8, level="easy", final=True, rounds=True)["questions"]
    assert [q["round"]["n"] for q in qs if "round" in q] == [1, 2, 3], "deux thèmes et la finale"
    names = [q["key"].split(":")[0] for q in qs if not q.get("double")]
    assert sum(a != b for a, b in zip(names, names[1:])) == 1 and qs[-1]["double"], "un thème après l'autre"
    kids = quiz.build(["kids"], 20, level="easy", free=True)["questions"]
    assert len(kids) == 20 and all(len(q["choices"]) >= 2 and not q.get("free") for q in kids)

    code = room.create({"modes": ["kids"], "each": 4, "level": "easy", "reveal": 0, "seconds": -1, "wager": True,
                        "elimination": True, "rounds": True}, studio=True)["code"]
    ana, bob, cle = (room.join({"code": code, "name": n, "avatar": "🦊"})["token"] for n in ("Ana", "Bob", "Cléo"))
    r = room.rooms[code]
    step = lambda: room.advance({"code": code, "phase": r["phase"], "n": r["n"]})
    step()
    for n in range(3):
        play(code, {ana: True, bob: True, cle: False}, n)
        assert r["phase"] == "reveal"
        step()
    assert r["players"][cle]["lives"] == 0 and room.view(code, cle)["out"]
    assert r["phase"] == "bet", "mise avant la dernière question"
    room.bet({"code": code, "token": ana, "stake": 100})
    room.bet({"code": code, "token": bob, "stake": 33})                   # mise inconnue : ignorée
    assert r["phase"] == "bet"
    room.bet({"code": code, "token": bob, "stake": 0})
    assert r["phase"] == "question", "tous les survivants ont misé"
    before = r["players"][ana]["score"]
    room.react({"code": code, "token": cle, "emoji": "🔥"})
    room.react({"code": code, "token": cle, "emoji": "🔥"})
    room.react({"code": code, "token": cle, "emoji": "<b>"})
    assert len(room.screen(code)["reactions"]) == 1
    play(code, {ana: False, bob: True}, 3)
    assert r["players"][ana]["score"] == 0 and r["players"][ana]["gained"] == -before, "mise perdue"
    step()
    assert r["phase"] == "end"
    done = room.screen(code)
    assert done["players"][0]["name"] == "Bob" and any(a["badge"] == "🔥 En feu" for a in done["awards"]), done["awards"]
    assert any(x["label"] == "La plus dure" for x in done["recap"])
    assert any(p["badges"] for p in quiz_scores.ranking() if p["name"] == "Bob")
    room.again({"code": code})
    assert r["players"][cle]["lives"] == 3 and r["awards"] == [] and r["players"][ana]["avatar"] == "🦊"
    room.close(code)

    code = room.create({"modes": ["kids"], "each": 3, "level": "easy", "reveal": 0, "seconds": -1, "rounds": True}, studio=True)["code"]
    room.rooms[code]["questions"][0]["round"] = {"n": 1, "of": 2, "title": "Essai"}
    ana = room.join({"code": code, "name": "Ana"})["token"]
    room.advance({"code": code, "phase": "lobby", "n": 0})
    room.answer({"code": code, "token": ana, "n": 0, "choice": 0})
    assert not room.rooms[code]["players"][ana]["pick"], "pas de réponse pendant l'annonce"
    assert room.view(code, ana)["wait"] > 0
    room.close(code)

    photo = "data:image/jpeg;base64," + base64.b64encode(b"\xff\xd8photo").decode()
    saved = quiz_custom.edit({"prompt": "Qui est-ce ?", "good": "Papi", "others": ["Mamie", "Papi", ""], "photo": photo})["questions"]
    assert saved[0]["others"] == ["Mamie"] and saved[0]["photo"]
    for bad in ({"prompt": "x", "good": "a", "others": []}, {"prompt": "x", "good": "a", "others": ["b"], "photo": "bm9u"}):
        try:
            quiz_custom.edit(bad)
            raise AssertionError("saisie refusée attendue")
        except RuntimeError:
            pass
    assert quiz_custom.photo_path("../../etc") is None
    q = quiz.build(["custom"], 3, level="easy")["questions"][0]
    assert q["image"].endswith(saved[0]["id"]) and q["sharp"] and q["choices"][q["answer"]] == "Papi"
    assert quiz_custom.edit({"action": "delete", "id": saved[0]["id"]})["questions"] == []

    code = room.create({"modes": ["kids"], "each": 3, "level": "easy", "unveil": True, "seconds": 20}, studio=True)["code"]
    room.rooms[code]["questions"][0]["type"] = "image"
    ana = room.join({"code": code, "name": "Ana"})["token"]
    room.advance({"code": code, "phase": "lobby", "n": 0})
    assert room.screen(code)["worth"] == 300
    room.close(code)


def main():
    fake = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
    threading.Thread(target=fake.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{fake.server_port}"
    os.environ.update(DATA_DIR=tempfile.mkdtemp(), TMDB_URL=base + "/tmdb", IMDB_URL=base + "/imdb")
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app"))
    import core

    core.save_config({"plex_url": base, "plex_token": "t", "radarr_url": base + "/radarr", "radarr_key": "k",
                      "sonarr_url": base + "/sonarr", "sonarr_key": "k", "tmdb_key": "x", "providers": [381], "streaming_days": 0})
    assert [(p["name"], p["brand"]) for p in core.provider_list(core.config())] == [
        ("Canal+", "Canal+"), ("Disney Plus", "Disney+"), ("Netflix", "Netflix"), ("Paramount Plus", "Paramount+")]
    # seuls les abonnements de départ sont pré-cochés, une seule fois
    core.save_config({"providers": [], "providers_init": False})
    core.preselect()
    assert core.config()["providers"] == [381, 531], core.config()["providers"]
    core.save_config({"providers": []})
    core.preselect()
    assert core.config()["providers"] == [], "un choix vide doit être respecté"
    core.save_config({"providers": [381]})
    titles = lambda: {i["title"] for i in core.last_scan()["items"]}

    core.run()
    assert titles() == {"Vu (2020)", "SurCanal (2020)", "Serie S01E01", "Serie S02E01"}, titles()
    core.run(keys={i["key"] for i in core.last_scan()["items"]})
    assert not CALLS, "la simulation ne doit rien modifier"

    core.save_config({"live": True})
    core.run(scheduled=True)
    assert not CALLS, "le délai d'attente doit bloquer la suppression automatique"

    core.save_config({"grace_days": 0, "max_delete": 1})
    core.run(scheduled=True)
    assert sum(c[0] == "DELETE" for c in CALLS) == 1, "plafond"

    CALLS.clear()
    core.save_config({"max_delete": 30, "delete_unmanaged": True})
    core.set_protected("movie:2", "SurCanal", True)
    core.run(scheduled=True)
    deleted = sorted(c[1] for c in CALLS if c[0] == "DELETE")
    assert deleted == ["/library/metadata/7", "/radarr/api/v3/moviefile/701",
                       "/sonarr/api/v3/episodefile/801", "/sonarr/api/v3/episodefile/805"], deleted
    first = CALLS[0]
    assert first[0] == "PUT" and first[2]["monitored"] is False, "désactiver le suivi avant de supprimer"

    # activer ou non une plateforme change la liste
    core.save_config({"live": False, "providers": []})
    core.run()
    assert "SurCanal (2020)" not in titles(), titles()
    core.save_config({"providers": [381]})

    # onglet « Où le voir ? »
    core.save_config({"providers": [381]})
    import discover
    found = discover.search("canal")        # mêmes fiches qu'ailleurs : notes, serveur, « vu »
    assert [(r["title"], r["year"]) for r in found] == [("SurCanal", "2020")], found
    assert found[0]["owned"] is True and found[0]["imdb"] == 6.1 and "seen" in found[0], found
    w = core.where("movie", "102")
    assert w["included"] == ["Canal+"] and w["other"] == [] and w["server"] is True, w

    # Découvrir : classement par note IMDb, masquage de ce qu'on a déjà
    import discover
    d = discover.discover({"type": "movie", "sort": "imdb"})
    assert [(x["title"], x["imdb"], x["owned"]) for x in d["items"]] == [
        ("Mieux", 8.4, False), ("SurCanal", 6.1, True)], d
    assert [x["title"] for x in discover.discover({"hide": "1"})["items"]] == ["Mieux"]
    assert [x["title"] for x in discover.discover({"min": "7"})["items"]] == ["Mieux"]
    best = discover.gems({"days": "30", "min": "7"})["items"]
    assert [x["title"] for x in best] == ["Mieux"] and best[0]["sub"], best
    assert discover.gems({"days": "999", "min": "9"})["items"] == []

    # sorties : cinéma sans séries, abonnements avec nouveaux épisodes
    r = discover.releases({"period": "week", "source": "cinema"})
    assert [m["title"] for m in r["movies"]] == ["SurCanal", "Mieux"] and [x["title"] for x in r["series"]] == ["Episode"], r
    for source in ("tendances", "vod", "plateformes"):
        assert "movies" in discover.releases({"source": source}), source
    r = discover.releases({"period": "day", "source": "abos"})
    assert r["start"] == r["end"] and [x["title"] for x in r["series"]] == ["Episode"], r
    assert r["movies"][1]["imdb"] == 8.4

    assert core.folders("radarr", "/data")["folders"][0]["name"] == "corbeille"

    # Mes films : notes, protections, simulation puis suppression à la main
    import library
    core.save_config({"live": False, "delete_unmanaged": False})
    films = {m["title"]: m for m in library.movies()["movies"]}
    assert len(films) == 7 and films["Vu"]["imdb"] == 8.4 and films["Vu"]["watched"], films["Vu"]
    assert films["Protege"]["blocked"].startswith("Gardé") and "Hors Radarr" in films["JDownloader"]["blocked"]
    CALLS.clear()
    PLAYING.append(2)
    r = library.delete([1, 2, 4, 7, 999])
    assert r["simulated"] and r["done"] == ["1"] and len(r["refused"]) == 4 and not CALLS, r
    core.save_config({"live": True})
    r = library.delete([1, 2, 4, 7])
    PLAYING.clear()
    assert r["done"] == ["1"] and [c[0] for c in CALLS] == ["PUT", "DELETE"], (r, CALLS)
    assert CALLS[1][1] == "/radarr/api/v3/moviefile/701"
    CALLS.clear()
    core.save_config({"delete_unmanaged": True, "excluded_paths": "/m/SurCanal.mkv"})
    r = library.delete([2, 7])
    assert r["done"] == ["7"] and CALLS == [("DELETE", "/library/metadata/7", None)], (r, CALLS)
    CALLS.clear()
    core.save_config({"excluded_paths": "", "live": False})
    assert library.reviews("1")["links"]

    # la protection suit le film même si Plex lui redonne un autre numéro
    core.set_protected("movie:1", "Vu", True, ["movie-tmdb:101"])
    MOVIES[0]["ratingKey"] = 91
    core.run()
    assert "Vu (2020)" not in titles(), titles()
    core.set_protected("movie:91", "Vu", False, ["movie-tmdb:101"])
    MOVIES[0]["ratingKey"] = 1
    assert not core.protected().get("movie:1")
    # ancienne protection (titre seul) complétée à l'analyse suivante
    core._save("protected.json", {"movie:1": "Vu"})
    core.run()
    assert "movie-tmdb:101" in core.kept_keys(), core.kept_keys()
    core._save("protected.json", {})

    # abonnements : bien noté ou arrivé depuis peu = gardé ; jeunesse jamais proposée
    MOVIES[1]["audienceRating"] = 8.6
    core.run()
    assert "SurCanal (2020)" not in titles(), titles()
    MOVIES[1]["audienceRating"] = 5.0
    core.save_config({"streaming_days": 14})
    core._save("streaming.json", {})
    core.run()
    assert "SurCanal (2020)" not in titles(), titles()
    core.save_config({"streaming_days": 0})
    MOVIES[1]["Genre"] = [{"tag": "Familial"}]
    core.run()
    assert "SurCanal (2020)" not in titles(), titles()
    del MOVIES[1]["Genre"], MOVIES[1]["audienceRating"]
    core.run()
    assert "SurCanal (2020)" in titles(), titles()
    assert core.missing_bins(core.config()) == ["Radarr", "Sonarr (injoignable)"], core.missing_bins(core.config())
    assert any(x["title"] == "Films vus par l'application" for x in library.diagnostic())
    assert {"OMDb", "YouTube", "JDownloader", "Notifications"} <= {x["title"] for x in library.diagnostic()}

    # séries par saison : simulation, puis suppression réelle sans toucher au fichier partagé
    core.save_config({"live": False, "delete_unmanaged": False})
    seasons = {c["id"]: c for c in library.series()["seasons"]}
    assert seasons["50:1"]["episodes"] == 4 and seasons["50:1"]["state"] == "en cours" or seasons["50:1"]["state"] == "abandonnée", seasons
    CALLS.clear()
    assert library.delete_seasons(["50:2"])["done"] == ["50:2"] and not CALLS
    core.save_config({"live": True})
    PLAYING.append(52)
    r = library.delete_seasons(["50:1"])
    PLAYING.clear()
    gone = sorted(c[1].rsplit("/", 1)[1] for c in CALLS if c[0] == "DELETE")
    assert r["done"] == ["50:1"] and gone == ["801", "803"], (r, gone)
    CALLS.clear()
    core.set_protected("show:50", "Serie", True)
    assert library.delete_seasons(["50:2"])["refused"] and not CALLS
    core.set_protected("show:50", "Serie", False)

    # une version d'un film en double
    MOVIES[6]["Media"] = [{"id": 1, "Part": [{"file": "/m/JDownloader.mkv", "size": 1000}]},
                          {"id": 2, "videoResolution": "4k", "Part": [{"file": "/m/JD-4k.mkv", "size": 3000}]}]
    core.save_config({"delete_unmanaged": True})
    library.delete_version("7", 2)
    assert CALLS == [("DELETE", "/library/metadata/7/media/2", None)], CALLS
    MOVIES[6]["Media"] = media("/m/JDownloader.mkv")
    CALLS.clear()

    assert set(library.languages()) == {"1", "2", "3", "4", "5", "6", "7"}
    assert library.languages()["1"]["audio"] == ["Français", "Indonesia"]
    assert library.disk() == [{"path": "/data/films", "free": 5 * 10 ** 11, "total": 10 ** 12}], library.disk()

    # collection « Bientôt supprimés » : créée puis retirée, sans toucher aux films
    core.save_config({"live": True, "auto": True, "soon_collection": True, "rule_streaming": True,
                      "delete_unmanaged": False})
    CALLS.clear()
    core.run()
    assert ("POST", "/library/collections", None) in CALLS, CALLS
    assert core._load("soon.json", {}) == {"1": "555"}
    core.save_config({"soon_collection": False})
    CALLS.clear()
    core.run()
    assert CALLS == [("DELETE", "/library/collections/555", None)], CALLS
    CALLS.clear()

    # ajout à Radarr et bilan du mois
    assert core.radarr_add(900)["title"] == "Mieux"
    assert CALLS[-1][0] == "POST" and CALLS[-1][2]["rootFolderPath"] == "/data/films" and CALLS[-1][2]["qualityProfileId"] == 4
    CALLS.clear()
    mails = []
    original, core.notify = core.notify, lambda cfg, title, message: mails.append(message) or True
    core.save_config({"ntfy_url": "http://exemple.invalid/x"})
    core._save("report.json", "")
    assert not core.monthly_report(core.config()), "pas de bilan à l'installation"
    core._save("report.json", "2000-01")
    core._save("history.json", [{"time": 946684800 + 86400 * 10, "title": "x", "size": 2 * 10 ** 9}])
    assert core.monthly_report(core.config()) and "1 suppression, 2.0 Go" in mails[0], mails
    assert not core.monthly_report(core.config())
    core.notify = original
    core.save_config({"ntfy_url": "", "live": False})

    # sagas : un film manquant sur deux
    library.forget_cache()
    found = library.sagas()
    assert [(s["name"], s["have"], s["total"]) for s in found] == [("Saga", 1, 2)], found

    # Trakt : connexion par code, import, puis « Pour moi »
    import trakt, foryou
    trakt.API = trakt.AUTH = base + "/trakt"
    core.save_config({"trakt_id": "abc"})
    answers = [(200, {"device_code": "d", "user_code": "ABCD1234", "verification_url": "https://trakt.tv/activate"}),
               (400, {"error": "authorization_pending"}),
               (200, {"access_token": "t1", "refresh_token": "r1", "expires_in": 60}),
               (200, {"access_token": "t2", "refresh_token": "r2", "expires_in": 604800})]
    real = trakt.call
    trakt.call = lambda url, body=None, **kw: answers.pop(0) if "/oauth/" in url else real(url, body, **kw)
    assert trakt.start()["code"] == "ABCD1234"
    assert trakt.poll() == {"done": False} and trakt.poll() == {"done": True}
    got = trakt.sync()                       # jeton presque expiré : renouvelé avant la lecture
    assert got["connected"] and got["movies"] == 1 and got["shows"] == 1, got
    assert trakt.data()["tokens"]["refresh"] == "r2" and not answers
    trakt.call = real
    core.save_config({"trakt_clean": True})
    cfg_now = core.config()
    assert core.Scanner(cfg_now).watched({"type": "movie", "ratingKey": "1", "Guid": [{"id": "tmdb://101"}]})
    core.save_config({"trakt_clean": False})
    assert not core.Scanner(core.config()).watched({"type": "movie", "ratingKey": "1", "Guid": [{"id": "tmdb://101"}]})
    picks = foryou.suggestions()
    assert picks["seen"]["movies"] >= 1 and picks["seen"]["shows"] >= 1, picks["seen"]
    offered = [(c["type"], c["id"]) for r in picks["rows"] for c in r["items"]]
    assert ("movie", 101) not in offered and len(offered) == len(set(offered)), offered
    foryou.mark("movie", 900, True)
    assert foryou.flag([{"type": "movie", "id": 900}])[0]["seen"]
    foryou.mark("movie", 900, False)
    assert not foryou.flag([{"type": "movie", "id": 900}])[0]["seen"]
    assert trakt.disconnect()["connected"] is False
    core.save_config({"trakt_id": ""})

    # une tâche du planificateur en panne ne bloque pas l'analyse automatique
    import server as srv
    ran, keep = [], (core.monthly_report, srv.scheduled_scan)
    core.monthly_report = lambda cfg: (_ for _ in ()).throw(RuntimeError("panne"))
    srv.scheduled_scan = lambda cfg: ran.append(1)
    srv.tick()
    core.monthly_report, srv.scheduled_scan = keep
    assert ran == [1]

    # historique : sans doublon, et conservé même si Plex ne répond plus
    import history
    past = history.listing()
    names = [(i["type"], i["title"]) for i in past["items"]]
    assert names and len(names) == len(set(names)) and not past["error"], past
    assert any(i["type"] == "movie" and i["owned"] for i in past["items"]), past
    address = core.config()["plex_url"]
    core.save_config({"plex_url": "http://127.0.0.1:1"})
    history.forget()
    foryou.forget()
    kept = history.listing()
    assert kept["error"] and {i["title"] for i in past["items"]} <= {i["title"] for i in kept["items"]}, kept
    core.save_config({"plex_url": address})
    history.forget()
    foryou.forget()

    # derniers ajouts de Plex : le plus récent d'abord, sans doublon de série
    fresh = history.recent()
    stamps = [m["added"] for m in fresh["movies"]]
    assert fresh["movies"] and stamps == sorted(stamps, reverse=True) and all(m["owned"] for m in fresh["movies"]), fresh
    assert len({s["title"] for s in fresh["shows"]}) == len(fresh["shows"]), fresh

    # cache : réponse immédiate, mise à jour à part, vidé après une modification
    import cache
    calls = []
    build = lambda: calls.append(1) or len(calls)
    assert [cache.get("t", 60, build), cache.get("t", 60, build)] == [1, 1] and len(calls) == 1
    assert cache.get("t", 0, build) == 1          # périmé : ancienne valeur tout de suite
    for _ in range(100):
        if cache.get("t", 60, build) == 2:
            break
        time.sleep(0.02)
    assert cache.get("t", 60, build) == 2
    cache.clear()
    assert cache.get("t", 60, build) == 3

    # programme TV : familles de chaînes, thèmes, favoris et rappel
    import tv
    assert [tv.group_of(n) for n in ("Canal+", "Canal+ Sport 360", "Canal+ Docs", "beIN SPORTS 1", "Ciné+ Frisson",
                                     "Canal J", "Canal 32")] == ["canal", "sport", "docs", "bein", "cine", "", ""]
    # les chaînes de l'abonnement, sous leur nom dans XML TV Fr
    mine = {"canal": ["CANAL+ BOX OFFICE", "Canal+ Grand Ecran", "Canal+ Cinema"], "jeunesse": ["Canal+ Kids", "Gulli", "Boomerang"],
            "sport": ["Canal+ Foot", "InfosportPlus", "Eurosport 1", "La chaine l’Équipe"], "bein": ["beIN SPORTS MAX 10"],
            "docs": ["Canal+ Docs", "Arte", "RMC Découverte"], "cine": ["OCS", "Ciné+ Frisson"], "info": ["CNews", "France 24", "BFM TV"],
            "tnt": ["TF1", "France 2", "M6", "W9", "6ter", "CStar", "T18", "NOVO19", "RMC STORY", "TV5 Monde", "MELODY TV"]}
    for family, names_ in mine.items():
        for n in names_:
            assert tv.group_of(n) == family, (n, tv.group_of(n))
    when = lambda s: time.strftime("%Y%m%d%H%M%S +0000", time.gmtime(time.time() + s))
    shows = [("sp", -600, 3600, "Formule 1 : Grand Prix", "Sport automobile", ""),
             ("sp", 900, 3600, "Rugby : Top 14", "Sport", ""), ("doc", 300, 3600, "La vie des loups", "Documentaire", ""),
             ("x", 300, 3600, "Chaîne ignorée", "Sport", ""), ("sp", -9000, -8000, "Terminé", "Sport", ""),
             ("sp", 1000, 3600, "Rugby : Top 14", "Sport", "<previously-shown/>")]
    xml = ("<tv>" + "".join(f'<channel id="{i}"><display-name>{n}</display-name></channel>' for i, n in
                            (("sp", "Canal+ Sport"), ("doc", "Planète+"), ("x", "Autre")))
           + "".join(f'<programme channel="{c}" start="{when(a)}" stop="{when(b)}"><title>{t_}</title>'
                     f'<category>{k}</category>{extra}</programme>' for c, a, b, t_, k, extra in shows) + "</tv>")
    import gzip
    feed = os.path.join(core.DATA_DIR, "epg.xml.gz")
    with gzip.open(feed, "wt", encoding="utf-8") as f:
        f.write(xml)
    assert tv.stamp("20261212210000 +0100") == tv.stamp("20261212200000 +0000") == 1797105600
    core.save_config({"tv_url": "file://" + feed})
    assert tv.refresh(force=True), tv.load()
    names = lambda **q: [p["title"] for p in tv.guide(q)["items"]]
    assert names(theme="live") == ["Formule 1 : Grand Prix"]
    assert names(theme="f1") == ["Formule 1 : Grand Prix"] and "La vie des loups" in names(theme="docs")
    assert "Chaîne ignorée" not in names(theme="all") and "Terminé" not in names(theme="all")
    tv.set_favorites(words=["rugby", "Rugby", "x"])
    assert tv.favorites()["words"] == ["Rugby"] and names(theme="fav") == ["Rugby : Top 14"] * 2
    assert names(q="loups") == ["La vie des loups"]
    mails = []
    original, core.notify = core.notify, lambda cfg, title, message: mails.append(message) or True
    core.save_config({"ntfy_url": "http://exemple.invalid/x"})
    assert tv.alerts(core.config()) == 1 and "Canal+ Sport : Rugby" in mails[0], mails
    assert tv.alerts(core.config()) == 0, "un seul rappel"
    core.notify = original
    tv.set_favorites(words=[], hidden=["sp"])
    assert names(theme="f1") == []
    core.save_config({"ntfy_url": "", "tv_url": ""})

    # À venir : dates d'origine, estimation Canal+, suivi et notification
    import foryou
    import upcoming
    assert upcoming.plus_months("2026-08-31", 6) == "2027-02-28"
    upcoming.follow("tv", 555, True)
    upcoming.follow("movie", 556, True)
    plan = upcoming.overview()
    titles_of = {i["title"]: i for i in plan["soon"]}
    assert titles_of["Suite"]["next"]["season"] == 3 and titles_of["Suite"]["origin"] == "US", plan
    film = titles_of["Bientôt"]
    assert [(d["label"], d["country"]) for d in film["dates"]] == [
        ("Cinéma", "US"), ("Cinéma", "FR"), ("VOD, au plus tôt", "FR"), ("Canal+, au plus tôt", "FR")], film
    assert film["coming"]["label"] == "VOD, au plus tôt", film
    assert upcoming.dates("tv", 555)["followed"] is True
    upcoming.follow("tv", 555, False)
    assert "Suite" not in [i["title"] for i in upcoming.overview()["soon"]]
    assert upcoming.dates("tv", 555)["followed"] is False
    # fichier calendrier et notification du jour
    upcoming.follow("tv", 555, True)
    assert [e["episode"] for e in upcoming.dates("tv", 555)["episodes"]] == [1, 2]
    feed_ics = upcoming.ics()
    assert feed_ics.count("SUMMARY:Suite") == 2, feed_ics
    assert "BEGIN:VEVENT" in feed_ics and "SUMMARY:Suite : saison 3\\, épisode 1 (US)" in feed_ics, feed_ics
    # une saison sortie au-delà de la dernière regardée est signalée
    foryou.remember({}, {"555": 0}, {"555": 1})
    assert [i["reached"] for i in upcoming.overview()["soon"] if i["id"] == 555] == [1]
    upcoming.MORNING, sent, real = 0, [], core.notify
    core.notify = lambda cfg, title, message: sent.append(message) or True
    core.save_config({"ntfy_url": "http://exemple.invalid/x"})
    assert upcoming.alerts(core.config()) == 0 and not sent, sent      # premier passage : rien de neuf
    assert upcoming.alerts(core.config()) == 0                         # une seule fois par jour
    core.notify = real
    core.save_config({"ntfy_url": ""})
    upcoming.follow("tv", 555, False)

    # guide : tout ce que le fichier donne est conservé
    import io
    import tv as guide_tv
    later = lambda s: time.strftime("%Y%m%d%H%M%S +0000", time.gmtime(time.time() + s))
    rich = (f'<tv><channel id="c"><display-name>Canal+</display-name><icon src="http://x/logo.png"/></channel>'
            f'<programme channel="c" start="{later(60)}" stop="{later(3600)}"><title>Série X</title><desc>Résumé</desc>'
            '<credits><director>Ana</director><actor>Bo</actor></credits><date>2024</date><category>Série</category>'
            '<icon src="http://x/i.jpg"/><episode-num system="xmltv_ns">1.4.</episode-num></programme></tv>')
    channels, programs = guide_tv.parse(io.BytesIO(rich.encode()), time.time())
    shown = guide_tv.card(programs[0], {"channels": channels}, False, time.time())
    assert (shown["img"], shown["ep"], shown["dir"], shown["cast"], shown["logo"]) == (
        "https://x/i.jpg", "saison 2, épisode 5", ["Ana"], ["Bo"], "https://x/logo.png"), shown
    import tvmeta
    assert tvmeta.kind_of(["Série"]) == "tv" and tvmeta.kind_of(["Film : Action"]) == "movie"
    assert tvmeta.kind_of(["Magazine du cinéma"]) == "" and tvmeta.kind_of(["Téléfilm"]) == "movie"
    assert tvmeta.pick([{"title": "Autre"}, {"title": "Heat", "release_date": "1995-12-15"}], "Heat", "1995")
    assert not tvmeta.pick([{"title": "Heat", "release_date": "1972-01-01"}], "Heat", "1995")

    # fiche complète : vidéos triées, logos, acteurs, réalisateur, personnes
    import media as sheets
    fiche = sheets.title("movie", 900)
    assert [v["key"] for v in fiche["videos"]] == ["trailer", "clip", "trailer-en"], fiche["videos"]
    assert fiche["logo"].endswith("/w500/fr.png") and fiche["certificate"] == "12" and fiche["runtime"] == 125
    assert fiche["directors"][0]["name"] == "Ana" and fiche["cast"][0]["role"] == "Héros"
    assert fiche["studios"][0]["logo"].endswith("/s.png")
    offre = fiche["platforms"]
    assert [x["name"] for x in offre["included"] + offre["other"]] == ["Netflix"], offre
    assert sheets.people("Ana")["items"][0]["job"] == "Réalisation" and sheets.people("An")["items"] == []
    ana = sheets.person(2)
    assert [x["title"] for x in ana["directed"]] == ["Film"] and ana["acted"] == [] and ana["biography"] == "Bio"
    saison = sheets.season(555, 3)
    assert [e["number"] for e in saison["episodes"]] == [1, 2], saison
    assert saison["episodes"][0]["writers"] == [] and fiche["writers"] == [] and ana["written"] == []
    crew = [{"id": 1, "name": "A", "job": "Director"}, {"id": 2, "name": "B", "job": "Teleplay"}, {"id": 2, "name": "B", "job": "Story"}]
    assert [p["name"] for p in sheets.credited(crew, sheets.WRITING)] == ["B"]
    totals = sheets.over_series([{"id": 1, "name": "A", "jobs": [{"job": "Writer", "episode_count": 2}]},
                                 {"id": 2, "name": "B", "jobs": [{"job": "Story", "episode_count": 3}, {"job": "Writer", "episode_count": 4}]}], sheets.WRITING)
    assert [(p["name"], p["episodes"]) for p in totals] == [("B", 7), ("A", 2)], totals

    # catégories : filtres propres, avec ou sans limite aux abonnements
    seen_params = []
    real = core.tmdb
    core.tmdb = lambda cfg, path, **kw: (seen_params.append((path, kw)) or {"results": []}) if path.startswith("/discover/") else real(cfg, path, **kw)
    try:
        import discover as disc
        disc.discover({"cat": "animes", "type": "tv", "all": "1"})
        path, kw = seen_params[0]
        assert path == "/discover/tv" and kw["with_original_language"] == "ja" and "with_watch_providers" not in kw, kw
        del seen_params[:]
        disc.discover({"cat": "enfants", "type": "movie", "all": "0"})
        assert seen_params[0][1]["certification.lte"] == "10" and "with_watch_providers" in seen_params[0][1]
        for lang, expected in ((None, "ko"), ("ja", "ja"), ("xx", "ko")):
            del seen_params[:]
            disc.discover({"cat": "dramas", "type": "tv", "all": "1", **({"lang": lang} if lang else {})})
            assert seen_params[0][1]["with_original_language"] == expected, seen_params
    finally:
        core.tmdb = real

    # ma liste et annonces
    import wish
    assert wish.toggle({"type": "movie", "id": 101, "title": "Film voulu", "on": True, "poster": "javascript:x"})["on"]
    assert wish.has("movie", 101) and wish.store()["items"][0]["poster"] == ""
    assert wish.listing()["items"][0]["title"] == "Film voulu"
    sent = []
    real_notify, real_offers, real_air = core.notify, disc.offers, guide_tv.airings
    core.notify = lambda cfg, title, text: sent.append((title, text)) or True
    disc.offers = lambda cfg, kind, i: {"included": [], "free": [], "other": []}
    guide_tv.airings = lambda title, limit=12: [{"start": time.time() + 3600, "channel": "Canal+"}]
    try:
        cfg = {**core.config(), "ntfy_url": "http://x", "gem_alerts": False, "weekly_report": False}
        noon = datetime.datetime.now().replace(hour=12)
        wish.alerts(cfg, noon)
        wish.alerts(cfg, noon)
        assert [t for t, _ in sent] == ["Ta liste à la télé"], sent
        wish._offers.clear()
        disc.offers = lambda cfg, kind, i: {"included": ["Netflix"], "free": [], "other": []}
        wish.alerts(cfg, noon + datetime.timedelta(1))
        assert any(t == "Ta liste est arrivée" for t, _ in sent), sent
        del sent[:]
        wish.weekly(cfg)
        assert sent and "Film voulu" in sent[0][1], sent
        wish.gems(cfg, wish.store(), True)
    finally:
        core.notify, disc.offers, guide_tv.airings = real_notify, real_offers, real_air
    wish.toggle({"type": "movie", "id": 101, "on": False})
    assert not wish.has("movie", 101)

    # ce soir, reprendre, télécommande
    import evening
    night = evening.suggest({"who": "kids", "max": "105"})
    assert set(night) == {"tv", "abos", "server", "errors"} and all(c["owned"] for c in night["server"]), night
    assert not evening.for_children({"categories": ["Film d'animation"], "age": "-16"}, "cine")
    assert evening.for_children({"categories": ["Film d'animation"]}, "cine")
    real_call = core.Plex.call
    core.Plex.call = lambda self, path, method="GET", **kw: (
        {"Metadata": [{"ratingKey": 9, "type": "episode", "grandparentTitle": "Série", "title": "Ép", "parentIndex": 2,
                       "index": 3, "duration": 3000000, "viewOffset": 600000, "thumb": "/library/metadata/9/thumb/1"}]}
        if path == "/library/onDeck" else {"Server": []} if path == "/clients" else real_call(self, path, method, **kw))
    try:
        first = evening.deck()["items"][0]
        assert first["sub"] == "S2 E3, 40 min restantes" and first["progress"] == 0.2, first
        try:
            evening.play("9", "inconnu")
        except RuntimeError as e:
            assert "lecteur" in str(e)
        else:
            raise AssertionError("lecteur inconnu accepté")
    finally:
        core.Plex.call = real_call

    # serveur : files d'attente, disque plein, sauvegarde
    import household
    day = datetime.date.today()
    assert household.days_left([[str(day - datetime.timedelta(10)), 200]], 100) == 10
    assert household.days_left([[str(day - datetime.timedelta(3)), 200]], 100) is None
    assert household.days_left([[str(day - datetime.timedelta(10)), 50]], 100) is None
    real_request, real_arr = core.request, core.arr_client
    core.request = lambda *a, **k: {"data": [{"name": "Film", "bytesTotal": 100, "bytesLoaded": 50, "eta": 3700}]}
    core.arr_client = lambda app: type("A", (), {"call": lambda self, *a, **k: {"records": [
        {"title": "Ep", "size": 10, "sizeleft": 1, "status": "downloading"}]}})()
    before = core.config()
    try:
        core.save_config({"jd_url": "http://jd:3128"})
        found = household.downloads()
        assert [i["from"] for i in found["items"]][-1] == "JDownloader" and found["items"][-1]["note"] == "reste 1:01", found
    finally:
        core.request, core.arr_client = real_request, real_arr
    import connections
    got = {t["id"]: t for t in connections.check()}
    assert set(got) == set(connections.NAMES) and got["youtube"]["ok"] is None, got
    old_key, old_request = core.config()["youtube_key"], core.request
    def refuse(*a, **k):
        raise RuntimeError("refus de SECRETKEY123")
    core.save_config({"youtube_key": "SECRETKEY123"})
    core.request = refuse
    try:
        (yt,) = connections.check("youtube")
        assert yt["ok"] is False and "SECRETKEY123" not in yt["info"], yt
    finally:
        core.request = old_request
        core.save_config({"youtube_key": old_key})
    import quiz
    import quiz_match
    for typed, title in (("roi loin", "Le Roi lion"), ("harry potter", "Harry Potter à l'école des sorciers"), ("amelie poulin",
                         "Le Fabuleux Destin d'Amélie Poulain"), ("game of thrones", "Le Trône de fer"), ("spiderman", "Spider-Man"),
                         ("3 freres", "Les Trois Frères"), ("la grenade", "La Grenade (Clara Luciani)"), ("shrek", "Shrek 2")):
        assert quiz_match.matches(typed, [title]), (typed, title)
    for typed, title in (("le roi", "Le Roi lion"), ("taxi 3", "Taxi 2"), ("la planete", "La Planète des singes"), ("", "Cars"),
                         ("harry", "Harry Potter à l'école des sorciers"), ("avatar", "Aladdin"), ("star", "Star Wars")):
        assert not quiz_match.matches(typed, [title]), (typed, title)
    for rows in (quiz.FILMS, quiz.SERIES, quiz.SHOWS):
        assert len({r[0] for r in rows}) == len(rows) == len({r[1] for r in rows})
    old_tmdb_key = core.config()["tmdb_key"]
    core.save_config({"tmdb_key": ""})
    try:
        got = quiz.build("rebus", 10, True)["questions"]
        adults = {r[1] for r in quiz.FILMS + quiz.SERIES if not r[2]}
        assert len(got) == 10 and all(len(set(x["choices"])) == 4 and x["choices"][x["answer"]] == x["title"]
                                      and x["title"] not in adults for x in got), got
        assert quiz.build("tv", 5)["questions"][0]["emoji"]
        assert quiz.masked("Harry découvre qu'il est sorcier. Harry Potter part.", "Harry Potter").count("…") == 3
    finally:
        core.save_config({"tmdb_key": old_tmdb_key})
    import music
    def fake_tmdb(cfg, path, **params):
        if "discover" in path:
            kind, page = path.rsplit("/", 1)[1], params["page"]
            return {"results": [{"id": page * 10 + i, "title": f"Œuvre {kind} {page}-{i}", "overview": "Une longue histoire. " * 8,
                                 "backdrop_path": "/b.jpg", "poster_path": "/p.jpg",
                                 "release_date": f"{1980 + i + page % 20}-05-01", "original_title": f"Original {kind} {page}-{i}"} for i in range(8)]}
        if path.endswith("/images"):
            return {"backdrops": [{"file_path": "/s.jpg"}], "posters": [{"file_path": "/nu.jpg"}]}
        if path.endswith("/videos"):
            return {"results": [{"site": "YouTube", "type": "Trailer", "key": "abc", "iso_639_1": "fr"},
                                {"site": "YouTube", "type": "Clip", "key": "def", "iso_639_1": "en"},
                                {"site": "Vimeo", "type": "Clip", "key": "non"}]}
        if path.endswith("/credits"):
            who = path.split("/")[2]
            return {"cast": [{"name": f"{n} {who}"} for n in ("A", "B", "C")]}
        return {"results": []}
    real_tmdb, real_apple, old_tmdb_key = core.tmdb, music.apple, core.config()["tmdb_key"]
    core.tmdb = fake_tmdb
    music.apple = lambda path, **p: {"results": [{"previewUrl": "https://audio-ssl.itunes.apple.com/a.m4a", "trackName": "Theme",
        "artistName": "John Williams Hans Zimmer Klaus Badelt James Horner Silvestri Conti Schifrin Shore Parker Tiersen Morricone Mancini Faltermeyer Djawadi Dixon Rembrandts Krull Elfman"}]}
    import quiz_extra
    everyone = " ".join([s[1] for s in quiz_extra.SONGS] + [g[3] for g in quiz_extra.GAMES if g[3]])
    films_apple = music.apple
    def fake_apple(path, **p):
        song = next((s for s in quiz_extra.SONGS if p["term"] == f"{s[1]} {s[0]}"), None)
        if song:
            return {"results": [{"previewUrl": "https://audio-ssl.itunes.apple.com/s.m4a", "trackName": song[0], "artistName": song[1]}]}
        if any(p["term"] == g[4] for g in quiz_extra.GAMES):
            return {"results": [{"previewUrl": "https://audio-ssl.itunes.apple.com/g.m4a", "trackName": "Theme", "artistName": everyone}]}
        return films_apple(path, **p)
    music.apple = fake_apple
    quiz_extra._steam.update({g[1]: {"screenshots": [{"path_full": "https://cdn.example/s.jpg"}], "metacritic": {"score": 90}}
                              for g in quiz_extra.GAMES if g[1]})
    import quiz_more
    real_plex = quiz_more.plex_items
    quiz_more.plex_items = lambda: [{"ratingKey": str(i), "title": f"Film maison {i}", "year": 2000 + i, "art": f"/library/metadata/{i}/art",
                                     "thumb": f"/library/metadata/{i}/thumb", "summary": "Une aventure étonnante qui dure longtemps. " * 3,
                                     "Genre": [{"tag": "Animation"}]} for i in range(20)]
    core.save_config({"tmdb_key": "clef-de-test"})
    types = {"tv": {"rebus"}, "songs": {"music"}, "brain": {"puzzle"}, "plex": {"image", "story"}}
    titled = lambda x: not x.get("ask") and x["type"] != "intrus"
    try:
        for mode in (m for m in quiz.MODES if m not in ("kids", "custom")):      # testés à part
            got = quiz.build(mode, 6)["questions"]
            assert len(got) == 6 and (mode in ("mix", "games") or {x["type"] for x in got} <= types.get(mode, {mode})), (mode, got)
            assert mode != "games" or {x["kind"] for x in got} == {"game"}, got
            assert all(x["choices"][x["answer"]] == x["title"] and len(set(x["choices"])) == 4 for x in got if not x.get("ask")), got
        for level, size in (("easy", 3), ("normal", 4), ("hard", 6)):
            for mode in (m for m in quiz.MODES if m not in ("kids", "custom")):
                got = quiz.build(mode, 6, level=level)["questions"]
                assert len(got) == 6 and all(len(set(x["choices"])) == size == len(x["choices"]) for x in got if titled(x)), (level, mode, got)
        q = quiz.build("year", 3, level="normal")["questions"][0]
        assert q["min"] <= q["answer"] <= q["max"] and quiz.right(q, q["answer"] + 1) and not quiz.right(q, q["answer"] + 2), q
        q = quiz.build("order", 3)["questions"][0]
        years = [int(q["title"].split(" puis ")[i].rsplit("(", 1)[1][:4]) for i in range(3)]
        assert years == sorted(years) and quiz.right(q, q["answer"]) and not quiz.right(q, q["answer"][::-1]), q
        # les questions déjà vues passent après les autres, les signalées ne reviennent jamais
        core._save("quiz_seen.json", {})
        pool = len([r for r in quiz.SHOWS])
        first = {x["title"] for x in quiz.build("tv", 8)["questions"]}
        second = {x["title"] for x in quiz.build("tv", pool - 8)["questions"]}
        assert not first & second, first & second
        key = quiz.build("tv", 3)["questions"][0]["key"]
        quiz.report(key)
        assert key not in {x["key"] for x in quiz.build("tv", 60)["questions"]}
        core._save("quiz_hidden.json", [])
        # époques : les listes écrites à la main ont toutes leur année, et seules les bonnes sortent
        import quiz_more, quiz_extra, quiz_years
        listed = ([r[1] for r in quiz.FILMS + quiz.SERIES + quiz.SHOWS] + [r[0] for r in quiz.TUNES + quiz_extra.SONGS + quiz_extra.GAMES]
                  + [r[1] for r in quiz_more.CHARADES + quiz_more.DISGUISED])
        assert not {t for t in listed if t not in quiz_years.YEARS}
        for eras in (["1980"], "1990,2000", ["old"]):
            got = quiz.build("rebus,brain,songs", 6, decades=eras)["questions"]
            wanted = quiz_years.parse(eras)
            assert got and all(quiz_years.fits(quiz_years.year_of(x["title"]), wanted) for x in got), (eras, got)
        asked, plain = [], core.tmdb
        core.tmdb = lambda cfg, path, **p: (asked.append(p) if "discover" in path else None) or plain(cfg, path, **p)
        quiz.build("year", 4, decades=["1990"])
        core.tmdb = plain
        assert {p.get("primary_release_date.gte") or p.get("first_air_date.gte") for p in asked} == {"1990-01-01"}, asked
        assert {p.get("primary_release_date.lte") or p.get("first_air_date.lte") for p in asked} == {"1999-12-31"}, asked
        # pays et univers : listes à la main d'un côté, critères TMDB de l'autre
        for worlds in ("pixar", "disney", "ghibli", "manga", "cult", "cartoon"):
            got = quiz.build("rebus", 5, worlds=worlds)["questions"]
            assert len(got) == 5 and all(quiz_years.matches(c, worlds=[worlds]) for x in got for c in x["choices"]), (worlds, got)
        got = quiz.build("rebus", 8, countries=["JP"])["questions"]
        assert all(quiz_years.matches(x["title"], countries=["JP"]) for x in got) and len(got) == 8, got
        try:
            quiz.build("songs,games", 5, worlds=["pixar"])
            raise AssertionError("aucune chanson chez Pixar")
        except RuntimeError as e:
            assert "filtres" in str(e), e
        asked, plain = [], core.tmdb
        core.tmdb = lambda cfg, path, **p: (asked.append((path.rsplit("/", 1)[1], p)) if "discover" in path else None) or plain(cfg, path, **p)
        quiz.build("story", 4, worlds=["pixar"], countries=["US", "FR"])
        assert asked and {(k, p["with_companies"], p["with_origin_country"]) for k, p in asked} == {("movie", "3", "US|FR")}, asked
        asked.clear()
        try:
            quiz.build("story", 4, worlds=["manga"], countries=["FR"])
        except RuntimeError:
            pass
        assert not asked, "un manga ne vient pas de France"
        core.tmdb = plain
        assert quiz_more.plex_fits({"year": 2001, "studio": "Studio Ghibli", "Country": [{"tag": "Japan"}]}, countries=["JP"], worlds=["ghibli"])
        assert not quiz_more.plex_fits({"year": 2001, "Country": [{"tag": "France"}]}, countries=["JP"])
        assert quiz_years.parse("tout,1980,1980") == ["1980"] and not quiz_years.parse(list(quiz_years.ERAS))
        core._save("quiz_seen.json", {})
        got = quiz.build("mix", 12, final=True, players=2)["questions"]
        assert [bool(x.get("double")) for x in got] == [False] * 8 + [True] * 4, got
        got = quiz.build("mix", 30, free=True)["questions"]
        for x in got:
            assert bool(x.get("free")) == titled(x), x
            assert not x.get("free") or quiz_match.matches(x["title"].lower(), x["accept"]) and x["hint"], x
        got = quiz.build("rebus", 10, level="progressive", players=2)["questions"]
        assert [x["level"] for x in got] == ["easy"] * 4 + ["normal"] * 4 + ["hard"] * 2, got
        assert len({x["title"] for x in got}) == 10 and len(got[-1]["choices"]) == 6
        import ratings
        old = core.config()["omdb_key"]
        core.save_config({"omdb_key": "cle"})
        core._save("ratings.json", {"movie:5": {"meta": "74", "t": 0}})
        real_of, ratings.of = ratings.of, lambda *a: None
        try:
            listed = ratings.attach({"movies": [{"type": "movie", "id": 5, "title": "A"}, {"type": "movie", "id": 6, "title": "B"}]})
            assert [m.get("meta") for m in listed["movies"]] == ["74", None], listed
        finally:
            ratings.of = real_of
            core.save_config({"omdb_key": old})
        clips = quiz.build("video", 3)["questions"][0]["videos"]
        assert [(v["key"], v["start"]) for v in clips] == [("def", 3), ("abc", 20)], clips
    finally:
        core.tmdb, music.apple, quiz_more.plex_items = real_tmdb, real_apple, real_plex
        core.save_config({"tmdb_key": old_tmdb_key})
    # quiz à plusieurs : la réponse reste cachée tant qu'elle n'est pas révélée
    import room
    game = room.create({"mode": "tv", "each": 3, "level": "easy"})
    code = game["code"]
    for bad in ({"code": "0000", "name": "Zoé"}, {"code": code, "name": "  "}):
        try:
            room.join(bad)
            raise AssertionError(bad)
        except RuntimeError:
            pass
    zoe, leo = room.join({"code": code, "name": "Zoé"}), room.join({"code": code, "name": "Léo"})
    assert room.advance({"code": code, "phase": "lobby", "n": 0})["phase"] == "question"
    shown = room.screen(code)["question"]
    seen = room.view(code, zoe["token"])
    assert not {"answer", "title"} & (set(shown) | set(seen) | set(seen["question"])), (shown, seen)
    good = room.rooms[code]["questions"][0]["answer"]
    room.answer({**zoe, "code": code, "n": 0, "choice": good})
    assert room.screen(code)["phase"] == "question"
    room.answer({**leo, "code": code, "n": 0, "choice": (good + 1) % 3})
    done = room.screen(code)
    assert done["phase"] == "reveal" and done["players"][0]["name"] == "Zoé" and done["players"][0]["score"] > 100, done
    assert done["players"][1]["score"] == 0 and sum(done["counts"]) == 2
    assert room.advance({"code": code, "phase": "question", "n": 0})["phase"] == "reveal", "demande en retard"
    for n in range(3):
        phase = room.advance({"code": code, "phase": "reveal", "n": n})["phase"]
        if phase == "question":
            room.advance({"code": code, "phase": "question", "n": n + 1})
    assert phase == "end" and room.view(code, leo["token"])["rank"] == 2
    room.close(code)
    # sans propositions : l'adulte écrit, l'enfant choisit ; une réponse refusée peut être repêchée
    code = room.create({"mode": "tv", "each": 3, "level": "normal", "free": True, "teams": True})["code"]
    assert room.peek(code)["teams"]
    papa, lou = room.join({"code": code, "name": "Papa"}), room.join({"code": code, "name": "Lou", "junior": True})
    room.advance({"code": code, "phase": "lobby", "n": 0})
    q = room.rooms[code]["questions"][0]
    mine, hers = room.view(code, papa["token"])["question"], room.view(code, lou["token"])["question"]
    assert mine["free"] and "choices" not in mine and len(hers["choices"]) == 4 and "choices" not in room.screen(code)["question"]
    assert len(room.view(code, lou["token"])["hidden"]) == 1
    room.joker({**papa, "code": code, "n": 0, "joker": "half"})
    assert room.view(code, papa["token"])["question"]["hint"] == q["hint"]
    room.answer({**papa, "code": code, "n": 0, "choice": 1})                                    # un numéro n'est pas un titre
    room.answer({**papa, "code": code, "n": 0, "choice": "n'importe quoi"})
    room.answer({**lou, "code": code, "n": 0, "choice": q["answer"]})
    done = room.screen(code)
    rows = {p["name"]: p for p in done["players"]}
    assert done["phase"] == "reveal" and rows["Papa"]["typed"] == "n'importe quoi" and not rows["Papa"]["win"] and rows["Lou"]["win"]
    rows = {p["name"]: p for p in room.accept({"code": code, "n": 0, "name": "Papa"})["players"]}
    again = {p["name"]: p for p in room.accept({"code": code, "n": 0, "name": "Papa"})["players"]}
    assert rows["Papa"]["win"] and rows["Papa"]["score"] >= 100 and again["Papa"]["score"] == rows["Papa"]["score"], (rows, again)
    assert [t["players"] for t in done["teams"]] == [1, 1]
    room.close(code)
    # au choix : écrire rapporte le double, afficher les propositions donne les points simples
    code = room.create({"mode": "tv", "each": 3, "level": "normal", "answers": "both"})["code"]
    ana, bob = room.join({"code": code, "name": "Ana"}), room.join({"code": code, "name": "Bob"})
    room.advance({"code": code, "phase": "lobby", "n": 0})
    q = room.rooms[code]["questions"][0]
    screen = room.screen(code)["question"]
    assert screen["free"] and screen["both"] and "choices" not in screen
    assert room.view(code, ana["token"])["question"]["both"] and "choices" not in room.view(code, bob["token"])["question"]
    room.listing({**bob, "code": code, "n": 0})
    seen = room.view(code, bob["token"])["question"]
    assert len(seen["choices"]) == 4 and not seen.get("free") and not {"answer", "title", "accept"} & set(seen), seen
    room.answer({**bob, "code": code, "n": 0, "choice": q["title"]})            # après les propositions, plus d'écriture
    assert room.screen(code)["phase"] == "question"
    room.answer({**ana, "code": code, "n": 0, "choice": q["title"]})
    room.answer({**bob, "code": code, "n": 0, "choice": q["answer"]})
    rows = {p["name"]: p for p in room.screen(code)["players"]}
    assert rows["Ana"]["score"] > 200 >= rows["Bob"]["score"] > 100, rows
    assert room.view(code, bob["token"])["answer"] == q["answer"]
    room.close(code)
    # profils : les points restent d'une partie à l'autre, et le classement se corrige
    import quiz_scores
    core._save("quiz_players.json", {})
    for round_ in range(2):
        game = room.create({"mode": "tv", "each": 3, "level": "normal"})["code"]
        a, b = room.join({"code": game, "name": "Ana"}), room.join({"code": game, "name": "bob " if round_ else "Bob"})
        assert room.view(game, a["token"])["profile"] is None or round_
        room.advance({"code": game, "phase": "lobby", "n": 0})
        for n in range(3):
            room.answer({**a, "code": game, "n": n, "choice": room.rooms[game]["questions"][n]["answer"]})
            room.answer({**b, "code": game, "n": n, "choice": (room.rooms[game]["questions"][n]["answer"] + 1) % 4})
            phase = room.advance({"code": game, "phase": "reveal", "n": n})["phase"]
        assert phase == "end"
        assert room.screen(game)["general"][0]["name"] == "Ana" and room.view(game, b["token"])["profile"]["games"] == round_ + 1
        assert "Ana" in room.peek(room.create({"mode": "tv", "each": 3, "level": "normal"})["code"])["known"]
    ana, bob = quiz_scores.ranking()
    assert (ana["games"], ana["wins"], ana["rate"], ana["rank"], ana["month"]) == (2, 2, 100, 1, ana["points"]), ana
    assert (bob["games"], bob["wins"], bob["points"], bob["rank"]) == (2, 0, 0, 2), bob
    total = ana["points"]
    merged = quiz_scores.edit({"action": "rename", "name": "bob", "to": "ana"})["players"]
    assert len(merged) == 1 and (merged[0]["games"], merged[0]["points"]) == (4, total), merged
    assert not quiz_scores.edit({"action": "delete", "name": "Ana"})["players"]
    for bad in ({"action": "delete", "name": "Ana"}, {"action": "rename", "name": "x", "to": ""}):
        try:
            quiz_scores.edit(bad)
            raise AssertionError(bad)
        except RuntimeError:
            pass
    assert "quiz_players.json" in __import__("household").FILES
    room.rooms.clear()
    # buzzer et vol de points
    code = room.create({"mode": "tv", "each": 3, "level": "normal", "buzzer": True})["code"]
    a, b = room.join({"code": code, "name": "A"}), room.join({"code": code, "name": "B"})
    room.advance({"code": code, "phase": "lobby", "n": 0})
    good = room.rooms[code]["questions"][0]["answer"]
    room.answer({**a, "code": code, "n": 0, "choice": good})                                    # sans avoir buzzé
    assert room.screen(code)["phase"] == "question"
    room.buzz({**a, "code": code, "n": 0})
    room.buzz({**b, "code": code, "n": 0})
    assert room.view(code, a["token"])["mine"] and room.screen(code)["buzz"] == "A"
    room.answer({**a, "code": code, "n": 0, "choice": (good + 1) % 4})
    assert room.screen(code)["phase"] == "question" and room.view(code, a["token"])["locked"]
    room.joker({**b, "code": code, "n": 0, "joker": "steal"})
    room.buzz({**b, "code": code, "n": 0})
    room.answer({**b, "code": code, "n": 0, "choice": good})
    done = room.screen(code)
    assert done["phase"] == "reveal" and done["players"][0]["name"] == "B" and done["players"][0]["score"] == 200, done
    room.close(code)
    # porte Internet : la page des joueurs, et aucune route de l'application
    import server
    old_env = {k: os.environ.get(k) for k in ("PUBLIC_URL", "TUNNEL_METRICS")}
    os.environ["PUBLIC_URL"] = "https://quiz.exemple.fr/"
    door = server.ThreadingHTTPServer(("127.0.0.1", 0), server.PlayHandler)
    threading.Thread(target=door.serve_forever, daemon=True).start()
    door_url = f"http://127.0.0.1:{door.server_address[1]}"
    def knock(route, body=None, **more):
        req = urllib.request.Request(door_url + route, data=None if body is None else json.dumps(body).encode(),
                                     headers={"X-Requested-With": "plexnettoyeur", **more})
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.status, resp.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()
    try:
        party = room.create({"mode": "tv", "each": 3, "level": "normal"})
        code = party["code"]
        assert len(code) == 6 and party["public"] == "https://quiz.exemple.fr", party
        assert knock("/")[0] == knock("/jouer?code=" + code)[0] == knock("/play.js")[0] == 200
        joined = json.loads(knock("/api/play/join", {"code": code, "name": "Loin", "remote": True})[1])
        polled = json.loads(knock(f"/api/play/state?code={code}&token={joined['token']}")[1])
        assert polled["phase"] == "lobby"
        room.advance({"code": code, "phase": "lobby", "n": 0})
        room.rooms[code]["questions"][0]["image"] = "/api/image?w=780&h=440&p=/library/metadata/1/art"
        polled = json.loads(knock(f"/api/play/state?code={code}&token={joined['token']}")[1])
        assert polled["media"]["image"].startswith("/api/play/media?") and "library" not in polled["media"]["image"], polled
        assert room.picture(code, joined["token"], "image") == ("/library/metadata/1/art", 780, 440)
        assert room.picture(code, joined["token"], "poster") is None
        for route in ("/index.html", "/app.js", "/api/session", "/api/scan", "/api/config", "/api/image?p=/library/metadata/1/art",
                     "/api/room?code=" + code, "/api/play/media?code=0&token=x&what=image"):
            assert knock(route)[0] != 200, route
        for route in ("/api/login", "/api/setup", "/api/room", "/api/room/kick", "/api/quiz/check", "/api/delete"):
            assert knock(route, {})[0] == 404, route
        assert knock("/api/play/join", {"code": code, "name": "x" * 5000})[0] == 404
        assert knock("/api/play/peek?code=" + code, Cookie="pn_session=faux")[0] == 200
        room.close(code)
        party = room.create({"mode": "tv", "each": 3, "level": "normal"})
        a = room.join({"code": party["code"], "name": "A"})
        assert not room.kick({"code": party["code"], "name": "A"})["players"] and a
        room.close(party["code"])
        # l'hôte doit savoir pourquoi le jeu à distance ne marche pas
        import tunnel
        os.environ.pop("PUBLIC_URL")
        os.environ.pop("TUNNEL_METRICS", None)
        assert "non installé" in tunnel.status()[1]
        for silent in ("http://127.0.0.1:1", door_url):     # personne, puis un service qui n'est pas un tunnel
            os.environ["TUNNEL_METRICS"] = silent
            assert tunnel.status() == ("", tunnel.status()[1]) and "Tunnel" in tunnel.status()[1]
        # ---------- le Studio par la porte Internet ----------
        def studio(route, body=None, cookie=""):
            req = urllib.request.Request(door_url + route, data=None if body is None else json.dumps(body).encode(),
                                         headers={"X-Requested-With": "plexnettoyeur", "Cookie": cookie})
            try:
                with urllib.request.urlopen(req, timeout=10) as resp:
                    return resp.status, json.loads(resp.read()), resp.headers.get("Set-Cookie", "").split(";")[0]
            except urllib.error.HTTPError as e:
                return e.code, json.loads(e.read()), ""
        server._studio_fails.clear()
        core.save_config({"studio_code": ""})
        assert studio("/api/studio/session")[1] == {"enabled": False, "logged": False}
        assert studio("/api/studio/login", {"code": ""})[0] == 401, "sans code choisi, le Studio est fermé"
        core.save_config({"studio_code": "soiree-quiz"})
        assert knock("/")[1].count(b"studio.js") == 1 and knock("/studio")[0] == knock("/studio.js")[0] == knock("/qr.js")[0] == 200
        assert studio("/api/studio/room", {"modes": ["tv"]})[0] == 401
        assert studio("/api/studio/room?code=1", cookie="pn_studio=faux")[0] == 401
        assert studio("/api/studio/login", {"code": "nouveau1"})[0] == 401, "le mot de passe de l'application n'ouvre pas le Studio"
        ok, _, cookie = studio("/api/studio/login", {"code": "soiree-quiz"})
        assert ok == 200 and cookie.startswith("pn_studio=")
        assert knock("/api/state", Cookie=cookie)[0] == 404, "le Studio n'ouvre rien d'autre"
        mine = studio("/api/studio/room", {"modes": ["tv", "brain"], "each": 4, "level": "normal", "reveal": 5, "seconds": -1}, cookie)[1]
        assert studio("/api/studio/again", {"code": mine["code"]})[0] == 401, "la revanche demande le code"
        assert "code" in mine, mine
        code = mine["code"]
        assert mine["total"] == 4 and mine["auto"] == 5 and room.rooms[code]["timer"], "l'automatique impose un chrono"
        assert {q["key"].split(":")[0] for q in room.rooms[code]["questions"]} - {"tv"}, "les deux thèmes sont mélangés"
        assert "tv" in {q["key"].split(":")[0] for q in room.rooms[code]["questions"]}
        assert studio("/api/studio/session", cookie=cookie)[1]["settings"]["modes"] == ["tv", "brain"]
        other = room.create({"mode": "tv", "each": 3, "level": "normal"})["code"]
        assert studio("/api/studio/room?code=" + other, cookie=cookie)[0] == 500, "la partie de l'application reste à elle"
        assert studio("/api/studio/close", {"code": other}, cookie)[0] == 500 and other in room.rooms
        papa = room.join({"code": code, "name": "Papa"})
        step = lambda action, **more: studio("/api/studio/" + action, {"code": code, **more}, cookie)[1]
        assert step("next", phase="lobby", n=0)["phase"] == "question"
        assert step("pause", paused=True)["paused"]
        held = room.rooms[code]["started"]
        room.answer({**papa, "code": code, "n": 0, "choice": 0})
        assert not room.rooms[code]["players"][papa["token"]]["pick"], "en pause, les réponses attendent"
        room.rooms[code]["paused"] -= 100                       # une longue pause ne mange pas le temps
        assert not step("pause", paused=False)["paused"] and room.rooms[code]["started"] - held >= 100
        room.answer({**papa, "code": code, "n": 0, "choice": 0})
        assert room.view(code, papa["token"])["next_in"] == 5
        room.rooms[code]["revealed"] -= 6
        assert room.view(code, papa["token"])["n"] == 1, "la question suivante arrive seule"
        room.rooms[code]["questions"][1]["image"] = "/api/image?w=780&h=440&p=/library/metadata/2/art"
        shown = studio("/api/studio/room?code=" + code, cookie=cookie)[1]["question"]["image"]
        assert shown.startswith("/api/studio/media?") and "library" not in shown
        assert room.studio_picture(code, "image")[0] == "/library/metadata/2/art" and room.studio_picture(code, "poster") is None
        assert knock(shown)[0] == 401
        core.save_config({"studio_code": "autre-code-1"})
        assert studio("/api/studio/room?code=" + code, cookie=cookie)[0] == 401, "changer de code ferme les sessions"
        for _ in range(10):
            server._studio_fails.append(time.time())
        assert studio("/api/studio/login", {"code": "autre-code-1"})[0] == 429
        server._studio_fails.clear()
        room.close(code), room.close(other)
        # à la maison, l'administrateur organise sans code ; par Internet, sa session ne vaut rien
        core.save_config({"studio_code": ""})
        before_auth = server.auth()
        server.set_password("maison-secret")        # remis comme avant ensuite
        boss = f"pn_session={server.session()}"
        assert studio("/api/studio/session", cookie=boss)[1] == {"enabled": False, "logged": False}
        assert studio("/api/studio/room", {"modes": ["tv"]}, boss)[0] == 401
        assert knock("/api/studio/code", {"code": "nouveau-code"}, Cookie=boss)[0] == 404
        lan = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        threading.Thread(target=lan.serve_forever, daemon=True).start()
        public_url, door_url = door_url, f"http://127.0.0.1:{lan.server_address[1]}"      # studio() vise la porte de la maison
        try:
            seen = studio("/api/studio/session", cookie=boss)[1]
            assert seen["admin"] and seen["logged"] and not seen["enabled"], seen
            assert studio("/api/studio/code", {"code": "court"}, boss)[0] == 400
            assert studio("/api/studio/code", {"code": "nouveau-code"})[0] == 403, "sans session : refusé"
            assert studio("/api/studio/code", {"code": "nouveau-code"}, boss)[0] == 200
            made = studio("/api/studio/room", {"modes": ["tv"], "each": 3, "level": "normal"}, boss)[1]
            assert made["phase"] == "lobby", made
            room.close(made["code"])
        finally:
            door_url = public_url
            lan.shutdown()
            lan.server_close()
        assert studio("/api/studio/login", {"code": "nouveau-code"})[0] == 200
        core._save("auth.json", before_auth)
        # ---------- le relais Cloudflare (l'API est imitée) ----------
        import relay
        os.environ["PUBLIC_URL"] = "https://quiz.exemple.fr"
        sent, real = [], relay._call
        def cloud(token, method, path, data=None, kind="application/json"):
            sent.append((method, path, data, kind))
            return [{"id": "compte"}] if path == "/accounts" else {"subdomain": "famille"} if path.endswith("/workers/subdomain") else {}
        relay._call = cloud
        try:
            core.save_config({"cf_token": "jeton-secret-123"})
            assert relay.publish() == "https://cinemaison.famille.workers.dev"
            assert [m for m, *_ in sent] == ["GET", "GET", "PUT", "POST"]
            body_, kind_ = sent[2][2].decode(), sent[2][3]
            assert '"text": "https://quiz.exemple.fr"' in body_ and "application/javascript+module" in body_
            assert kind_.split("boundary=")[1] in body_ and body_.endswith("--\r\n")
            assert relay.address("https://quiz.exemple.fr") == "https://cinemaison.famille.workers.dev"
            assert relay.address("https://autre.trycloudflare.com") == "", "relais en retard : on garde l'adresse directe"
            party = room.create({"mode": "tv", "each": 3, "level": "normal"})
            assert party["public"] == "https://cinemaison.famille.workers.dev"
            room.close(party["code"])
        finally:
            relay._call = real
            core.save_config({"cf_token": "", "studio_code": ""})
    finally:
        door.shutdown()
        door.server_close()
        for k, v in old_env.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
    saved = household.backup()
    assert "auth.json" not in saved["files"] and "config.json" in saved["files"]
    saved["files"]["config.json"]["live"] = True
    saved["files"]["config.json"]["max_delete"] = "beaucoup"
    saved["files"]["auth.json"] = {"hash": "x"}
    keep = core._load("auth.json", {})
    household.restore(json.loads(json.dumps(saved)))
    assert core.config()["live"] is False and isinstance(core.config()["max_delete"], int)
    assert core._load("auth.json", {}) == keep
    try:
        household.restore({"files": {}})
    except RuntimeError:
        pass
    else:
        raise AssertionError("sauvegarde invalide acceptée")
    core._save("config.json", before)

    # profils enfants : âge, codes et demandes
    import kids
    assert [kids.rating_age(x) for x in ("fr/10", "-12", "PG-13", "TV-Y", "U", "", "NR")] == [10, 12, 13, 0, 0, None, None]
    assert kids.allowed("", True, 6) and not kids.allowed("", False, 17) and not kids.allowed("fr/12", True, 10)
    made = kids.add({"name": "Zoé", "age": 8, "code": "zoezoe1"}, lambda code: False)
    assert made["profiles"][0]["code"] == kids.MASK
    for bad in ({"name": "A", "age": 8, "code": "123"}, {"name": "B", "age": 8, "code": "zoezoe1"}, {"name": "", "age": 8, "code": "abcdef9"}):
        try:
            kids.add(bad, lambda code: False)
        except RuntimeError:
            pass
        else:
            raise AssertionError("profil invalide accepté")
    zoe = kids.by_code("zoezoe1")["id"]
    try:
        kids.ask(zoe, {"type": "movie", "id": 999999})
    except RuntimeError:
        pass
    else:
        raise AssertionError("demande hors liste acceptée")

    # fiche détaillée
    core.save_config({"live": False})
    core.set_protected("movie:2", "SurCanal", False)
    core.run()
    d = core.details("movie:1")
    assert d["summary"] == "Un resume." and d["cast"][0]["name"] == "Actrice", d

    # rien de ce qui est en cours de lecture, dans un dossier protégé ou une bibliothèque ignorée
    PLAYING.append(1)
    core.run()
    assert "Vu (2020)" not in titles()
    PLAYING.clear()
    core.save_config({"excluded_paths": "/tv/Season\n"})
    core.run()
    assert not any(t.startswith("Serie") for t in titles()) and "Vu (2020)" in titles(), titles()
    core.save_config({"excluded_paths": "", "skip_libraries": [1]})
    core.run()
    assert titles() and all(t.startswith("Serie") for t in titles()), titles()
    core.save_config({"skip_libraries": []})

    # mêmes noms de fichiers d'une saison à l'autre
    a, b = {"relativePath": "Season 1/01.mkv"}, {"relativePath": "Season 2/01.mkv"}
    assert core.same_file("/data/Serie/Season 2/01.mkv", b) and not core.same_file("/data/Serie/Season 2/01.mkv", a)

    # copie différente de celle de Radarr : on ne touche pas au fichier Radarr
    MOVIES[0]["Media"] = media("/enfants/copie.mkv")
    core.save_config({"delete_unmanaged": False})
    core.run()
    assert "Vu (2020)" not in titles(), titles()
    MOVIES[0]["Media"] = media("/m/Vu.mkv")

    # garder une série entière
    core.set_protected("show:50", "Serie", True)
    core.run()
    assert not any(t.startswith("Serie") for t in titles()), titles()
    core.set_protected("show:50", "Serie", False)

    # corbeille : les autres réglages Radarr sont conservés
    CALLS.clear()
    core.recycle_bin("radarr", "/corbeille")
    assert CALLS == [("PUT", "/radarr/api/v3/config/mediamanagement/1",
                      {"id": 1, "recycleBin": "/corbeille", "autre": True})], CALLS
    CALLS.clear()

    # deux comptes : seul le film 1 a été vu par les deux
    core.save_config({"accounts": [1, 2], "rule_streaming": False, "live": False})
    core.run()
    assert titles() == {"Vu (2020)"}, titles()

    # une panne Radarr doit tout arrêter
    CALLS.clear()
    core.save_config({"live": True, "radarr_url": "http://127.0.0.1:1"})
    try:
        core.run(scheduled=True)
        raise AssertionError("aurait dû échouer")
    except RuntimeError:
        pass
    assert not CALLS
    # une notification par nouveauté, même après une analyse manuelle
    core._save("notified.json", [])
    sent = []
    core.notify = lambda cfg, title, message: sent.append(title)
    core.save_config({"radarr_url": base + "/radarr", "live": False})
    core.run()
    core.run(scheduled=True)
    core.run(scheduled=True)
    assert len(sent) == 1, sent

    # détection automatique des clés dans les dossiers d'applications
    core.APPS_DIR = tempfile.mkdtemp()
    os.makedirs(core.APPS_DIR + "/radarr/config")
    with open(core.APPS_DIR + "/radarr/config/config.xml", "w") as f:
        f.write(f"<Config><Port>{fake.server_port}</Port><ApiKey>abc</ApiKey>"
                "<UrlBase>radarr</UrlBase></Config>")
    core.save_config({"radarr_key": "", "radarr_url": ""})
    assert core.detect("127.0.0.1") == ["Radarr"]
    assert core.config()["radarr_url"] == base + "/radarr"

    # connexion par mot de passe
    os.environ.pop("APP_PASSWORD", None)
    import server
    web = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
    threading.Thread(target=web.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{web.server_port}"
    head = {"X-Requested-With": "plexnettoyeur", "Content-Type": "application/json"}

    def status(path, body=None, headers=head):
        req = urllib.request.Request(url + path, body and json.dumps(body).encode(), headers)
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, r.headers
        except urllib.error.HTTPError as e:
            return e.code, e.headers

    for name in ("/", "/app.js", "/app.css", "/font.woff2"):
        assert status(name)[0] == 200, name
    assert "default-src 'self'" in status("/")[1]["Content-Security-Policy"]
    assert status("/api/releases")[0] == 401
    assert status("/api/library")[0] == 401
    assert status("/api/library/delete", {"ids": [1]})[0] == 401
    assert status("/api/state")[0] == 401
    assert status("/api/setup", {"password": "123"})[0] == 500, "mot de passe trop court"
    assert status("/api/setup", {"password": "secret"})[0] == 200
    assert status("/api/setup", {"password": "pirate"})[0] == 403, "un seul assistant"
    assert status("/api/login", {"password": "faux"})[0] == 401
    cookie = status("/api/login", {"password": "secret"})[1]["Set-Cookie"].split(";")[0]
    mixed = 'autre={"a":1}; ' + cookie        # cookie d'une autre application du même serveur
    assert status("/api/state", headers={"Cookie": mixed})[0] == 200
    assert status("/api/state", headers={"Cookie": cookie})[0] == 200
    assert status("/api/delete", {"keys": []}, {"Cookie": cookie})[0] == 403, "CSRF"
    # connexion conservée entre deux requêtes, interface revalidée sans être renvoyée
    import http.client
    link = http.client.HTTPConnection("127.0.0.1", web.server_port, timeout=10)
    link.request("GET", "/app.js")
    first = link.getresponse()
    first.read()
    link.request("GET", "/app.js", headers={"If-None-Match": first.headers["ETag"]})
    again = link.getresponse()
    assert (first.version, again.status, again.read()) == (11, 304, b""), (first.version, again.status)
    link.close()
    auth = {**head, "Cookie": cookie}
    for bad in ("/etc/passwd", "/library/metadata/../../identity", "http://exemple.fr/x.jpg"):
        assert status("/api/image?p=" + bad, headers=auth)[0] == 404, bad
    # accès famille : voir et garder, rien d'autre
    core.save_config({"family_code": "famille1", "live": False, "radarr_url": base + "/radarr"})
    fam = {**head, "Cookie": status("/api/login", {"password": "famille1"})[1]["Set-Cookie"].split(";")[0]}
    assert status("/api/family", headers=fam)[0] == 200
    assert status("/api/family/keep", {"id": "3", "name": "Léo"}, fam)[0] == 200
    assert "gardé par Léo" in core.protected()["movie:3"]
    for path in ("/api/state", "/api/foryou", "/api/trakt", "/api/tv", "/api/library", "/api/diagnostic", "/api/series", "/api/reviews?k=1"):
        assert status(path, headers=fam)[0] == 403, path
    for path in ("/api/config", "/api/library/delete", "/api/series/delete", "/api/version/delete",
                 "/api/protect", "/api/delete", "/api/scan", "/api/password"):
        assert status(path, {"ids": [1], "keys": []}, fam)[0] == 403, path
    core.save_config({"family_code": ""})
    assert status("/api/family", headers=fam)[0] == 401, "code retiré = accès fermé"

    # accès enfant : son catalogue et ses demandes, strictement rien d'autre
    core.save_config({"family_code": "famille1"})
    kid = {**head, "Cookie": status("/api/login", {"password": "zoezoe1"})[1]["Set-Cookie"].split(";")[0]}
    assert status("/api/kid", headers=kid)[0] == 200
    with open(os.path.join(os.path.dirname(__file__), "..", "app", "server.py"), encoding="utf-8") as f:
        routes = sorted(set(re.findall(r'"(/api/[\w/.-]+)"', f.read())))
    assert len(routes) > 60, routes
    public = {"/api/session", "/api/login", "/api/logout", "/api/setup",
              "/api/play/join", "/api/play/state", "/api/play/answer",
              "/api/play/peek", "/api/play/buzz", "/api/play/joker", "/api/play/media", "/api/play/choices", "/api/play/bet", "/api/play/react",
              "/api/studio/session", "/api/studio/room", "/api/studio/media",          # le Studio a son propre code,
              "/api/studio/login", "/api/studio/logout", "/api/studio/next", "/api/studio/pause",    # vérifié plus haut
              "/api/studio/accept", "/api/studio/kick", "/api/studio/close", "/api/studio/", "/api/studio/code", "/api/studio/ranking", "/api/studio/profile", "/api/studio/again"}  # joueurs du quiz : code et jeton
    for path in routes:
        if path in public:
            continue
        for who, cookie_, mine in (("enfant", kid, ("/api/kid", "/api/image", "/api/kid/ask")),
                                   ("famille", fam, ("/api/family", "/api/image", "/api/family/keep"))):
            if who == "famille":
                cookie_ = {**head, "Cookie": status("/api/login", {"password": "famille1"})[1]["Set-Cookie"].split(";")[0]}
            if path not in mine:
                assert status(path, headers=cookie_)[0] == 403, (who, "GET", path)
                assert status(path, {}, cookie_)[0] == 403, (who, "POST", path)
    zoe_id = kids.store()["profiles"][0]["id"]
    forged = {**head, "Cookie": kid["Cookie"].split("=")[0] + "=" + zoe_id + ".00"}
    assert status("/api/kid", headers=forged)[0] == 401
    kids.remove(zoe_id)
    assert status("/api/kid", headers=kid)[0] == 401, "profil supprimé = accès fermé"
    core.save_config({"family_code": ""})

    # ---------- alertes, catégories, achats, actualités ----------
    import categories, follows, news, purchases

    def prog(title, sub="", cat="Football", replay=False):
        return [0, 0, "c", title, sub, "", [cat], replay, {}]

    bleus, psg = follows.PRESETS["bleus"], follows.PRESETS["psg"]
    for p in (prog("Football", "France / Italie"), prog("Football", "Brésil - France"), prog("Équipe de France : le match")):
        assert follows.matches(bleus, p), p
    for p in (prog("Football", "Marseille / Lyon"), prog("France 2 - Stade 2"), prog("Football : Tour de France"),
              prog("Rugby", "France / Irlande", "Rugby"), prog("Football", "France / Italie", replay=True),
              prog("Football de France", cat="Magazine")):
        assert not follows.matches(bleus, p), p
    assert follows.matches(psg, prog("Football", "Paris-SG / OM")) and not follows.matches(psg, prog("Football", "Paris FC / Nice"))

    import household, planning, themes, youtube
    assert youtube.videos("lore", "Dune", "movie") == {"items": [], "query": '"Dune" film lore univers expliqué', "key": False}
    real, asked = core.request, []
    core.save_config({"youtube_key": "yk"})
    core.request = lambda method, url, **kw: asked.append(url) or {"items": [
        {"id": {"videoId": "a1"}, "snippet": {"title": "Autre chose"}},
        {"id": {"videoId": "b2"}, "snippet": {"title": "Dune : la théorie d&#39;Arrakis", "publishedAt": "2026-01-02T10:00:00Z"}}]}
    got = youtube.videos("theory", "Dune", "movie")
    assert [v["key"] for v in got["items"]] == ["b2"] and got["items"][0]["name"] == "Dune : la théorie d'Arrakis", got
    assert youtube.videos("theory", "Dune", "movie") == got and len(asked) == 1      # gardé une journée
    core.request = real
    import shows
    cec = follows.PRESETS["cauchemar"]
    us = {**cec, "version": "US"}
    french = prog("Cauchemar en cuisine", "", "Divertissement")
    american = prog("Cauchemar en cuisine US", "", "Divertissement")
    assert follows.matches(cec, french) and not follows.matches(cec, american)
    assert follows.matches(us, american) and not follows.matches(us, french)
    assert shows.guide_versions("Pékin Express", prog("Pékin Express : la route des Etats-Unis", "", "")) == {"FR"}
    assert shows.label("Cauchemar en cuisine", "US") == "Cauchemar en cuisine (États-Unis)"
    seen = shows.sheet("Cauchemar en cuisine", "FR")
    assert seen["replay"]["name"] == "M6+" and seen["code"] == "FR", seen
    import wiki
    intro, parts = wiki.split("Un film.\n\n== Synopsis ==\n" + "histoire " * 20 + "\n\n=== Suite ===\nfin\n\n== Accueil ==\n"
                              + "bon " * 30 + "\n== Notes et références ==\n" + "x " * 90)
    assert intro == "Un film." and [(s["title"], s["spoiler"]) for s in parts] == [("Synopsis", True), ("Accueil", False)], parts
    assert "Suite" in parts[0]["text"] and "===" not in parts[0]["text"]
    assert themes.terms("dinosaure") == ["dinosaur"] and themes.terms("Voyage dans le temps")[0] == "time travel"
    assert themes.terms("Fantômes") == ["ghost"] and themes.terms("cyberpunk") == ["cyberpunk"]
    kohlanta = follows.PRESETS["kohlanta"]
    assert follows.matches(kohlanta, prog("Koh-Lanta", "", "Magazine")) and not follows.matches(kohlanta, prog("Top Chef"))
    assert not follows.matches(kohlanta, prog("Koh-Lanta", replay=True))
    assert follows.matches(kohlanta, prog("Koh-Lanta", replay=True), replays=True)
    plan = planning.from_tmdb({"soon": [{"type": "tv", "id": 1, "title": "Pékin Express", "poster": "", "included": [],
                                         "genres": [10764], "origin": "FR", "next": None, "dates": [],
                                         "episodes": [{"date": "2099-01-01", "season": 2, "episode": 3}]}]}, "2026-01-01")
    assert [(e["kind"], e["date"], e["detail"]) for e in plan] == [("show", "2099-01-01", "Saison 2, épisode 3")], plan
    assert "events" in planning.overview()
    note = {"title": "Dune : la suite annoncée", "text": "Le film arrive", "category": "News - Sorties ciné"}
    assert news.mentions(note, "Dune") and not news.mentions({**note, "title": "une dune", "text": ""}, "Dune")
    tagged = news.tag([note], [{"type": "movie", "id": 5, "title": "Dune"}])[0]
    assert tagged["related"]["id"] == 5 and tagged["kind"] == "movie"
    assert news.classify({"title": "JT", "text": "", "category": "News - Emissions - Mags"}) == "other"
    import shutil
    shutil.rmtree(os.path.join(core.DATA_DIR, "sauvegardes"), ignore_errors=True)   # le planificateur a pu passer
    assert household.auto_backup(core.config()) is True and household.auto_backup(core.config()) is False

    keep = core.config()
    noon = datetime.datetime.now().replace(hour=12, minute=0, second=0, microsecond=0)
    start = int(noon.timestamp()) + 20 * 60
    real_airings, sent = follows.airings, []
    follows.airings = lambda f, limit=6: [{"title": "Football", "sub": "PSG / OM", "start": start, "channel": "Canal+"}]
    data = {"items": [{"id": "a", "kind": "tv", "label": "PSG"}], "told": {}, "day": ""}
    lines, told = follows.tv_news(data, noon)
    assert len(lines["soon"]) == 1 and not lines["new"] and len(told) == 2, (lines, told)
    assert not any(follows.tv_news({**data, "told": told}, noon)[0].values()), "une seule fois"
    follows.airings = real_airings

    made = categories.save({"name": "Braquages", "genres": ["crime", "inconnu"], "age": "12", "min": "7", "year": "2010"})
    own = made["items"][-1]
    assert own["genres"] == ["crime"] and own["age"] == 12 and len(made["items"]) == 5, own
    params = categories.params(own, "movie")
    assert params["with_genres"] == "80" and params["certification.lte"] == "12" \
        and params["primary_release_date.gte"] == "2010-01-01", params
    assert categories.params(categories.get("enfants"), "movie")["certification.lte"] == "10"
    assert categories.params({**own, "genres": ["horror"]}, "tv") is None
    categories.remove("enfants")
    assert "enfants" not in [c["id"] for c in categories.all_of()]
    assert categories.params(categories.get(categories.KIDS), "tv") == {"with_genres": "10762"}, "profils enfants"
    assert len(categories.reset()["items"]) == 4

    assert purchases.titles("Dune (2021)\n\nDune (2021)\nHeat") == ["Dune (2021)", "Heat"]
    assert purchases.titles('Item Description,Price\n"Heat",3.99\n"Seven, the film",4') == ["Heat", "Seven, the film"]
    assert purchases.parse("Dune (2021)") == ("Dune", "2021") and purchases.parse("Heat 4K") == ("Heat", "")

    feed = (b"<?xml version='1.0'?><rss><channel><title>Cine - actus</title><item><title>A &amp; B</title>"
            b"<link>https://x.fr/a</link><pubDate>Sat, 12 Dec 2026 12:00:00 +0100</pubDate>"
            b"<enclosure url='https://x.fr/i.jpg' type='image/jpeg'/><description>&lt;p>Texte&lt;/p></description></item>"
            b"<item><title>Piege</title><link>javascript:alert(1)</link></item></channel></rss>")
    items = news.parse(feed)
    assert [(i["title"], i["image"], i["summary"], i["source"]) for i in items] == [
        ("A & B", "https://x.fr/i.jpg", "Texte", "Cine")], items
    try:
        news.parse(b"<!DOCTYPE x [<!ENTITY a 'b'>]><rss/>")
        raise AssertionError("un flux avec entités doit être refusé")
    except ValueError:
        pass

    # un film acheté sur Apple TV n'est candidat à la suppression que si le réglage est activé
    core.save_config({"live": False, "providers": []})
    core.run()
    before = titles()
    core._save("purchases.json", {"items": [{"type": "movie", "id": 102, "title": "SurCanal", "year": "2020"}]})
    core.run()
    assert titles() == before, "réglage désactivé : rien ne change"
    core.save_config({"purchases_delete": True})
    core.run()
    bought = [i for i in core.last_scan()["items"] if "Acheté sur Apple TV" in i["reasons"]]
    core._save("purchases.json", {"items": []})
    core.save_config({"purchases_delete": False, "live": keep["live"], "providers": keep["providers"]})
    assert [i["title"] for i in bought] == ["SurCanal (2020)"], bought

    assert status("/api/password", {"old": "secret", "new": "nouveau1"}, auth)[0] == 200
    assert status("/api/state", headers=auth)[0] == 401, "l'ancienne session doit expirer"
    # CasaOS passe une commande à plusieurs mots en un seul argument : le tunnel redémarrait en boucle
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(root, "docker-compose.cloudflare.yml"), encoding="utf-8") as handle:
        compose = handle.read()
    assert "\n    command: tunnel\n" in compose and "TUNNEL_URL: http://cinemaison:8788" in compose
    # une commande de contrôle mal échappée serait passée au shell et toujours en échec
    with open(os.path.join(root, "Dockerfile"), encoding="utf-8") as handle:
        check = [line.strip()[4:] for line in handle if line.startswith("  CMD [")][0]
    assert json.loads(check)[:2] == ["python", "-c"]
    test_revanche()
    test_animation()
    print("Tous les tests passent.")


if __name__ == "__main__":
    main()
