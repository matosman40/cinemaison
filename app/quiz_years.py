"""Quiz : les époques, et l'année de sortie des titres des listes écrites à la main."""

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
    1983: ('Sweet Dreams',),
    1984: ('SOS Fantômes', 'Tetris'),
    1985: ('Retour vers le futur', 'Je te donne', 'Take on Me', 'Super Mario Bros.'),
    1986: ('Top Gun', 'Voyage voyage', 'Libertine', 'The Legend of Zelda'),
    1987: ("Ella, elle l'a",),
    1988: ('Le Grand Bleu', 'Questions pour un champion'),
    1989: ('La Petite Sirène', 'Les Simpson', 'Le Cercle des poètes disparus', 'Like a Prayer'),
    1990: ("Maman, j'ai raté l'avion", 'Fort Boyard'),
    1991: ('La Belle et la Bête', 'Le Silence des agneaux', 'Désenchantée', 'Smells Like Teen Spirit', 'Sonic'),
    1992: ('Aladdin', 'Mario Kart'),
    1993: ('Jurassic Park', 'Les Visiteurs'),
    1994: ('Le Roi lion', 'Forrest Gump', 'Friends', 'La Cité de la peur'),
    1995: ('Toy Story',),
    1996: ('Independence Day', 'Mission : Impossible', 'Fargo', 'Le Bossu de Notre-Dame', 'Wannabe', 'Freed from Desire'),
    1997: ('Titanic', 'Pokémon', 'La vie est belle', 'Le Cinquième Élément'),
    1998: ('Taxi', '1001 pattes', "La Légende du pianiste sur l'océan", 'Le Dîner de cons', 'Allumer le feu'),
    1999: ('Matrix', 'One Piece', 'La Ligne verte'),
    2000: ('Gladiator', 'Seul au monde', 'Qui veut gagner des millions ?', 'One More Time'),
    2001: ('Harry Potter', "Harry Potter à l'école des sorciers", 'Le Seigneur des anneaux', 'Shrek', 'Monstres et Cie', "Le Fabuleux Destin d'Amélie Poulain", 'Amélie', 'Koh-Lanta', 'Halo'),
    2002: ('Spider-Man', 'Astérix et Obélix : Mission Cléopâtre', "L'Âge de glace", 'Naruto', "J'ai demandé à la lune"),
    2003: ('Le Monde de Nemo', 'Pirates des Caraïbes'),
    2004: ('Les Indestructibles', 'Lost', 'Dr House', 'Le Pôle express'),
    2005: ('King Kong', 'Charlie et la Chocolaterie', 'Kaamelott'),
    2006: ('Happy Feet', "Le Diable s'habille en Prada", 'La Nuit au musée', 'Pékin Express', "L'amour est dans le pré"),
    2007: ('Ratatouille', 'Bee Movie', "N'oubliez pas les paroles"),
    2008: ('The Dark Knight', 'WALL·E', 'Kung Fu Panda', "Bienvenue chez les Ch'tis", 'Breaking Bad', 'Viva la Vida', 'Poker Face'),
    2009: ('Là-haut', 'Hatchi', 'Avatar', 'Alors on danse', "Assassin's Creed II", 'Angry Birds'),
    2010: ('Inception', 'The Walking Dead', 'Sherlock', 'Top Chef', 'Les 12 coups de midi', 'Je veux', 'Rolling in the Deep', 'Waka Waka'),
    2011: ('Intouchables', 'Thor', 'Cheval de guerre', 'Game of Thrones', 'Le Trône de fer', 'Cauchemar en cuisine', 'Danse avec les stars', 'Minecraft', 'Skyrim', 'Portal 2'),
    2012: ('Skyfall', 'Avengers', 'The Voice', 'Le meilleur pâtissier', 'Gangnam Style'),
    2013: ('La Reine des neiges', 'Gravity', 'Vikings', 'Papaoutai', 'Formidable', 'Dernière danse', 'Wake Me Up', 'Get Lucky', 'Happy', 'Bella', 'Counting Stars', 'GTA V', 'The Last of Us'),
    2014: ('Interstellar', 'Les Gardiens de la Galaxie', 'Uptown Funk', 'Shake It Off', 'Sur ma route', 'Andalouse', 'Magic in the Air', 'Les Sims 4'),
    2015: ('Vice-versa', 'Seul sur Mars', 'Sapés comme jamais', 'The Witcher 3', 'Rocket League', 'Undertale'),
    2016: ('Vaiana', 'Tous en scène', 'Zootopie', 'Stranger Things', 'The Crown', 'Les Animaux fantastiques', 'Mariés au premier regard', 'Stardew Valley'),
    2017: ('Coco', 'La Casa de Papel', 'Shape of You', 'Despacito', 'Believer', 'Hollow Knight', 'Cuphead', 'Fortnite'),
    2018: ('Spider-Man : New Generation', 'Djadja', 'Balance ton quoi', 'La Grenade', 'Ramenez la coupe à la maison', 'Red Dead Redemption 2', 'God of War', 'Among Us'),
    2019: ('La Reine des neiges 2', 'Le Mans 66', 'The Witcher', 'Mask Singer', 'Blinding Lights'),
    2020: ('Cyberpunk 2077',),
    2021: ('Dune', 'Squid Game', 'Lupin', 'Farming Simulator 22', 'It Takes Two'),
    2022: ('Mercredi', 'As It Was', 'Elden Ring'),
    2023: ('Barbie', 'Oppenheimer', 'Flowers'),
}
YEARS = {title: year for year, titles in _BY_YEAR.items() for title in titles}


def parse(value):
    """Les époques choisies (liste ou texte « 1980,1990 ») ; aucune veut dire toutes."""
    if isinstance(value, str):
        value = value.split(",")
    found = [e for e in dict.fromkeys(str(v) for v in value or []) if e in ERAS]
    return [] if len(found) == len(ERAS) else found


def year_of(title):
    title = str(title)
    return YEARS.get(title) or YEARS.get(title.rsplit(" (", 1)[0])          # « Chanson (Artiste) »


def fits(year, eras):
    return any(ERAS[e][0] <= year <= ERAS[e][1] for e in eras)
