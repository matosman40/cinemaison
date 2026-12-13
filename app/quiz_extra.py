"""Quiz : chansons célèbres et jeux vidéo très connus."""
import os
import random

import core
import music
import tv

STEAM_URL = os.environ.get("STEAM_URL", "https://store.steampowered.com/api/appdetails")
_steam = {}

# (titre, artiste, pour toute la famille)
SONGS = [("Alors on danse", "Stromae", 1), ("Papaoutai", "Stromae", 1), ("Formidable", "Stromae", 1),
         ("Dernière danse", "Indila", 1), ("Djadja", "Aya Nakamura", 1), ("La Vie en rose", "Édith Piaf", 1),
         ("Les Champs-Élysées", "Joe Dassin", 1), ("Allumer le feu", "Johnny Hallyday", 1),
         ("Les Lacs du Connemara", "Michel Sardou", 1), ("Alexandrie Alexandra", "Claude François", 1),
         ("Je te donne", "Jean-Jacques Goldman", 1), ("Ella, elle l'a", "France Gall", 1),
         ("Désenchantée", "Mylène Farmer", 1), ("Voyage voyage", "Desireless", 1), ("Je veux", "Zaz", 1),
         ("Balance ton quoi", "Angèle", 0), ("L'Aventurier", "Indochine", 1), ("La Bohème", "Charles Aznavour", 1),
         ("Ça plane pour moi", "Plastic Bertrand", 1), ("Billie Jean", "Michael Jackson", 1),
         ("Thriller", "Michael Jackson", 1), ("Bohemian Rhapsody", "Queen", 1), ("We Will Rock You", "Queen", 1),
         ("Dancing Queen", "ABBA", 1), ("Mamma Mia", "ABBA", 1), ("Hey Jude", "The Beatles", 1),
         ("Let It Be", "The Beatles", 1), ("Wake Me Up", "Avicii", 1), ("Shape of You", "Ed Sheeran", 1),
         ("Blinding Lights", "The Weeknd", 1), ("Uptown Funk", "Mark Ronson", 1), ("Happy", "Pharrell Williams", 1),
         ("Rolling in the Deep", "Adele", 1), ("Smells Like Teen Spirit", "Nirvana", 0),
         ("Eye of the Tiger", "Survivor", 1), ("Like a Prayer", "Madonna", 1), ("Shake It Off", "Taylor Swift", 1),
         ("Viva la Vida", "Coldplay", 1), ("Get Lucky", "Daft Punk", 1), ("One More Time", "Daft Punk", 1),
         ("Gangnam Style", "PSY", 1), ("Waka Waka", "Shakira", 1), ("Africa", "Toto", 1), ("Take on Me", "a-ha", 1),
         ("Poker Face", "Lady Gaga", 1), ("Despacito", "Luis Fonsi", 1), ("Believer", "Imagine Dragons", 1),
         ("La Grenade", "Clara Luciani", 1), ("Ramenez la coupe à la maison", "Vegedream", 1),
         ("Sur ma route", "Black M", 1), ("Andalouse", "Kendji Girac", 1), ("Magic in the Air", "Magic System", 1),
         ("Sapés comme jamais", "Gims", 1), ("Bella", "Gims", 1),
         ("L'Été indien", "Joe Dassin", 1), ("Le Sud", "Nino Ferrer", 1), ("Cette année-là", "Claude François", 1),
         ("Résiste", "France Gall", 1), ("Libertine", "Mylène Farmer", 0), ("J'ai demandé à la lune", "Indochine", 1),
         ("Sweet Dreams", "Eurythmics", 1), ("Wannabe", "Spice Girls", 1), ("Hotel California", "Eagles", 1),
         ("I Will Survive", "Gloria Gaynor", 1), ("Y.M.C.A.", "Village People", 1), ("Freed from Desire", "Gala", 1),
         ("Counting Stars", "OneRepublic", 1), ("Flowers", "Miley Cyrus", 1), ("As It Was", "Harry Styles", 1)]

