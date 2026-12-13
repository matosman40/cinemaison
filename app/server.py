"""Interface web (bibliothèque standard uniquement) et planificateur."""
import gzip
import hashlib
import hmac
import json
import os
import re
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlencode, urlsplit
import urllib.request

import cache
import categories
import connections
import core
import discover
import evening
import follows
import foryou
import household
import history
import kids
import library
import media
import music
import news
import planning
import quiz
import quiz_custom
import room
import quiz_match
import quiz_scores
import purchases
import ratings
import shows
import themes
import trakt
import tunnel
import upcoming
import wiki
import youtube
import wish
import tv
import tvmeta
import relay

# facultatif : impose le mot de passe ; sinon il est créé à la première ouverture
ENV_PASSWORD = os.environ.get("APP_PASSWORD", "")
if ENV_PASSWORD == "change-moi":
    ENV_PASSWORD = ""
PORT = int(os.environ.get("PORT", "8787"))
WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")
PUBLIC = {"/icon.png": "image/png", "/manifest.json": "application/manifest+json",
          "/app.css": "text/css", "/app.js": "text/javascript", "/qr.js": "text/javascript", "/fx.js": "text/javascript", "/quiz.js": "text/javascript", "/quizui.js": "text/javascript",
          "/quiz.css": "text/css",
          "/play.js": "text/javascript", "/font.woff2": "font/woff2",
          "/quizmedia.js": "text/javascript", "/studio.js": "text/javascript", "/studio.css": "text/css"}
# aucune ressource externe en dehors des images
CSP = ("default-src 'self'; img-src 'self' https: data:; object-src 'none'; "
       "base-uri 'none'; frame-src https://www.youtube-nocookie.com; "
       "media-src https://*.itunes.apple.com data:; form-action 'self'; frame-ancestors 'none'")
# nom propre à l'application : les cookies sont partagés par tous les ports du serveur
COOKIE = "pn_session"
STUDIO_COOKIE = "pn_studio"        # le Studio a sa propre session : elle n'ouvre rien d'autre
_studio_fails = []                 # codes organisateur faux récents
login_lock = threading.Lock()      # un seul essai de mot de passe à la fois


def hashed(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 200_000).hex()


def auth():
    with core.file_lock:
        data = core._load("auth.json", {})
        if "secret" not in data:
            data["secret"] = secrets.token_hex(32)
            core._save("auth.json", data)
        return data


def has_password():
    return bool(ENV_PASSWORD or auth().get("hash"))


def check_password(password):
    if ENV_PASSWORD:
        return hmac.compare_digest(password.encode(), ENV_PASSWORD.encode())
    data = auth()
    return bool(data.get("hash")) and hmac.compare_digest(hashed(password, data["salt"]), data["hash"])


def set_password(password):
    if len(password) < 6:
        raise ValueError("Mot de passe : 6 caractères minimum.")
    with core.file_lock:
        data = auth()
        data["salt"] = secrets.token_hex(16)
        data["hash"] = hashed(password, data["salt"])
        core._save("auth.json", data)


def session():
    data = auth()      # changer de mot de passe déconnecte les autres appareils
    return hmac.new(data["secret"].encode(), (ENV_PASSWORD or data.get("hash", "")).encode(),
                    hashlib.sha256).hexdigest()


def family_session():
    code = core.config()["family_code"]
    if len(code) < 6:
        return ""
    return hmac.new(auth()["secret"].encode(), ("famille:" + code).encode(), hashlib.sha256).hexdigest()


def studio_session():
    """Vide tant qu'aucun code organisateur n'est choisi : le Studio est alors fermé."""
    code = core.config()["studio_code"]
    if len(code) < 8:
        return ""
    return hmac.new(auth()["secret"].encode(), ("studio:" + code).encode(), hashlib.sha256).hexdigest()


def kid_session(profile):
    text = f"enfant:{profile['id']}:{profile['code']}"
    return profile["id"] + "." + hmac.new(auth()["secret"].encode(), text.encode(), hashlib.sha256).hexdigest()


# tout ce qu'un accès restreint peut demander ; le reste est réservé à l'administrateur
RESTRICTED = {"family": ("/api/family", "/api/image", "/api/family/keep"),
              "kid": ("/api/kid", "/api/image", "/api/kid/ask")}


def background(**kwargs):
    if core.lock.locked():
        return False

    def job():
        try:
            core.run(**kwargs)
            cache.clear()
        except Exception as e:
            print("erreur :", e, flush=True)

    threading.Thread(target=job, daemon=True).start()
    return True


def due(cfg, last, now):
    return cfg["auto"] and bool(cfg["plex_token"]) and now - last >= max(1, cfg["auto_hours"]) * 3600


