# PlexNettoyeur

Application web (Docker) pensée pour le téléphone, qui supprime de ton serveur les films et épisodes :

- **déjà vus** dans Plex ;
- **inclus dans tes abonnements** (Canal+, Prime Video, Netflix, Disney+, Apple TV+, Paramount+, Max, OCS… à activer un par un), d'après les données
  JustWatch fournies par TMDB, vérifiées saison par saison pour les séries.

Un titre est candidat s'il remplit **au moins une** des règles cochées.

L'onglet **Découvrir** liste les films et séries inclus dans tes abonnements, triés par note IMDb, date
de sortie ou popularité, avec filtres (plateforme, genre, année, note). Une recherche indique où voir un
titre (abonnement, gratuit, location, achat) et s'il est déjà sur ton serveur.

Les notes viennent des [jeux de données non commerciaux d'IMDb](https://developer.imdb.com/non-commercial-datasets/),
téléchargés chaque semaine, pour un usage personnel uniquement. Information courtesy of IMDb
(https://www.imdb.com). Used with permission.

## Programme TV et sport

L'onglet **TV** affiche le programme des chaînes Canal+, Canal+ Sport, beIN SPORTS, Eurosport, Ligue 1+,
documentaires, Ciné+ et TNT, sur 5 jours : en ce moment, Formule 1, moto, foot, rugby, tennis, basket,
documentaires, films, jeunesse et infos. **Replay** ouvre les applications incluses dans l'abonnement. **Favoris** permet de suivre une équipe, un sport ou une émission et de choisir
les chaînes. Avec les notifications réglées, un rappel arrive 30 minutes avant un favori.

Le programme vient du service gratuit [XML TV Fr](https://xmltvfr.fr) (téléchargé au plus deux fois par
jour). Une autre adresse XMLTV peut être saisie dans Réglages > Programme TV.

## Pour moi : quoi regarder

L'onglet **Découvrir > Pour moi** propose des films et séries pas encore vus : ceux du serveur jamais
lancés, des titres proches de tes derniers visionnages et les mieux notés de tes abonnements.
« Que regarder ce soir ? » en tire un au hasard. Sur chaque fiche, « Déjà vu, ne plus proposer » l'écarte.
L'application retient ce qui a été vu, même après suppression du fichier.

## Trakt

1. Sur <https://developer.trakt.tv/apps>, connecte ton compte GitHub puis crée une application
   (une application « Development » suffit, sans abonnement VIP ; adresse de redirection :
   `urn:ietf:wg:oauth:2.0:oob`).
2. Copie son **Client ID** dans Réglages > Trakt, puis **Connecter Trakt** et saisis le code affiché.

Les films et séries vus sont importés toutes les 6 heures. Ils ne comptent pour le nettoyage que si
l'option correspondante est activée.

PlexNettoyeur utilise Trakt mais n'est ni approuvé ni certifié par Trakt. Confidentialité :
l'historique est seulement lu, reste sur ton serveur et n'est transmis à personne.

## Supprimer des films JDownloader

Les fichiers que Radarr ne suit pas sont protégés par défaut. Pour les supprimer : autorise-les depuis la
fiche du film, active « Suppression réelle » dans les réglages, et dans Plex active
« Autoriser la suppression de médias ». Il n'y a pas de corbeille pour ces fichiers.

## Mes films : faire le tri

Tous les films du serveur (y compris ceux hors Radarr), avec les notes IMDb, TMDB, Rotten Tomatoes et Metacritic quand elles existent. Tri par note, date de sortie, date d'ajout, dernier visionnage, taille, durée ou titre ; recherche par titre, acteur principal, réalisateur, genre ou année ; filtres « mal notés », « jamais vus », « doublons », etc. Chaque fiche propose les critiques disponibles et des liens vers IMDb, AlloCiné et SensCritique.

La suppression à la sélection respecte le mode simulation, les titres gardés, les dossiers protégés, la lecture en cours et le plafond par exécution. Les films hors Radarr ne sont supprimables que si le réglage correspondant est activé.

## Trier à plusieurs et au quotidien

- **Tri rapide** : un film à la fois, glisser à gauche pour supprimer, à droite pour garder. Rien n'est effacé avant la confirmation.
- **Libérer de l'espace** : propose une sélection selon la place voulue, sans les films bien notés, jeunesse ou récents.
- **Séries** : par saison, avec les séries abandonnées.
- **Langues et versions** : filtre par audio et sous-titres ; choix de la version à supprimer pour les doublons.
- **Code famille** : un second code qui permet seulement de voir les films et de demander à les garder.
- **Sagas incomplètes** et ajout à Radarr depuis une fiche.
- **Collection Plex « Bientôt supprimés »** (à activer) et bilan mensuel par notification.

## Sur le téléphone et hors de la maison

N'ouvrez pas le port 8787 sur Internet. Pour un accès à distance, utilisez un VPN tel que Tailscale ou WireGuard. Pour l'installer comme une application : menu du navigateur, « Ajouter à l'écran d'accueil » (certains navigateurs exigent une adresse HTTPS, que Tailscale peut fournir).

## Accueil : les sorties du jour et de la semaine

Films sortis aujourd'hui ou ces 7 derniers jours, au cinéma, en VOD ou dans vos abonnements (avec les séries qui ont un nouvel épisode), avec la note IMDb (à défaut la note TMDB, indiquée comme telle). La date est celle de la sortie du titre, pas celle de son arrivée sur la plateforme.

## Installer sur CasaOS

Le dépôt doit être **public** (il ne contient aucun mot de passe ni clé).

1. Attendre que l'onglet **Actions** du dépôt soit au vert (l'image est alors publiée).
2. CasaOS > **App Store** > « Plus d'apps » / *Add Source*, coller :
   `https://github.com/matosman40/plexnettoyeur/archive/refs/heads/main.zip`
3. Installer **PlexNettoyeur**, puis l'ouvrir : on choisit le mot de passe à la première ouverture.

Autre méthode : **Installer une application personnalisée > Importer** et coller `docker-compose.yml`.

Si le téléchargement de l'image est refusé : sur GitHub, page du package `plexnettoyeur` >
*Package settings* > visibilité **Public**.

## Tout se règle dans l'application

| Réglage | Détail |
|---|---|
| Connexions | Plex, Radarr, Sonarr détectés automatiquement ; bouton de test |
| Clé TMDB | à saisir une fois (compte gratuit, themoviedb.org > Paramètres > API) |
| Dossiers | bibliothèques à nettoyer, dossiers intouchables, corbeilles Radarr et Sonarr |
| Règles | plateformes, comptes qui doivent avoir vu, délais, plafond |
| Automatisation | analyse périodique, suppression réelle, notifications ntfy |

Si la détection échoue : token Plex via Plex Web > un média > ⋯ > Obtenir les infos > Afficher le XML
(`X-Plex-Token` dans l'adresse) ; clés Radarr et Sonarr dans Settings > General. Utiliser l'IP du serveur.

## Mise en route prudente

1. Régler les **corbeilles** (Réglages > Dossiers et bibliothèques). Le dossier doit être visible de
   Radarr et Sonarr. Une suppression devient récupérable.
2. Laisser le **mode simulation**, analyser, vérifier la liste.
3. Protéger ce qu'il faut garder : *Garder*, *Garder toute la série*, label Plex ou tag `garder`.
4. Activer la **suppression réelle**. La suppression automatique n'agit qu'après le délai d'attente
   (7 jours par défaut).

## Sécurité

- Ouvrir l'application et créer le mot de passe **dès l'installation**.
- Ne pas exposer le port 8787 sur internet : passer par un VPN (Tailscale, WireGuard).
- La ligne `/DATA/AppData:/apps:ro` donne au conteneur un accès en lecture aux réglages de toutes tes
  applications. La retirer si tu préfères saisir les clés à la main.
- Mot de passe oublié : supprimer `/DATA/AppData/plexnettoyeur/auth.json` et redémarrer.

## Limites

- Les catalogues des plateformes changent ; les replays et le direct ne comptent pas.
- **Vu** : par défaut seul ton compte Plex compte. En famille, activer les comptes qui doivent tous avoir
  vu (historique de lecture : un titre marqué « vu » à la main n'y figure pas).
- Les lectures en cours ne sont jamais supprimées. Les spéciaux ne sont pas comparés aux plateformes.
- **JDownloader** : les fichiers inconnus de Radarr/Sonarr ne sont supprimés que si l'option est activée
  et si Plex autorise la suppression. La corbeille Radarr/Sonarr ne les couvre pas.

Sur le téléphone : ouvrir l'adresse puis « Ajouter à l'écran d'accueil ».
