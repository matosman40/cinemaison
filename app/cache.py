"""Réponses lentes gardées en mémoire : affichage immédiat, mise à jour en arrière-plan."""
import threading
import time

LIMIT = 100
_lock = threading.Lock()
_data, _building, _locks = {}, set(), {}
_generation = 0


def clear():
    """Après une modification : rien de périmé ne doit réapparaître."""
    global _generation
    with _lock:
        _generation += 1
        _data.clear()


def _store(key, build, generation):
    value = build()
    with _lock:
        if generation == _generation:            # modifié entre-temps : on ne garde pas
            if len(_data) >= LIMIT:
                _data.clear()
            _data[key] = time.time(), value
    return value


def get(key, ttl, build):
    """Valeur en cache. Périmée, elle est servie tout de suite puis recalculée à part."""
    with _lock:
        hit, generation = _data.get(key), _generation
        if hit:
            age, value = time.time() - hit[0], hit[1]
            if isinstance(value, dict) and value.get("error"):
                ttl = min(ttl, 30)                # une panne ne doit pas rester affichée
            if age >= ttl and key not in _building:
                _building.add(key)
                threading.Thread(target=_refresh, args=(key, build, generation), daemon=True).start()
            return value
        one = _locks.setdefault(key, threading.Lock())
    with one:                                     # deux demandes simultanées : un seul calcul
        with _lock:
            hit = _data.get(key)
        return hit[1] if hit else _store(key, build, generation)


def _refresh(key, build, generation):
    try:
        _store(key, build, generation)
    except Exception as e:                        # l'ancienne valeur reste servie
        print("mise à jour du cache :", e, flush=True)
    finally:
        with _lock:
            _building.discard(key)
