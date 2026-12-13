"""Quiz : les filtres (époque, pays d'origine, univers) et la fiche des titres écrits à la main."""

ERAS = {"old": (1900, 1979), "1980": (1980, 1989), "1990": (1990, 1999), "2000": (2000, 2009),
        "2010": (2010, 2019), "2020": (2020, 2029)}
_BY_YEAR = {
    1939: ("Le Magicien d'Oz",),
    1941: ('Dumbo',),
    1942: ('Bambi',),
    1947: ('La Vie en rose',),
    1959: ('La Mort aux trousses',),
    1961: ('Les 101 Dalmatiens',),
    1963: ('La Panthère rose',),
    1965: ('La Bohème',),
    1966: ('Le Bon, la Brute et le Truand', 'La Grande Vadrouille'),
    1967: ('Le Livre de la jungle',),
    1968: ('La Planète des singes', 'Hey Jude'),
    1969: ('Les Champs-Élysées',),
    1970: ('Let It Be',),
    1972: ('Le Parrain',),
    1975: ('Les Dents de la mer', 'Bohemian Rhapsody', 'Mamma Mia', "L'Été indien", 'Le Sud'),
    1976: ('Rocky', 'Dancing Queen', 'Cette année-là', 'Hotel California'),
    1977: ('Star Wars', 'La Guerre des étoiles', 'Ça plane pour moi', 'We Will Rock You'),
    1978: ('Superman', 'Dallas', 'Alexandrie Alexandra', 'I Will Survive', 'Y.M.C.A.'),
    1979: ('Les Bronzés font du ski',),
    1980: ('Pac-Man',),
    1981: ('Indiana Jones', 'Les Lacs du Connemara', 'Résiste', 'Donkey Kong'),
    1982: ("E.T. l'extra-terrestre", 'Rambo', "L'Aventurier", 'Billie Jean', 'Thriller', 'Eye of the Tiger', 'Africa'),
    1983: ('Sweet Dreams', 'Olive et Tom'),
    1984: ('SOS Fantômes', 'Tetris'),
    1985: ('Retour vers le futur', 'Je te donne', 'Take on Me', 'Super Mario Bros.'),
    1986: ('Top Gun', 'Voyage voyage', 'Libertine', 'The Legend of Zelda', 'Dragon Ball'),
    1987: ("Ella, elle l'a",),
    1988: ('Le Grand Bleu', 'Questions pour un champion', 'Mon voisin Totoro'),
    1989: ('La Petite Sirène', 'Les Simpson', 'Le Cercle des poètes disparus', 'Like a Prayer', 'Kiki la petite sorcière'),
    1990: ("Maman, j'ai raté l'avion", 'Fort Boyard'),
    1991: ('La Belle et la Bête', 'Le Silence des agneaux', 'Désenchantée', 'Smells Like Teen Spirit', 'Sonic'),
    1992: ('Aladdin', 'Mario Kart', 'Porco Rosso'),
    1993: ('Jurassic Park', 'Les Visiteurs'),
    1994: ('Le Roi lion', 'Forrest Gump', 'Friends', 'La Cité de la peur'),
    1995: ('Toy Story',),
    1996: ('Independence Day', 'Mission : Impossible', 'Fargo', 'Le Bossu de Notre-Dame', 'Wannabe', 'Freed from Desire', 'Détective Conan'),
    1997: ('Titanic', 'Pokémon', 'La vie est belle', 'Le Cinquième Élément', 'Princesse Mononoké'),
    1998: ('Taxi', '1001 pattes', "La Légende du pianiste sur l'océan", 'Le Dîner de cons', 'Allumer le feu'),
    1999: ('Matrix', 'One Piece', 'La Ligne verte'),
    2000: ('Gladiator', 'Seul au monde', 'Qui veut gagner des millions ?', 'One More Time'),
    2001: ('Harry Potter', "Harry Potter à l'école des sorciers", 'Le Seigneur des anneaux', 'Shrek', 'Monstres et Cie', "Le Fabuleux Destin d'Amélie Poulain", 'Amélie', 'Koh-Lanta', 'Halo', 'Le Voyage de Chihiro'),
    2002: ('Spider-Man', 'Astérix et Obélix : Mission Cléopâtre', "L'Âge de glace", 'Naruto', "J'ai demandé à la lune"),
    2003: ('Le Monde de Nemo', 'Pirates des Caraïbes'),
    2004: ('Les Indestructibles', 'Lost', 'Dr House', 'Le Pôle express', 'Le Château ambulant'),
    2005: ('King Kong', 'Charlie et la Chocolaterie', 'Kaamelott'),
    2006: ('Happy Feet', "Le Diable s'habille en Prada", 'La Nuit au musée', 'Pékin Express', "L'amour est dans le pré", 'Death Note'),
    2007: ('Ratatouille', 'Bee Movie', "N'oubliez pas les paroles"),
    2008: ('The Dark Knight', 'WALL·E', 'Kung Fu Panda', "Bienvenue chez les Ch'tis", 'Breaking Bad', 'Viva la Vida', 'Poker Face', 'Ponyo sur la falaise'),
    2009: ('Là-haut', 'Hatchi', 'Avatar', 'Alors on danse', "Assassin's Creed II", 'Angry Birds'),
    2010: ('Inception', 'The Walking Dead', 'Sherlock', 'Top Chef', 'Les 12 coups de midi', 'Je veux', 'Rolling in the Deep', 'Waka Waka'),
    2011: ('Intouchables', 'Thor', 'Cheval de guerre', 'Game of Thrones', 'Le Trône de fer', 'Cauchemar en cuisine', 'Danse avec les stars', 'Minecraft', 'Skyrim', 'Portal 2'),
    2012: ('Skyfall', 'Avengers', 'The Voice', 'Le meilleur pâtissier', 'Gangnam Style'),
    2013: ('La Reine des neiges', 'Gravity', 'Vikings', 'Papaoutai', 'Formidable', 'Dernière danse', 'Wake Me Up', 'Get Lucky', 'Happy', 'Bella', 'Counting Stars', 'GTA V', 'The Last of Us', "L'Attaque des Titans"),
    2014: ('Interstellar', 'Les Gardiens de la Galaxie', 'Uptown Funk', 'Shake It Off', 'Sur ma route', 'Andalouse', 'Magic in the Air', 'Les Sims 4'),
    2015: ('Vice-versa', 'Seul sur Mars', 'Sapés comme jamais', 'The Witcher 3', 'Rocket League', 'Undertale'),
    2016: ('Vaiana', 'Tous en scène', 'Zootopie', 'Stranger Things', 'The Crown', 'Les Animaux fantastiques', 'Mariés au premier regard', 'Stardew Valley', 'My Hero Academia'),
    2017: ('Coco', 'La Casa de Papel', 'Shape of You', 'Despacito', 'Believer', 'Hollow Knight', 'Cuphead', 'Fortnite'),
    2018: ('Spider-Man : New Generation', 'Djadja', 'Balance ton quoi', 'La Grenade', 'Ramenez la coupe à la maison', 'Red Dead Redemption 2', 'God of War', 'Among Us'),
    2019: ('La Reine des neiges 2', 'Le Mans 66', 'The Witcher', 'Mask Singer', 'Blinding Lights', 'Demon Slayer'),
    2020: ('Cyberpunk 2077',),
    2021: ('Dune', 'Squid Game', 'Lupin', 'Farming Simulator 22', 'It Takes Two'),
    2022: ('Mercredi', 'As It Was', 'Elden Ring'),
    2023: ('Barbie', 'Oppenheimer', 'Flowers'),
}
YEARS = {title: year for year, titles in _BY_YEAR.items() for title in titles}