# (titre, numéro Steam ou None, rébus, compositeur ou None, recherche Apple, famille)
GAMES = [("Minecraft", None, "⛏️🟩🧟", "c418", "minecraft volume alpha c418", 1),
         ("The Witcher 3", 292030, "🐺⚔️🧙", "przybylowicz", "the witcher 3 wild hunt soundtrack", 0),
         ("Skyrim", 489830, "🐉🗣️🏔️", "soule", "skyrim dragonborn jeremy soule", 0),
         ("GTA V", 271590, "🚗💰🚓", None, "", 0), ("Red Dead Redemption 2", 1174180, "🤠🐎🌅", None, "", 0),
         ("Portal 2", 620, "🌀🔫🍰", None, "", 1),
         ("Stardew Valley", 413150, "🌾🐔⛏️", "concernedape", "stardew valley overture concernedape", 1),
         ("Hollow Knight", 367520, "🐛🗡️🕳️", "larkin", "hollow knight christopher larkin", 1),
         ("Cyberpunk 2077", 1091500, "🤖🌃🦾", None, "", 0), ("Elden Ring", 1245620, "💍🌳⚔️", None, "", 0),
         ("Among Us", 945360, "👨‍🚀🔪🤫", None, "", 1), ("Rocket League", 252950, "🚗⚽🚀", None, "", 1),
         ("God of War", 1593500, "🪓👨‍👦❄️", "mccreary", "god of war bear mccreary", 0),
         ("Cuphead", 268910, "☕👿🎺", "maddigan", "cuphead kristofer maddigan", 1),
         ("Farming Simulator 22", 1248130, "🚜🌽💶", None, "", 1), ("Les Sims 4", 1222670, "🏠💚💬", None, "", 1),
         ("It Takes Two", 1426210, "👫📖🧸", None, "", 1),
         ("Assassin's Creed II", 33230, "🦅🗡️🇮🇹", "kyd", "assassin's creed 2 ezio's family jesper kyd", 0),
         ("Halo", None, "🪖💫👽", "donnell", "halo theme martin o'donnell", 0),
         ("The Last of Us", None, "🍄🧟👧", "santaolalla", "the last of us gustavo santaolalla", 0),
         ("Undertale", None, "❤️💀🌼", "toby fox", "undertale megalovania toby fox", 1),
         ("Super Mario Bros.", None, "👨‍🔧🍄👸", None, "", 1), ("The Legend of Zelda", None, "🧝🗡️🛡️", None, "", 1),
         ("Pokémon", None, "⚡🐭🔴", None, "", 1), ("Tetris", None, "🟦🟥🟨", None, "", 1),
         ("Pac-Man", None, "🟡👻🍒", None, "", 1), ("Sonic", None, "🦔💨💍", None, "", 1),
         ("Fortnite", None, "🪂🏗️💃", None, "", 1), ("Mario Kart", None, "🏎️🍌🐢", None, "", 1),
         ("Donkey Kong", None, "🦍🛢️🍌", None, "", 1), ("Angry Birds", None, "🐦😠🐷", None, "", 1)]


def preview(term, artist, title=""):
    """Le premier extrait Apple du bon artiste, sans karaoké ni reprise."""
    for t in music.apple("search", term=term, media="music", entity="song", limit=15).get("results", []):
        label = tv.plain(f"{t.get('collectionName', '')} {t.get('trackName', '')}")
        if (t.get("previewUrl") and tv.plain(artist) in tv.plain(t.get("artistName", ""))
                and tv.plain(title) in tv.plain(t.get("trackName", ""))
                and not any(word in label for word in ("karaoke", "tribute", "cover"))):
            return t
    return None


def song_question(entry, choices):
    title, artist, _ = entry
    found = preview(f"{artist} {title}", artist, title)
    if not found:
        return None
    name = f"{title} ({artist})"
    cover = str(found.get("artworkUrl100", "")).replace("100x100", "300x300")
    return {"type": "music", "prompt": "Quelle est cette chanson ?", "audio": found["previewUrl"], "title": name,
            "kind": "song", "poster": cover, **choices(name, [f"{t} ({a})" for t, a, _ in SONGS])}


def steam(appid):
    if appid not in _steam:
        data = core.request("GET", STEAM_URL, params={"appids": appid, "l": "french"}) or {}
        _steam[appid] = data[str(appid)]["data"]
    return _steam[appid]


def game_question(entry, way, choices):
    """way : « rebus », « image » ou « music »."""
    title, appid, emojis, composer, term, _ = entry
    out = {"title": title, "kind": "game", **choices(title, [g[0] for g in GAMES])}
    if way == "rebus":
        return {"type": "rebus", "prompt": "Quel jeu se cache derrière ce rébus ?", "emoji": emojis, **out}
    if way == "music":
        found = preview(term, composer)
        return {"type": "music", "prompt": "De quel jeu vient cette musique ?", "audio": found["previewUrl"],
                "detail": f"{found.get('trackName', '')}, {found.get('artistName', '')}", **out} if found else None
    data = steam(appid)
    shots = [s["path_full"] for s in data.get("screenshots", [])[:8] if s.get("path_full")]
    if not shots:
        return None
    score = (data.get("metacritic") or {}).get("score")
    return {"type": "image", "prompt": "De quel jeu vient cette image ?", "image": random.choice(shots),
            "poster": data.get("header_image", ""), "detail": f"Metacritic {score}/100" if score else "", **out}


def jobs(family, choices):
    """Les questions possibles, prêtes à être préparées."""
    songs = [s for s in SONGS if s[-1] or not family]
    games = [g for g in GAMES if g[-1] or not family]
    return {"songs": [(f"song:{e[0]}", lambda e=e: song_question(e, choices)) for e in songs],
            "games": [(f"game:{w}:{e[0]}", lambda e=e, w=w: game_question(e, w, choices)) for e in games for w, ok in
                      (("rebus", e[2]), ("image", e[1]), ("music", e[3])) if ok]}
