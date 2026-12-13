"""L'adresse publique du quiz, pour les joueurs qui ne sont pas à la maison.

PUBLIC_URL donne une adresse fixe (tunnel nommé avec votre domaine). Sinon, TUNNEL_METRICS
désigne le service cloudflared, qui indique l'adresse gratuite tirée à son démarrage.
"""
import json
import os
import re
import urllib.request

PLAY_PORT = int(os.environ.get("PLAY_PORT") or 0)       # 0 : pas de porte réservée aux joueurs


def status():
    """(adresse publique, explication) : l'explication dit à l'hôte pourquoi on ne joue qu'à la maison."""
    fixed = os.environ.get("PUBLIC_URL", "").strip().rstrip("/")
    if re.fullmatch(r"https?://[\w.:-]+", fixed):
        return fixed, ""
    metrics = os.environ.get("TUNNEL_METRICS", "").strip().rstrip("/")
    if not metrics:
        return "", "Jeu à distance non installé : il faut le fichier docker-compose.cloudflare.yml."
    try:
        with urllib.request.urlopen(metrics + "/quicktunnel", timeout=3) as resp:
            host = str(json.load(resp).get("hostname", ""))
    except (OSError, ValueError, AttributeError):
        return "", "Tunnel injoignable : vérifie que le conteneur cinemaison-tunnel tourne, sur le même réseau Docker."
    if re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)+", host):
        return "https://" + host, ""
    return "", "Le tunnel n'a pas encore d'adresse : attends une minute puis recrée la partie (journal de cinemaison-tunnel)."