COUNTRIES = ("FR", "US", "GB", "JP", "KR", "ES", "IT", "ID")
WORLDS = ("cartoon", "manga", "disney", "pixar", "ghibli", "cult")

# pays d'origine : tout ce qui n'est pas cité vient des États-Unis
_BY_COUNTRY = {
    "FR": ("Taxi;Intouchables;Bienvenue chez les Ch'tis;Les Visiteurs;Le Fabuleux Destin d'Amélie Poulain;Amélie;"
           "Astérix et Obélix : Mission Cléopâtre;Lupin;Kaamelott;Le Dîner de cons;Les Bronzés font du ski;La Grande Vadrouille;"
           "La Cité de la peur;Le Grand Bleu;Koh-Lanta;Pékin Express;Top Chef;Cauchemar en cuisine;L'amour est dans le pré;"
           "The Voice;Fort Boyard;Le meilleur pâtissier;N'oubliez pas les paroles;Les 12 coups de midi;"
           "Qui veut gagner des millions ?;Danse avec les stars;Questions pour un champion;Mask Singer;Mariés au premier regard;"
           "Dernière danse;Djadja;La Vie en rose;Les Champs-Élysées;Allumer le feu;Les Lacs du Connemara;Alexandrie Alexandra;"
           "Je te donne;Ella, elle l'a;Désenchantée;Voyage voyage;Je veux;L'Aventurier;La Bohème;Get Lucky;One More Time;"
           "La Grenade;Ramenez la coupe à la maison;Sur ma route;Andalouse;Sapés comme jamais;Bella;L'Été indien;Le Sud;"
           "Cette année-là;Résiste;Libertine;J'ai demandé à la lune"),
    "GB": ("Harry Potter;Harry Potter à l'école des sorciers;Skyfall;The Crown;Sherlock;Bohemian Rhapsody;We Will Rock You;"
           "Hey Jude;Let It Be;Shape of You;Uptown Funk;Rolling in the Deep;Viva la Vida;Sweet Dreams;Wannabe;As It Was;GTA V"),
    "JP": ("Mon voisin Totoro;Le Voyage de Chihiro;Princesse Mononoké;Le Château ambulant;Kiki la petite sorcière;"
           "Ponyo sur la falaise;Porco Rosso;One Piece;Naruto;Pokémon;Dragon Ball;Olive et Tom;Détective Conan;"
           "L'Attaque des Titans;Death Note;My Hero Academia;Demon Slayer;Elden Ring;Super Mario Bros.;The Legend of Zelda;"
           "Pac-Man;Sonic;Mario Kart;Donkey Kong"),
    "KR": "Squid Game;Gangnam Style",
    "ES": "La Casa de Papel",
    "IT": "La vie est belle;La Légende du pianiste sur l'océan;Le Bon, la Brute et le Truand;Freed from Desire",
    "BE": "Alors on danse;Papaoutai;Formidable;Balance ton quoi;Ça plane pour moi",
    "SE": "Dancing Queen;Mamma Mia;Wake Me Up;Minecraft;It Takes Two",
    "CA": "Vikings;Blinding Lights;Cuphead;Assassin's Creed II",
    "PL": "The Witcher 3;Cyberpunk 2077",
    "autre": "Magic in the Air;Waka Waka;Take on Me;Despacito;Hollow Knight;Farming Simulator 22;Tetris;Angry Birds",
}
_COUNTRY = {title: code for code, titles in _BY_COUNTRY.items() for title in titles.split(";")}

