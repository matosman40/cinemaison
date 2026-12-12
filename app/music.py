"""Musique d'un film ou d'une série : compositeur (TMDB), album et extraits (Apple), liens d'écoute."""
import urllib.parse

import core
import tv

ITUNES = "https://itunes.apple.com/"
JOBS = ("Original Music Composer", "Music")


def apple(path, **params):
    return core.request("GET", ITUNES + path, {"User-Agent": "PlexNettoyeur"},
                        params={"country": "FR", **params}) or {}


def album_of(names, composers, year):
    """L'album qui porte le titre de l'œuvre, de préférence signé par son compositeur."""
    wanted = [n for n in dict.fromkeys(tv.plain(x) for x in names if x) if len(n) > 1]
    signed = {tv.plain(c) for c in composers}
    best, score = None, 0
    for name in list(dict.fromkeys(x for x in names if x))[:2]:
        for a in apple("search", term=name + " soundtrack", media="music", entity="album", limit=15).get("results", []):
            label, artist = tv.plain(a.get("collectionName", "")), tv.plain(a.get("artistName", ""))
            if not any(label.startswith(w) or f" {w} " in f" {label} " for w in wanted):
                continue
            by = any(c in artist for c in signed)
            film = any(k in label for k in ("soundtrack", "score", "bande originale", "motion picture", "series"))
            if not (by or film):
                continue
            released = (a.get("releaseDate") or "")[:4]
            near = bool(year and released.isdigit() and abs(int(released) - int(year)) <= 2)
            value = 4 * by + 2 * film + 2 * near + any(label.startswith(w) for w in wanted)
            if value > score:
                best, score = a, value
        if best and score >= 6:
            break
    return best


def of(kind, tmdb_id):
    if kind not in ("movie", "tv"):
        raise RuntimeError("Type inconnu.")
    cfg = core.config()
    d = core.tmdb(cfg, f"/{kind}/{int(tmdb_id)}", language="fr-FR", append_to_response="credits")
    french = d.get("title") or d.get("name", "")
    original = d.get("original_title") or d.get("original_name", "")
    year = (d.get("release_date") or d.get("first_air_date") or "")[:4]
    crew = d.get("credits", {}).get("crew", [])
    composers = list({c["id"]: c for c in crew if c.get("job") in JOBS}.values())[:3]
    # les titres en alphabet non latin ne donnent rien chez Apple
    names = [n for n in (original, french) if n and tv.plain(n)]
    album, tracks, failed = None, [], False
    try:
        album = album_of(names, [c["name"] for c in composers], year)
        if album:
            found = apple("lookup", id=album["collectionId"], entity="song", limit=60).get("results", [])
            tracks = [{"name": t.get("trackName", ""), "artist": t.get("artistName", ""),
                       "preview": t.get("previewUrl", ""), "seconds": (t.get("trackTimeMillis") or 0) // 1000}
                      for t in found if t.get("wrapperType") == "track"]
    except RuntimeError:
        failed = True
    words = urllib.parse.quote(f"{original or french} soundtrack")
    links = [["Spotify", "https://open.spotify.com/search/" + words],
             ["Deezer", "https://www.deezer.com/search/" + words],
             ["YouTube", "https://www.youtube.com/results?search_query=" + words]]
    if album and album.get("collectionViewUrl"):
        links.insert(0, ["Apple Music", album["collectionViewUrl"]])
    return {"composers": [{"id": c["id"], "name": c["name"], "job": "Musique",
                           "photo": "https://image.tmdb.org/t/p/w185" + c["profile_path"] if c.get("profile_path") else ""}
                          for c in composers],
            "album": {"name": album.get("collectionName", ""), "artist": album.get("artistName", ""),
                      "cover": (album.get("artworkUrl100") or "").replace("100x100", "300x300")} if album else None,
            "tracks": tracks, "links": links, "failed": failed}
