"""Quiz des petits : des images et des mots simples, lisibles à voix haute, sans rien chercher sur Internet."""
import random

# (cri, animal) : « Qui fait… ? »
CRIES = [("Meuh", "🐮 La vache"), ("Miaou", "🐱 Le chat"), ("Ouaf ouaf", "🐶 Le chien"), ("Cocorico", "🐓 Le coq"),
         ("Bêêê", "🐑 Le mouton"), ("Groin groin", "🐷 Le cochon"), ("Coin coin", "🦆 Le canard"),
         ("Hiiiii", "🐴 Le cheval"), ("Croâ croâ", "🐸 La grenouille"), ("Bzzz", "🐝 L'abeille"), ("Rooaaar", "🦁 Le lion"),
         ("Hou hou", "🦉 Le hibou"), ("Cui cui", "🐦 L'oiseau")]
# (objet, article, couleur) : « De quelle couleur est… ? »
COLOURS = [("🍌", "la banane", "🟡 Jaune"), ("🍓", "la fraise", "🔴 Rouge"), ("🐸", "la grenouille", "🟢 Vert"),
           ("🥕", "la carotte", "🟠 Orange"), ("🍇", "le raisin", "🟣 Violet"), ("🐻", "cet ours", "🟤 Marron"),
           ("🥛", "le lait", "⚪ Blanc"), ("🌊", "la mer", "🔵 Bleu"), ("🍅", "la tomate", "🔴 Rouge"),
           ("🍋", "le citron", "🟡 Jaune"), ("🥦", "le brocoli", "🟢 Vert")]
# familles d'images, pour chercher l'intrus
FAMILIES = {"un fruit": ["🍎 Pomme", "🍌 Banane", "🍓 Fraise", "🍐 Poire", "🍊 Orange", "🍉 Pastèque"],
            "un animal": ["🐱 Chat", "🐶 Chien", "🐰 Lapin", "🐮 Vache", "🐷 Cochon", "🦁 Lion"],
            "un véhicule": ["🚗 Voiture", "🚲 Vélo", "🚂 Train", "✈️ Avion", "🚁 Hélicoptère", "🚜 Tracteur"],
            "un vêtement": ["👕 T-shirt", "👖 Pantalon", "🧦 Chaussettes", "🧢 Casquette", "👗 Robe", "🧥 Manteau"]}
# (question, bonne réponse, autres)
LIFE = [("Qui vit dans l'eau ?", "🐟 Le poisson", ["🐱 Le chat", "🐮 La vache", "🐔 La poule"]),
        ("Qui vole dans le ciel ?", "🦅 L'aigle", ["🐢 La tortue", "🐷 Le cochon", "🐍 Le serpent"]),
        ("Qui nous donne le lait ?", "🐮 La vache", ["🐶 Le chien", "🐸 La grenouille", "🦁 Le lion"]),
        ("Qui pond des œufs ?", "🐔 La poule", ["🐶 Le chien", "🐱 Le chat", "🐴 Le cheval"]),
        ("Que met-on quand il pleut ?", "☂️ Un parapluie", ["🕶️ Des lunettes", "🩴 Des tongs", "🎩 Un chapeau"]),
        ("Avec quoi se brosse-t-on les dents ?", "🪥 La brosse à dents", ["🥄 La cuillère", "✏️ Le crayon", "🔑 La clé"]),
        ("Qu'est-ce qui brille la nuit ?", "🌙 La lune", ["🌳 L'arbre", "🍞 Le pain", "⚽ Le ballon"]),
        ("Qui est le plus grand ?", "🐘 L'éléphant", ["🐭 La souris", "🐱 Le chat", "🐞 La coccinelle"]),
        ("Qui est le plus petit ?", "🐜 La fourmi", ["🐴 Le cheval", "🐶 Le chien", "🐻 L'ours"]),
        ("Lequel va le plus vite ?", "🚀 La fusée", ["🐌 L'escargot", "🚲 Le vélo", "🐢 La tortue"])]
COUNTED = ["🍎", "⭐", "🎈", "🐞", "🚗", "🐟", "🌸", "🍪"]


def _question(prompt, good, others, emoji="", say=None):
    options = [good] + random.sample(others, min(2, len(others)))      # trois images suffisent aux petits
    random.shuffle(options)
    return {"type": "kids", "prompt": prompt, "emoji": emoji, "choices": options, "answer": options.index(good),
            "title": good, "kind": "kids", "say": say or prompt, "nowrite": True,
            "unique": f"{prompt} {emoji} {good}"}


def jobs():
    out = []
    animals = [a for _, a in CRIES]
    for cry, animal in CRIES:
        out.append((f"kids:cri {cry}", lambda cry=cry, animal=animal: _question(
            f"Qui fait « {cry} » ?", animal, [a for a in animals if a != animal], "🔊")))
    colours = list(dict.fromkeys(c for _, _, c in COLOURS))
    for emoji, thing, colour in COLOURS:
        out.append((f"kids:couleur {thing}", lambda emoji=emoji, thing=thing, colour=colour: _question(
            f"De quelle couleur est {thing} ?", colour, [c for c in colours if c != colour], emoji)))
    for emoji in COUNTED:
        def count(emoji=emoji):
            n = random.randint(2, 6)
            return _question("Combien y en a-t-il ?", str(n), [str(i) for i in range(1, 8) if i != n], emoji * n)
        out.append((f"kids:compte {emoji}", count))
    for family in FAMILIES:
        def intruder(family=family):
            odd = random.choice([x for name, items in FAMILIES.items() if name != family for x in items])
            return _question(f"Lequel n'est pas {family} ?", odd, random.sample(FAMILIES[family], 2))
        out.append((f"kids:intrus {family}", intruder))
    for prompt, good, others in LIFE:
        out.append((f"kids:{prompt}", lambda p=prompt, g=good, o=others: _question(p, g, o)))
    return out