_PIXAR = ("Le Monde de Nemo;Ratatouille;Là-haut;Toy Story;Monstres et Cie;WALL·E;Les Indestructibles;Vice-versa;Coco;1001 pattes")
_DISNEY = ("Le Roi lion;La Reine des neiges;La Reine des neiges 2;Aladdin;La Petite Sirène;La Belle et la Bête;Dumbo;Vaiana;"
           "Les 101 Dalmatiens;Zootopie;Le Livre de la jungle;Le Bossu de Notre-Dame;Bambi")
_GHIBLI = ("Mon voisin Totoro;Le Voyage de Chihiro;Princesse Mononoké;Le Château ambulant;Kiki la petite sorcière;"
           "Ponyo sur la falaise;Porco Rosso")
_MANGA = ("One Piece;Naruto;Pokémon;Dragon Ball;Olive et Tom;Détective Conan;L'Attaque des Titans;Death Note;"
          "My Hero Academia;Demon Slayer;" + _GHIBLI)
_CARTOON = ";".join((_PIXAR, _DISNEY, _MANGA, "Shrek;Kung Fu Panda;Tous en scène;Bee Movie;Happy Feet;L'Âge de glace;"
                     "Spider-Man : New Generation;Le Pôle express;Les Simpson"))
_CULT = ("E.T. l'extra-terrestre;Jurassic Park;Les Dents de la mer;SOS Fantômes;Forrest Gump;Matrix;Retour vers le futur;"
         "Le Parrain;Rocky;Rambo;Les Visiteurs;Gladiator;Titanic;Les Bronzés font du ski;Le Dîner de cons;La Cité de la peur;"
         "La Grande Vadrouille;Le Grand Bleu;Le Cinquième Élément;Le Cercle des poètes disparus;Le Silence des agneaux;"
         "La Mort aux trousses;Le Magicien d'Oz;La Planète des singes;Star Wars;La Guerre des étoiles;Indiana Jones;Superman;"
         "Top Gun;Le Bon, la Brute et le Truand;The Dark Knight;Inception;Le Fabuleux Destin d'Amélie Poulain;Amélie;"
         "Astérix et Obélix : Mission Cléopâtre;Taxi;Maman, j'ai raté l'avion")
_WORLDS = {world: set(titles.split(";")) for world, titles in (
    ("pixar", _PIXAR), ("disney", _DISNEY + ";Pirates des Caraïbes"), ("ghibli", _GHIBLI), ("manga", _MANGA),
    ("cartoon", _CARTOON), ("cult", _CULT))}


def _chosen(value, allowed):
    """Les cases cochées (liste ou texte « a,b ») ; aucune, ou toutes, veut dire pas de filtre."""
    if isinstance(value, str):
        value = value.split(",")
    found = [v for v in dict.fromkeys(str(v) for v in value or []) if v in allowed]
    return found


def parse(value):
    found = _chosen(value, ERAS)
    return [] if len(found) == len(ERAS) else found


def parse_countries(value):
    return _chosen(value, COUNTRIES)


def parse_worlds(value):
    return _chosen(value, WORLDS)


def name_of(title):
    """Le titre tel qu'il est fiché ; « Chanson (Artiste) » devient « Chanson »."""
    title = str(title)
    return title if title in YEARS else title.rsplit(" (", 1)[0]


def year_of(title):
    return YEARS.get(name_of(title))


def fits(year, eras):
    return any(ERAS[e][0] <= year <= ERAS[e][1] for e in eras)


def matches(title, eras=(), countries=(), worlds=()):
    """Ce titre fiché passe-t-il les filtres ?"""
    name = name_of(title)
    return (name in YEARS and (not eras or fits(YEARS[name], eras))
            and (not countries or _COUNTRY.get(name, "US") in countries)
            and (not worlds or any(name in _WORLDS[w] for w in worlds)))
