"""Quiz maison : les questions et les photos de la famille, saisies à la maison."""
import base64
import binascii
import os
import random
import re
import secrets

import core

FILE, FOLDER, MAX = "quiz_custom.json", "quiz_photos", 300


def _load():
    data = core._load(FILE, [])
    return data if isinstance(data, list) else []


def photo_path(ident):
    """Le fichier d'une photo ; l'identifiant est le nôtre, jamais un chemin."""
    if not re.fullmatch(r"[0-9a-f]{12}", ident or ""):
        return None
    return os.path.join(core.DATA_DIR, FOLDER, ident + ".jpg")


def listing():
    return {"questions": _load()}


def _clean(text, length):
    return " ".join(str(text or "").split())[:length]


def _jpeg(data):
    try:
        raw = base64.b64decode(str(data).split(",", 1)[-1], validate=True)
    except (binascii.Error, ValueError):
        raise RuntimeError("Photo illisible.") from None
    if not raw.startswith(b"\xff\xd8") or len(raw) > 700_000:
        raise RuntimeError("La photo doit être une image JPEG de moins de 700 Ko.")
    return raw


def edit(body):
    with core.file_lock:
        data = _load()
        if body.get("action") == "delete":
            ident = str(body.get("id", ""))
            data = [q for q in data if q["id"] != ident]
            path = photo_path(ident)
            if path and os.path.exists(path):
                os.remove(path)
        else:
            prompt, good = _clean(body.get("prompt"), 140), _clean(body.get("good"), 60)
            raw = body.get("others") if isinstance(body.get("others"), list) else []
            others = [o for o in dict.fromkeys(_clean(o, 60) for o in raw) if o and o != good][:3]
            if not prompt or not good or not others:
                raise RuntimeError("Il faut une question, la bonne réponse et au moins une mauvaise.")
            if len(data) >= MAX:
                raise RuntimeError(f"{MAX} questions au maximum : supprimez-en d'abord.")
            ident, photo = secrets.token_hex(6), False
            if body.get("photo"):
                raw = _jpeg(body["photo"])
                os.makedirs(os.path.join(core.DATA_DIR, FOLDER), exist_ok=True)
                with open(photo_path(ident), "wb") as f:
                    f.write(raw)
                photo = True
            data.append({"id": ident, "prompt": prompt, "good": good, "others": others, "photo": photo})
        core._save(FILE, data)
    return listing()


def _question(entry):
    options = [entry["good"], *entry["others"]]
    random.shuffle(options)
    out = {"type": "custom", "prompt": entry["prompt"], "choices": options, "answer": options.index(entry["good"]),
           "title": entry["good"], "kind": "custom", "nowrite": True, "unique": "custom " + entry["id"]}
    path = photo_path(entry["id"])
    if entry.get("photo") and path and os.path.exists(path):
        out.update(image="/api/image?p=custom:" + entry["id"], sharp=True)      # nos photos : entières et nettes
    return out


def jobs():
    return [(f"custom:{e['id']}", lambda e=e: _question(e)) for e in _load()]