def scheduled_scan(cfg):
    if due(cfg, core._load("last_auto.json", 0), time.time()) and background(scheduled=True):
        core._save("last_auto.json", time.time())


def tick():
    for task in (household.record_disks, household.auto_backup, core.monthly_report, tv.alerts, upcoming.alerts, wish.alerts, follows.alerts, lambda _: trakt.sync_due(), lambda _: tv.refresh(), scheduled_scan):
        try:
            task(core.config())
        except Exception as e:                # une tâche en panne ne bloque pas les autres
            print("planificateur :", e, flush=True)


def scheduler():
    time.sleep(30)
    while True:
        tick()
        time.sleep(30)


def state():
    cfg = core.config()
    for key in core.SECRETS:
        cfg[key] = "********" if cfg[key] else ""
    return {"config": cfg, "scan": core.last_scan(), "protected": core.protected(),
            "log": core.logs()[-100:], "busy": core.lock.locked()}


STATIC = {name: "public, max-age=604800" for name in ("/icon.png", "/font.woff2")}
_etags = {}


def warm():
    """Prépare l'accueil avant la première visite."""
    cfg = core.config()
    jobs = []
    if cfg["plex_url"] and cfg["plex_token"]:
        jobs.append(("recent", history.recent))
    if cfg["tmdb_key"]:
        jobs.append(("releases:week:tendances", lambda: discover.releases({"period": "week"})))
        jobs.append(("upcoming", upcoming.overview))
    for key, build in jobs:
        try:
            cache.get(key, 600, build)
        except Exception as e:
            print("préparation :", e, flush=True)


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"          # une seule connexion pour toutes les images et données
    timeout = 60

    def reply(self, code, body, kind="application/json", extra=(), cache="no-store"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        # les grosses listes (collection, programme) passent bien mieux compressées sur mobile
        if (len(data) > 2000 and kind.startswith(("application/json", "text/"))
                and "gzip" in self.headers.get("Accept-Encoding", "")):
            data = gzip.compress(data, 5)
            extra = [*extra, ("Content-Encoding", "gzip")]
        self.send_response(code)
        if self.close_connection:
            self.send_header("Connection", "close")
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", cache)
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        for name, value in extra:
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(data)

    def cookie(self, name):
        # analyse manuelle : SimpleCookie abandonne sur les cookies mal formés d'autres applications
        cookies = dict(c.strip().partition("=")[::2] for c in self.headers.get("Cookie", "").split(";"))
        return cookies.get(name, "").encode()

    def admin(self):
        """Connecté à CinéMaison en administrateur : à la maison, le Studio s'ouvre sans autre code."""
        return self.role() == "admin"

    def organizer(self):
        return self.admin() or self.has_studio_code()

    def has_studio_code(self):
        expected = studio_session()
        return bool(expected) and hmac.compare_digest(self.cookie(STUDIO_COOKIE), expected.encode())

    def studio_get(self, url):
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        if url.path == "/api/studio/session":
            out = {"enabled": bool(studio_session()), "logged": self.organizer()}
            if self.admin():
                out.update(admin=True, address=relay.saved().get("url", "") if core.config()["cf_token"] else "")
            if out["logged"]:
                out.update(tmdb=bool(core.config()["tmdb_key"]), plex=bool(core.config()["plex_token"]),
                           settings=core._load("studio.json", {}), rooms=room.studio_rooms())
            return self.reply(200, out)
        if not self.organizer():
            return self.reply(401, {"error": "code organisateur requis"})
        if url.path == "/api/studio/room":
            room.studio_room(q.get("code", ""))
            return self.reply(200, room.studio_view(room.screen(q.get("code", ""))))
        if url.path == "/api/studio/ranking":
            return self.reply(200, {"players": quiz_scores.ranking()})
        if url.path == "/api/studio/media":
            found = room.studio_picture(q.get("code", ""), q.get("what", ""))
            return self.image(*found) if found else self.reply(404, {"error": "image indisponible"})
        self.reply(404, {"error": "introuvable"})

    def studio_post(self, path, body):
        if path == "/api/studio/login":
            with login_lock:
                now = time.time()
                _studio_fails[:] = [t for t in _studio_fails if now - t < 600]
                if len(_studio_fails) >= 10:
                    return self.reply(429, {"error": "Trop d'essais. Réessaie dans dix minutes."})
                code = core.config()["studio_code"]
                if studio_session() and hmac.compare_digest(str(body.get("code", "")).encode(), code.encode()):
                    cookie = f"{STUDIO_COOKIE}={studio_session()}; Path=/; Max-Age=2592000; HttpOnly; SameSite=Strict"
                    return self.reply(200, {"ok": True}, extra=[("Set-Cookie", cookie)])
                _studio_fails.append(now)
                time.sleep(1)
            return self.reply(401, {"error": "code incorrect"})
        if path == "/api/studio/logout":
            return self.reply(200, {"ok": True}, extra=[("Set-Cookie", f"{STUDIO_COOKIE}=; Path=/; Max-Age=0")])
        if path == "/api/studio/code":              # choisir le code, depuis la maison uniquement
            if not self.admin():
                return self.reply(403, {"error": "réservé à l'administrateur"})
            code = str(body.get("code", "")).strip().rstrip("/")
            if code and (len(code) < 8 or check_password(code) or kids.by_code(code) or code == core.config()["family_code"]):
                return self.reply(400, {"error": "8 caractères minimum, différent de vos autres mots de passe."})
            core.save_config({"studio_code": code})
            return self.reply(200, {"ok": True})
        if not self.organizer():
            return self.reply(401, {"error": "code organisateur requis"})
        if path == "/api/studio/room":
            out = room.create(body, studio=True)
            core._save("studio.json", {k: body[k] for k in ("modes", "each", "level", "seconds", "reveal", "family", "rounds", "unveil", "wager", "elimination",
                                                             "answers", "decades", "countries", "worlds", "teams", "buzzer", "final") if k in body})
            return self.reply(200, room.studio_view(out))
        if path == "/api/studio/profile":
            return self.reply(200, quiz_scores.edit(body))
        if path == "/api/studio/again":
            room.studio_room(body.get("code"))
            return self.reply(200, room.studio_view(room.again(body)))
        actions = {"/api/studio/next": room.advance, "/api/studio/pause": room.pause,
                   "/api/studio/accept": room.accept, "/api/studio/kick": room.kick}
        if path not in actions and path != "/api/studio/close":
            return self.reply(404, {"error": "introuvable"})
        room.studio_room(body.get("code"))
        if path == "/api/studio/close":
            return self.reply(200, room.close(body.get("code")))
        self.reply(200, room.studio_view(actions[path](body)))

    def role(self):
        value = self.cookie(COOKIE)
        if not value or not has_password():
            return None
        if hmac.compare_digest(value, session().encode()):
            return "admin"
        code = family_session()
        if code and hmac.compare_digest(value, code.encode()):
            return "family"
        me = kids.profile(value.decode("ascii", "replace").partition(".")[0])
        if me and hmac.compare_digest(value, kid_session(me).encode()):
            return "kid:" + me["id"]
        return None

    def login(self, value=None):
        cookie = f"{COOKIE}={value or session()}; Path=/; Max-Age=31536000; HttpOnly; SameSite=Strict"
        self.reply(200, {"ok": True}, extra=[("Set-Cookie", cookie)])

    def file(self, name, kind):
        """Fichiers de l'interface : revalidés par empreinte, pour ne pas tout recharger à chaque visite."""
        path = os.path.join(WEB, name)
        changed = os.stat(path).st_mtime_ns
        if _etags.get(name, (None,))[0] != changed:
            with open(path, "rb") as f:
                data = f.read()
            _etags[name] = changed, data, '"' + hashlib.sha256(data).hexdigest()[:20] + '"'
        _, data, tag = _etags[name]
        policy = STATIC.get("/" + name, "no-cache")
        if self.headers.get("If-None-Match") == tag:
            self.send_response(304)
            self.send_header("ETag", tag)
            self.send_header("Cache-Control", policy)
            return self.end_headers()
        self.reply(200, data, kind, [("ETag", tag)], policy)

    def image(self, path, width, height):
        if path.startswith("custom:"):                  # une photo du quiz maison
            photo = quiz_custom.photo_path(path[7:])
            if not photo or not os.path.exists(photo):
                return self.reply(404, {"error": "photo introuvable"})
            with open(photo, "rb") as f:
                return self.reply(200, f.read(), "image/jpeg", cache="private, max-age=86400")
        # uniquement des images de la médiathèque Plex, jamais une adresse libre
        if ".." in path or not re.fullmatch(r"/library/(metadata|people)/[\w./-]+", path):
            return self.reply(404, {"error": "image refusée"})
        cfg = core.config()
        query = urlencode({"width": width, "height": height, "minSize": 1, "url": path})
        req = urllib.request.Request(f"{cfg['plex_url']}/photo/:/transcode?{query}",
                                     headers={"X-Plex-Token": cfg["plex_token"]})
        with urllib.request.urlopen(req, timeout=20) as resp:
            self.reply(200, resp.read(), "image/jpeg", cache="private, max-age=86400")

    def media(self, q):
        """L'image Plex de la question en cours, pour un joueur qui ne voit pas l'écran."""
        one = lambda name: q.get(name, [""])[0]
        found = room.picture(one("code"), one("token"), one("what"))
        if not found:
            return self.reply(404, {"error": "image indisponible"})
        return self.image(*found)

    def do_GET(self):
        try:
            url = urlsplit(self.path)
            if url.path in PUBLIC:
                return self.file(url.path[1:], PUBLIC[url.path])
            if url.path == "/":
                return self.file("index.html", "text/html")
            if url.path == "/jouer":                    # page des joueurs du quiz, sans mot de passe
                return self.file("play.html", "text/html")
            if url.path == "/studio":                   # le Studio Quiz, avec son propre code
                return self.file("studio.html", "text/html")
            if url.path.startswith("/api/studio/"):
                return self.studio_get(url)
            if url.path == "/api/play/media":
                return self.media(parse_qs(url.query))
            if url.path == "/api/play/peek":
                return self.reply(200, room.peek(parse_qs(url.query).get("code", [""])[0]))
            if url.path == "/api/play/state":
                q = parse_qs(url.query)
                return self.reply(200, room.view(q.get("code", [""])[0], q.get("token", [""])[0]))
            role = self.role()
            if url.path == "/api/session":
                return self.reply(200, {"setup": not has_password(), "role": role})
            if not role:
                return self.reply(401, {"error": "mot de passe requis"})
            if role != "admin" and url.path not in RESTRICTED[role.partition(":")[0]]:
                return self.reply(403, {"error": "réservé à l'administrateur"})
            q = {k: v[0] for k, v in parse_qs(url.query).items()}
            if url.path == "/api/kid":
                self.reply(200, kids.page(role.partition(":")[2]))
            elif url.path == "/api/kids":
                self.reply(200, kids.overview())
            elif url.path == "/api/family":
                self.reply(200, library.family())
            elif url.path == "/api/foryou":
                self.reply(200, cache.get("foryou", 600, foryou.suggestions))
            elif url.path == "/api/upcoming":
                self.reply(200, cache.get("upcoming", 900, upcoming.overview))
            elif url.path == "/api/calendar.ics":
                self.reply(200, upcoming.ics().encode(), "text/calendar",
                           [("Content-Disposition", 'attachment; filename="series.ics"')])
            elif url.path == "/api/recent":
                self.reply(200, cache.get("recent", 120, history.recent))
            elif url.path == "/api/history":
                self.reply(200, cache.get("history", 600, history.listing))
            elif url.path == "/api/dates":
                self.reply(200, upcoming.dates(q.get("type"), q.get("id", "0")))
            elif url.path == "/api/trakt":
                self.reply(200, trakt.status())
            elif url.path == "/api/tv":
                data = tv.guide(q)
                data["pending"] = tvmeta.enrich(data["items"])
                self.reply(200, data)
            elif url.path == "/api/tv/airings":
                data = {"items": tv.airings(q.get("title", ""))}
                tvmeta.enrich(data["items"])
                self.reply(200, data)
            elif url.path == "/api/find":
                text = q.get("q", "")[:80]
                self.reply(200, cache.get("find:" + text.lower(), 900, lambda: discover.find(text)))
            elif url.path == "/api/replay/platforms":
                self.reply(200, cache.get("replay:platforms", 86400, discover.replay_platforms))
            elif url.path == "/api/replay":
                key = "replay:{}:{}:{}".format(q.get("platform"), q.get("type"), q.get("page"))
                self.reply(200, cache.get(key, 3600, lambda: discover.replay(q)))
            elif url.path == "/api/title":
                key = "title:{}:{}".format(q.get("type"), q.get("id"))
                self.reply(200, cache.get(key, 3600, lambda: media.title(q.get("type"), q.get("id", "0"))))
            elif url.path == "/api/season":
                key = "season:{}:{}".format(q.get("id"), q.get("n"))
                self.reply(200, cache.get(key, 3600, lambda: media.season(q.get("id", "0"), q.get("n", "1"))))
            elif url.path == "/api/people":
                text = q.get("q", "")[:80]
                self.reply(200, cache.get("people:" + text.lower(), 900, lambda: media.people(text)))
            elif url.path == "/api/person":
                key = "person:" + q.get("id", "0")
                self.reply(200, cache.get(key, 3600, lambda: media.person(q.get("id", "0"))))
            elif url.path == "/api/wish":
                self.reply(200, cache.get("wish", 600, wish.listing))
            elif url.path == "/api/tonight":
                key = "tonight:{}:{}".format(q.get("who"), q.get("max"))
                self.reply(200, cache.get(key, 600, lambda: evening.suggest(q)))
            elif url.path == "/api/deck":
                self.reply(200, evening.deck())
            elif url.path == "/api/playable":
                self.reply(200, evening.playable(q.get("type"), q.get("id", "0")))
            elif url.path == "/api/players":
                self.reply(200, evening.players())
            elif url.path == "/api/downloads":
                self.reply(200, household.downloads())
            elif url.path == "/api/backup":
                name = 'attachment; filename="cinemaison-sauvegarde.json"'
                self.reply(200, json.dumps(household.backup(), ensure_ascii=False).encode(), "application/json",
                           [("Content-Disposition", name)])
            elif url.path == "/api/follows":
                self.reply(200, follows.listing())
            elif url.path == "/api/categories":
                self.reply(200, categories.overview())
            elif url.path == "/api/ratings":
                self.reply(200, ratings.of(q.get("type"), q.get("id", "0"), q.get("title", "")))
            elif url.path == "/api/trailers":
                self.reply(200, cache.get("trailers", 6 * 3600, media.trailers))
            elif url.path == "/api/music":
                kind, number = q.get("type"), int(q.get("id", "0"))
                self.reply(200, cache.get(f"music:{kind}:{number}", 86400, lambda: music.of(kind, number)))
            elif url.path == "/api/news":
                feed = cache.get("news", 1800, news.latest)
                if q.get("title"):
                    found = news.about(feed["items"], [q["title"][:80], q.get("original", "")[:80]])
                    return self.reply(200, {**feed, "items": found})
                titles = cache.get("news-titles", 3 * 3600, news.known_titles)
                self.reply(200, {**feed, "items": news.tag(feed["items"], titles)})
            elif url.path == "/api/calendar":
                self.reply(200, planning.overview())
            elif url.path == "/api/purchases":
                self.reply(200, purchases.listing())
            elif url.path == "/api/sagas":
                self.reply(200, library.sagas())
            elif url.path == "/api/radarr-options":
                self.reply(200, core.radarr_options())
            elif url.path == "/api/series":
                self.reply(200, library.series())
            elif url.path == "/api/languages":
                self.reply(200, library.languages())
            elif url.path == "/api/disk":
                self.reply(200, household.disks())
            elif url.path == "/api/image":
                size = lambda name, d: min(1280, max(32, int(q.get(name, d))))
                self.image(q.get("p", ""), size("w", 160), size("h", 240))
            elif url.path == "/api/details":
                self.reply(200, core.details(q.get("k", "")))
            elif url.path == "/api/library":
                saved = core._load("library.json", None) if q.get("cached") else None
                # sans liste enregistrée, celle-ci est déjà à jour : inutile de la relire
                self.reply(200, saved or {**library.movies(), "fresh": True})
            elif url.path == "/api/diagnostic":
                self.reply(200, library.diagnostic())
            elif url.path == "/api/reviews":
                self.reply(200, library.reviews(q.get("k", "0")))
            elif url.path == "/api/releases":
                key = f"releases:{q.get('period', 'week')}:{q.get('source', 'tendances')}"
                self.reply(200, ratings.attach(cache.get(key, 900, lambda: discover.releases(q))))
            elif url.path == "/api/quiz/custom":
                self.reply(200, quiz_custom.listing())
            elif url.path == "/api/quiz":
                self.reply(200, quiz.build(q.get("mode", "mix"), q.get("count", 10), q.get("family") == "1",
                                           q.get("level", "normal"), q.get("players", 1),
                                           q.get("final") == "1", q.get("free") == "1", q.get("decades", ""),
                                           q.get("countries", ""), q.get("worlds", "")))
            elif url.path == "/api/room":
                self.reply(200, room.screen(q.get("code", "")))
            elif url.path == "/api/show":
                self.reply(200, shows.sheet(q.get("name", ""), q.get("version", "FR"), q.get("season", "0")))
            elif url.path == "/api/wiki":
                self.reply(200, wiki.of(q.get("type"), q.get("id", "0"), q.get("title", "")))
            elif url.path == "/api/youtube":
                self.reply(200, youtube.videos(q.get("topic"), q.get("title", ""), q.get("type")))
            elif url.path == "/api/theme":
                key = "theme:" + "&".join(f"{k}={v}" for k, v in sorted(q.items()))
                self.reply(200, ratings.attach(cache.get(key, 1800, lambda: themes.search(q))))
            elif url.path == "/api/gems":
                key = f"gems:{q.get('days', '30')}:{q.get('min', '7')}"
                self.reply(200, ratings.attach(cache.get(key, 3 * 3600, lambda: discover.gems(q))))
            elif url.path == "/api/discover":
                key = "discover:" + "&".join(f"{k}={v}" for k, v in sorted(q.items()))
                self.reply(200, ratings.attach(cache.get(key, 900, lambda: discover.discover(q))))
            elif url.path == "/api/genres":
                self.reply(200, discover.genres(q.get("type", "")))
            elif url.path == "/api/search":
                self.reply(200, discover.search(q.get("q", "")))
            elif url.path == "/api/where":
                self.reply(200, core.where(q.get("type", ""), q.get("id", "0")))
            elif url.path == "/api/libraries":
                self.reply(200, core.libraries())
            elif url.path == "/api/recycle":
                self.reply(200, {"path": core.recycle_bin(q.get("app", ""))})
            elif url.path == "/api/folders":
                self.reply(200, core.folders(q.get("app", ""), q.get("path", "")))
            elif self.path == "/api/state":
                self.reply(200, state())
            elif self.path == "/api/providers":
                self.reply(200, core.provider_list(core.config()))
            elif self.path == "/api/accounts":
                accounts = core.Plex(core.config()).call("/accounts").get("Account", [])
                self.reply(200, [{"id": a["id"], "name": a["name"]} for a in accounts if a.get("name")])
            else:
                self.reply(404, {"error": "introuvable"})
        except Exception as e:
            self.reply(500, {"error": str(e)})

    def do_POST(self):
        # en-tête impossible à ajouter depuis un autre site (protection CSRF)
        if self.headers.get("X-Requested-With") != "plexnettoyeur":
            self.close_connection = True        # le corps n'a pas été lu
            return self.reply(403, {"error": "requête refusée"})
        try:
            length = int(self.headers.get("Content-Length") or 0)
            limit = 8_000_000 if self.path == "/api/restore" and self.role() == "admin" else 1_000_000
            if not 0 <= length <= limit:
                self.close_connection = True
                return self.reply(413, {"error": "requête trop grande"})
            body = json.loads(self.rfile.read(length) or b"{}")
            if self.path == "/api/setup":
                with core.file_lock:
                    if has_password():
                        return self.reply(403, {"error": "déjà configuré"})
                    set_password(str(body.get("password", "")))
                return self.login()
            if self.path == "/api/login":
                with login_lock:
                    password = str(body.get("password", ""))
                    if check_password(password):
                        return self.login()
                    code = core.config()["family_code"]
                    if len(code) >= 6 and hmac.compare_digest(password.encode(), code.encode()):
                        return self.login(family_session())
                    me = kids.by_code(password)
                    if me:
                        return self.login(kid_session(me))
                    time.sleep(2)
                return self.reply(401, {"error": "mot de passe incorrect"})
            if self.path.startswith("/api/studio/"):
                return self.studio_post(self.path, body)
            if self.path == "/api/play/join":
                return self.reply(200, room.join(body))
            if self.path == "/api/play/buzz":
                return self.reply(200, room.buzz(body))
            if self.path == "/api/play/joker":
                return self.reply(200, room.joker(body))
            if self.path == "/api/play/answer":
                return self.reply(200, room.answer(body))
            if self.path == "/api/play/bet":
                return self.reply(200, room.bet(body))
            if self.path == "/api/play/react":
                return self.reply(200, room.react(body))
            if self.path == "/api/play/choices":
                return self.reply(200, room.listing(body))
            if self.path == "/api/logout":
                return self.reply(200, {"ok": True}, extra=[("Set-Cookie", f"{COOKIE}=; Path=/; Max-Age=0")])
            role = self.role()
            if not role:
                return self.reply(401, {"error": "mot de passe requis"})
            if role != "admin" and self.path not in RESTRICTED[role.partition(":")[0]]:
                return self.reply(403, {"error": "réservé à l'administrateur"})
            if self.path == "/api/kid/ask":
                if not role.startswith("kid:"):
                    return self.reply(403, {"error": "réservé aux enfants"})
                cache.clear()
                return self.reply(200, kids.ask(role.partition(":")[2], body))
            if self.path == "/api/family/keep":
                return self.reply(200, library.family_keep(body["id"], body.get("name", "")))
            if role != "admin":
                return self.reply(403, {"error": "réservé à l'administrateur"})
            if self.path == "/api/quiz/check":
                return self.reply(200, {"ok": quiz_match.matches(body.get("answer", ""), [str(a) for a in body.get("accept", [])][:12])})
            if self.path == "/api/room/kick":
                return self.reply(200, room.kick(body))
            if self.path == "/api/room/accept":
                return self.reply(200, room.accept(body))
            if self.path == "/api/quiz/custom":
                return self.reply(200, quiz_custom.edit(body))
            if self.path == "/api/quiz/report":
                return self.reply(200, quiz.report(body.get("key", "")))
            if self.path == "/api/room":
                return self.reply(200, room.create(body))
            if self.path == "/api/room/next":
                return self.reply(200, room.advance(body))
            if self.path == "/api/room/close":
                return self.reply(200, room.close(body.get("code")))
            if self.path not in ("/api/trakt/poll", "/api/scan"):
                cache.clear()
            if self.path == "/api/config":
                code = str(body.get("family_code", ""))
                if code not in ("", "********") and (len(code) < 6 or check_password(code) or kids.by_code(code)):
                    return self.reply(400, {"error": "Code famille : 6 caractères minimum, différent du mot de passe."})
                studio = str(body.get("studio_code", "")).strip()
                if studio not in ("", "********") and (len(studio) < 8 or check_password(studio) or kids.by_code(studio)
                        or studio in (core.config()["family_code"], code)):
                    return self.reply(400, {"error": "Code organisateur : 8 caractères minimum, différent des autres codes."})
                jd = str(body.get("jd_url", "")).strip()
                if jd and not jd.startswith(("http://", "https://")):
                    return self.reply(400, {"error": "Adresse de JDownloader : elle doit commencer par http."})
                address = str(body.get("tv_url", "")).strip()
                if address and not address.startswith(("http://", "https://")):
                    return self.reply(400, {"error": "Adresse du programme TV : elle doit commencer par http."})
                was_live = core.config()["live"]
                wants_live = bool(body.get("live", was_live))
                core.save_config({**body, "live": wants_live and was_live})
                library.forget_cache()
                if wants_live and not was_live:
                    cfg = core.config()
                    missing = [] if cfg["allow_permanent"] else core.missing_bins(cfg)
                    if missing:
                        return self.reply(400, {"error": "Réglages enregistrés, mais la suppression réelle reste "
                            f"désactivée : aucune corbeille pour {', '.join(missing)}. Règle la corbeille "
                            "(Dossiers et bibliothèques) ou autorise la suppression définitive."})
                    core.save_config({"live": True})
                core.preselect()       # avant de répondre : la page relit les abonnements cochés
                if core.config()["plex_token"]:
                    background()       # la liste suit aussitôt les nouveaux réglages
                self.reply(200, {"ok": True})
            elif self.path == "/api/password":
                if ENV_PASSWORD:
                    return self.reply(400, {"error": "mot de passe imposé par APP_PASSWORD"})
                if not check_password(str(body.get("old", ""))):
                    time.sleep(2)
                    return self.reply(400, {"error": "ancien mot de passe incorrect"})
                set_password(str(body.get("new", "")))
                self.login()
            elif self.path == "/api/test":
                self.reply(200, connections.check(str(body.get("only", ""))))
            elif self.path == "/api/sync":
                result = connections.sync()
                if core.config()["plex_token"]:
                    started = background()
                    result.append({"id": "scan", "name": "Analyse de la bibliothèque", "ok": True,
                                   "info": "lancée" if started else "déjà en cours"})
                self.reply(200, result)
            elif self.path == "/api/recycle":
                self.reply(200, {"path": core.recycle_bin(body["app"], str(body["path"]).strip())})
            elif self.path == "/api/detect":
                host = urlsplit("//" + self.headers.get("Host", "")).hostname
                if ":" in host:
                    host = f"[{host}]"
                self.reply(200, {"found": core.detect(host)})
            elif self.path == "/api/notify-test":
                ok = core.notify(core.config(), "CinéMaison", "Les notifications fonctionnent.")
                self.reply(200, {"ok": ok})
            elif self.path == "/api/scan":
                self.reply(200, {"started": background()})
            elif self.path == "/api/delete":
                self.reply(200, {"started": background(keys=set(body["keys"]))})
            elif self.path == "/api/wish":
                self.reply(200, wish.toggle(body))
            elif self.path == "/api/play":
                self.reply(200, evening.play(body["rk"], str(body.get("player", ""))))
            elif self.path == "/api/sonarr/add":
                self.reply(200, household.sonarr_add(body["id"], body.get("mode")))
            elif self.path == "/api/restore":
                self.reply(200, household.restore(body))
            elif self.path == "/api/kids":
                if body.get("remove"):
                    return self.reply(200, kids.remove(str(body["remove"])))
                taken = lambda code: check_password(code) or code in (core.config()["family_code"], core.config()["studio_code"])
                self.reply(200, kids.add(body, taken))
            elif self.path == "/api/kids/answer":
                self.reply(200, kids.answer(str(body.get("id", "")), bool(body.get("yes"))))
            elif self.path == "/api/follows":
                if body.get("remove"):
                    return self.reply(200, follows.remove(str(body["remove"])))
                self.reply(200, follows.add(body))
            elif self.path == "/api/categories":
                if body.get("remove"):
                    return self.reply(200, categories.remove(str(body["remove"])))
                self.reply(200, categories.reset() if body.get("reset") else categories.save(body))
            elif self.path == "/api/purchases":
                if body.get("remove"):
                    return self.reply(200, purchases.remove(body.get("type"), body["remove"]))
                self.reply(200, purchases.add(body.get("text", ""), body.get("shop") or "Apple TV"))
            elif self.path == "/api/follow":
                self.reply(200, upcoming.follow(body.get("type"), body.get("id", 0), bool(body.get("on"))))
            elif self.path == "/api/seen":
                self.reply(200, foryou.mark(body.get("type"), body.get("id"), body.get("on", True)))
            elif self.path == "/api/trakt/start":
                self.reply(200, trakt.start())
            elif self.path == "/api/trakt/poll":
                result = trakt.poll()
                if result["done"]:
                    result.update(trakt.sync())
                    library.forget_cache()
                self.reply(200, result)
            elif self.path == "/api/trakt/sync":
                result = trakt.sync()
                library.forget_cache()
                self.reply(200, result)
            elif self.path == "/api/trakt/disconnect":
                library.forget_cache()
                self.reply(200, trakt.disconnect())
            elif self.path == "/api/tv/favorites":
                self.reply(200, tv.set_favorites(body.get("words"), body.get("hidden")))
            elif self.path == "/api/radarr/add":
                self.reply(200, core.radarr_add(body["id"]))
            elif self.path == "/api/series/delete":
                self.reply(200, library.delete_seasons(body["ids"]))
            elif self.path == "/api/version/delete":
                self.reply(200, library.delete_version(body["id"], body["media"]))
            elif self.path == "/api/library/delete":
                self.reply(200, library.delete(body["ids"]))
            elif self.path == "/api/protect":
                core.set_protected(str(body["key"]), str(body.get("title", "")), bool(body.get("on", True)))
                library.forget_cache()
                self.reply(200, {"ok": True})
            else:
                self.reply(404, {"error": "introuvable"})
        except Exception as e:
            self.reply(500, {"error": str(e)})

    def log_message(self, *args):
        pass


PLAYER_FILES = ("/app.css", "/quiz.css", "/fx.js", "/quizui.js", "/quizmedia.js", "/play.js", "/studio.js", "/studio.css",
                "/qr.js", "/font.woff2", "/icon.png")
PLAYER_GET = ("/api/play/peek", "/api/play/state", "/api/play/media",
              "/api/studio/session", "/api/studio/room", "/api/studio/media",
              "/api/studio/ranking")
PLAYER_POST = ("/api/play/join", "/api/play/answer", "/api/play/buzz", "/api/play/joker", "/api/play/choices",
               "/api/play/bet", "/api/play/react", "/api/studio/login", "/api/studio/logout", "/api/studio/room", "/api/studio/next", "/api/studio/pause",
               "/api/studio/accept", "/api/studio/kick", "/api/studio/close", "/api/studio/profile", "/api/studio/again")


class PlayHandler(Handler):
    """La porte exposée sur Internet : le quiz (joueurs et Studio), et rien d'autre de l'application."""
    timeout = 20

    def admin(self):
        return False                    # jamais de droits d'administrateur depuis Internet

    def do_GET(self):
        url = urlsplit(self.path)
        if url.path == "/jouer":
            return self.file("play.html", "text/html")
        if url.path in ("/", "/studio"):
            return self.file("studio.html", "text/html")
        if url.path in PLAYER_FILES:
            return self.file(url.path[1:], PUBLIC[url.path])
        if url.path in PLAYER_GET:
            return Handler.do_GET(self)
        self.reply(404, {"error": "introuvable"})

    def do_POST(self):
        if urlsplit(self.path).path in PLAYER_POST and int(self.headers.get("Content-Length") or 0) <= 2000:
            return Handler.do_POST(self)
        self.close_connection = True
        self.reply(404, {"error": "introuvable"})


if __name__ == "__main__":
    threading.Thread(target=scheduler, daemon=True).start()
    threading.Thread(target=warm, daemon=True).start()
    threading.Thread(target=relay.keep, daemon=True).start()
    threading.Thread(target=discover.ratings, args=([],), daemon=True).start()   # notes IMDb d'avance
    if tunnel.PLAY_PORT:
        players = ThreadingHTTPServer(("0.0.0.0", tunnel.PLAY_PORT), PlayHandler)
        threading.Thread(target=players.serve_forever, daemon=True).start()
        print(f"Page des joueurs du quiz sur le port {tunnel.PLAY_PORT}", flush=True)
    print(f"CinéMaison sur le port {PORT}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
