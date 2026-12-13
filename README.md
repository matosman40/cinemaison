# CinéMaison

Application web (Docker) pensée pour le téléphone : quoi regarder ce soir, ce qui sort, le programme TV, un quiz
en famille, et le ménage de ton serveur.

Le ménage supprime les films et épisodes :

- **déjà vus** dans Plex ;
- **inclus dans tes abonnements** (Canal+, Prime Video, Netflix, Disney+, Apple TV+, Paramount+, Max, OCS… à activer un par un), d'après les données
  JustWatch fournies par TMDB, vérifiées saison par saison pour les séries.

Un titre est candidat s'il remplit **au moins une** des règles cochées.

Cinq rubriques : **Accueil** (sorties et tendances), **TV** (programme et replay), **Collection** (tes films
et séries), **Découvrir** (quoi regarder, recherche) et **Nettoyer**. Les réglages s'ouvrent avec le bouton en
haut de l'accueil.

Dans **Découvrir > Chercher** : les titres de tes abonnements triés par note IMDb, date ou popularité, et une
recherche par titre ou acteur qui indique où voir un titre et s'il est déjà sur ton serveur.

Les notes viennent des [jeux de données non commerciaux d'IMDb](https://developer.imdb.com/non-commercial-datasets/),
téléchargés chaque semaine, pour un usage personnel uniquement. Information courtesy of IMDb
(https://www.imdb.com). Used with permission.

## Alertes, catégories, notes, musique et actus

- **Mes alertes** (onglet TV) : PSG, équipe de France de foot, XV de France, Stade Toulousain, Stade Montois, Formule 1… ou n'importe quel mot. Notification ntfy quand le direct est annoncé, le matin même et 30 minutes avant ; les rendez-vous rejoignent le calendrier. Le guide TV couvre 5 jours. On peut aussi suivre un acteur ou un réalisateur depuis sa page.
- **Catégories sur mesure** : genres voulus et exclus, langue, âge, note, durée, année, mot-clé, abonnements seuls ou non, alerte sur les nouveautés. Les profils enfants gardent leur propre filtre, qui ne se modifie pas.
- **Notes** : IMDb partout ; Rotten Tomatoes et Metacritic avec une clé gratuite [OMDb](https://www.omdbapi.com/apikey.aspx) ; lien vers la page AlloCiné (pas d'accès officiel à ses notes).
- **Meilleurs films récents** : sortis depuis 7 jours, 1, 3 ou 6 mois (cinéma, VOD, plateformes), notés 6,5 à 8 et plus sur IMDb, pas encore vus, avec l'endroit où les regarder.
- **Calendrier** : grille du mois avec épisodes, sorties de films, émissions (Pékin Express, Cauchemar en cuisine, Koh-Lanta…) et matchs suivis ; export vers le téléphone. Les émissions viennent du guide TV (5 jours) et, quand TMDB les connaît, de leurs dates annoncées.
- **Émissions** : version au choix (Cauchemar en cuisine France, États-Unis ou Royaume-Uni), épisodes diffusés avec la plateforme de replay, prochains passages à la télé.
- **Extraits** : sur chaque film, série ou émission, les extraits YouTube (dans l'application avec une clé YouTube, sinon sur YouTube).
- **Connexions et clés** : tous les services au même endroit, avec un test par service, « Tout tester » et « Synchroniser maintenant ».
- **Apparence** : clair, sombre ou comme le téléphone.
- **Notes Metacritic** dans les listes et les fiches (clé OMDb).
- **Quiz en famille** : extraits vidéo, image floue, affiche qui se découvre, acteurs, intrus, résumés, année, chronologie, musiques, chansons, jeux vidéo, charades et titres déguisés, rébus, émissions TV et questions tirées de votre Plex.
  - Réponses au choix de chaque joueur (écrire le titre rapporte le double, ou afficher les propositions), toujours avec propositions, ou toujours à écrire. Accents, petites fautes et articles oubliés acceptés.
  - Par époques : avant 1980, années 80, 90, 2000, 2010, 2020 (une ou plusieurs).
  - Par univers (dessins animés, manga, Disney, Pixar, Ghibli/Miyazaki, films cultes) et par pays d'origine.
- **Profils et classement** : les points des parties jouées sur téléphone s'additionnent par prénom ; classement général et du mois, renommer ou fusionner, supprimer.
  - De 1 à 6 joueurs sur le même écran, ou jusqu'à 12 avec leurs téléphones (QR code) : équipes, buzzer, niveau enfant, jokers et manche finale.
  - Les questions déjà vues passent après les autres, et une question ratée peut être signalée pour ne plus revenir.
  - Hors de la maison : [`docker-compose.cloudflare.yml`](docker-compose.cloudflare.yml) ajoute un tunnel Cloudflare gratuit (sans compte ni domaine). Seul le quiz est exposé (page des joueurs et Studio) ; son adresse change à chaque redémarrage et le QR code la suit.
- **Actus liées** : filtre films ou séries, lien vers la fiche citée, et articles du titre dans chaque fiche.
- **Sauvegarde automatique** chaque semaine dans `/data/sauvegardes` (quatre gardées) et contrôle de santé du conteneur.
- **Recherche par thème** (Découvrir, Chercher) : dinosaures, voyage dans le temps, absurde, zombies… ou tout autre mot, pour les films et les séries ; le thème peut devenir une catégorie.
- **Équipe** : réalisation, scénario et auteurs de l'œuvre d'origine ; pour les séries, aussi épisode par épisode (avec les invités). Chaque nom ouvre sa filmographie.
- **Wikipédia** dans chaque fiche (français, anglais à défaut) : introduction et rubriques repliables, celles qui révèlent l'histoire sont signalées ; liens IMDb, TMDB, SensCritique, Rotten Tomatoes et Fandom.
- **Vidéos YouTube** dans chaque fiche : théories, analyses, lore expliqué, actus. Avec une clé API YouTube gratuite (réglages) elles se lisent dans l'application ; sans clé, la recherche s'ouvre dans YouTube.
- **Bandes-annonces à venir** : films et séries attendus, classés par popularité.
- **Musique** : compositeur, album, extraits de 30 secondes (Apple Music) et liens Spotify, Deezer, YouTube.
- **Actus** : flux RSS d'AlloCiné et d'Écran Large, modifiables dans les réglages.
- **Achats Apple TV** : Apple ne les expose pas ; colle la liste des titres ou le CSV demandé sur privacy.apple.com. En option, les films achetés sont retirés du serveur (simulation et protections habituelles).

## Studio Quiz

La page `/studio` prépare les parties et sert d'écran (télé, tablette, ordinateur), à la maison comme par le tunnel.

- Choisir d'abord un **code organisateur** : Réglages > Connexions et clés > Studio Quiz. Sans ce code, le Studio est fermé. Il n'ouvre rien d'autre dans l'application.
- Plusieurs thèmes mélangés, préréglages, temps de réponse, enchaînement automatique, pause, reprise d'une partie depuis un autre appareil.
- « Chacun son téléphone » depuis l'accueil ouvre cet écran : il n'y a qu'un seul écran de partie.
- **Animation** : manches annoncées, suspense avant la réponse, classement qui se réordonne, série « en feu », podium, badges et bilan de fin, musique d'attente, voix de l'animateur (au choix).
- **Depuis les téléphones** : avatar, réactions emoji qui montent sur la télé, vibrations (Android seulement).
- **Modes** : image qui se dévoile (répondre tôt rapporte plus), mise avant la dernière question, élimination à trois vies, thème « Les petits » lu à voix haute.
- **Nos questions** (à la maison, administrateur) : vos questions et vos photos, jouées avec le thème « Chez nous ». Les questions sont dans la sauvegarde, les photos restent dans `/data/quiz_photos`.
- **Revanche** en fin de partie : mêmes joueurs et mêmes réglages, les téléphones suivent sans ressaisir de code. Un joueur dont le téléphone ne répond plus peut revenir avec le même prénom et retrouve ses points.
- **Adresse fixe** (facultatif, compte Cloudflare gratuit) : ouvrir une fois « Workers & Pages » sur dash.cloudflare.com, créer un jeton API personnalisé avec les droits de compte « Workers Scripts : Modifier » et « Account Settings : Lire », puis le coller au même endroit. CinéMaison installe un relais `https://cinemaison.<compte>.workers.dev` et le met à jour quand l'adresse du tunnel change.

## Ne rien rater

- **Ma liste** : « Ajouter à ma liste » sur une fiche ; la rangée de l'accueil indique où le voir.
- **Notifications (ntfy)** : un titre de ta liste passe à la télé ou arrive dans un abonnement, les titres notés
  8 et plus du soir, et un résumé le vendredi. Chacune se coupe dans les réglages.
- **Que regarder ce soir ?** : télé, abonnements et serveur sur un seul écran, par durée, avec ou sans les enfants.
- **Reprendre** et **Lire sur la télé** : ouvrir d'abord Plex sur la télé ; certaines télés ne se laissent pas piloter.

## Famille et serveur

- **Profils enfants** (Réglages) : chaque enfant a son code, voit les titres de la maison adaptés à son âge et
  demande des ajouts, que tu valides depuis l'accueil. Sans classification connue, seuls les titres jeunesse
  passent. Un profil ne donne accès à rien d'autre.
- **Indonésien** : films et séries tournés en indonésien ; les pistes audio et sous-titres sont sur la fiche
  des films du serveur.
- **Sonarr** : ajouter une série depuis sa fiche. **Téléchargements** (dans Collection) : Radarr, Sonarr et, si
  son API locale est activée, JDownloader (non testé sur une vraie installation).
- **Disque** : après une semaine de mesures, date de saturation estimée.
- **Sauvegarde** : télécharger et restaurer les réglages. Le fichier contient les clés d'accès.

## Fiches, guide TV et replay

- **Fiche d'un titre** : affiche avec son logo, note, bande-annonce et extraits vidéo, saisons avec image et
  résumé de chaque épisode, réalisateurs et acteurs (toucher un nom ouvre sa filmographie), images, plateformes
  avec leurs logos, titres du même genre. Les vidéos viennent de YouTube et ne sont chargées qu'au toucher.
- **Très bien notés** : à partir de 8 sur IMDb, le titre est encadré en or partout, et l'accueil a une
  rangée « À ne pas rater » (tes abonnements, pas encore vus).
- **Catégories** : Enfants, Animés (japonais) et K-dramas (ou Japon, Chine, Thaïlande, toute l'Asie).
- **Recherche** : par titre, réalisateur ou acteur, dans Découvrir et dans l'onglet TV.
- **TV** : programme jusqu'à 5 jours avec images, notes et distribution, soirée, films, séries, choix de la chaîne,
  autres diffusions. **Replay** liste les films et séries par plateforme (données JustWatch, incomplètes pour
  les replays gratuits). L'historique Canal+ n'est pas accessible.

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

## À venir : la suite de tes séries

**Découvrir > À venir** reprend les séries vues dans Plex ou Trakt : prochain épisode, saisons sorties depuis
ton dernier visionnage, suites sans date. Chaque fiche donne la sortie dans le pays d'origine et, pour un film,
la VOD et la date Canal+ au plus tôt (délai légal de 6 mois après la salle, ce n'est pas une annonce).
En haut, **Ajouter une série que je regarde** suit les séries vues ailleurs que sur Plex (Canal+, Paramount+…) :
l'historique Canal+ n'est pas accessible, elles s'ajoutent donc à la main. **Suivre** ajoute aussi un titre depuis sa fiche, et un lien ajoute les dates au calendrier du téléphone (fichier .ics).
L'accueil montre les trois prochaines. Pour les séries, la date française n'est pas publiée à l'avance :
une notification (ntfy) signale la saison quand elle arrive sur tes abonnements.

## Vus : l'historique

**Découvrir > Vus** liste les films, séries et autres vidéos regardés (historique Plex du propriétaire ou
des comptes cochés, Trakt, titres marqués « déjà vu »), avec recherche et filtres. La liste reste après
la suppression des fichiers.

## Trakt

1. Sur <https://developer.trakt.tv/apps>, connecte ton compte GitHub puis crée une application
   (une application « Development » suffit, sans abonnement VIP ; adresse de redirection :
   `urn:ietf:wg:oauth:2.0:oob`).
2. Copie son **Client ID** dans Réglages > Trakt, puis **Connecter Trakt** et saisis le code affiché.

Les films et séries vus sont importés toutes les 6 heures. Ils ne comptent pour le nettoyage que si
l'option correspondante est activée.

CinéMaison utilise Trakt mais n'est ni approuvé ni certifié par Trakt. Confidentialité :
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

## Accueil : films et séries du jour et de la semaine

En haut, les derniers films et séries ajoutés à Plex. Puis, au choix : tendances, au cinéma, en VOD, sur les plateformes ou dans tes abonnements, avec la note IMDb
(à défaut la note TMDB, indiquée comme telle).

## Installer sur CasaOS

Le dépôt doit être **public** (il ne contient aucun mot de passe ni clé).

1. Attendre que l'onglet **Actions** du dépôt soit au vert (l'image est alors publiée).
2. CasaOS > **App Store** > « Plus d'apps » / *Add Source*, coller :
   `https://github.com/matosman40/cinemaison/archive/refs/heads/main.zip`
3. Installer **CinéMaison**, puis l'ouvrir : on choisit le mot de passe à la première ouverture.

Autre méthode : **Installer une application personnalisée > Importer** et coller `docker-compose.yml`.

Si le téléchargement de l'image est refusé : sur GitHub, page du package `cinemaison` ou `plexnettoyeur` >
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
