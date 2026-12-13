"use strict";
// Studio Quiz : préparer une partie et servir d'écran, depuis une seule page, à la maison ou par le tunnel
const root = document.querySelector("#studio");
const THEMES = [["mix", "🎲", "Tout mélangé"], ["video", "🎬", "Extraits"], ["image", "🖼️", "Image floue"], ["poster", "🧩", "Affiche"],
  ["cast", "🎭", "Acteurs"], ["intrus", "🕵️", "L'intrus"], ["story", "📖", "Résumé"], ["year", "📅", "Année"], ["order", "⏳", "Chronologie"],
  ["music", "🎵", "Musiques de films"], ["songs", "🎤", "Chansons"], ["games", "🕹️", "Jeux vidéo"], ["brain", "🧠", "Casse-tête"],
  ["rebus", "🔤", "Rébus"], ["tv", "📺", "Émissions TV"], ["plex", "🏠", "Mon Plex"],
  ["kids", "🧸", "Les petits"], ["custom", "📸", "Chez nous"]];
const NEEDS_TMDB = ["video", "image", "poster", "cast", "intrus", "story", "year", "order"];
const BASE = {modes: ["mix"], each: 10, level: "progressive", seconds: 0, reveal: 8, family: false, answers: "both", decades: [], countries: [], worlds: [], teams: false,
  buzzer: false, final: true, rounds: true, unveil: false, wager: false, elimination: false};
const PRESETS = [["👨‍👩‍👧 Famille", {family: true}],
  ["🧒 Enfants", {family: true, level: "easy", seconds: 45, reveal: 10, final: false, answers: "list", modes: ["rebus", "music", "songs", "image"]}],
  ["🧸 Les petits", {modes: ["kids"], family: true, level: "easy", seconds: -1, reveal: 8, final: false, answers: "list", rounds: false}],
  ["🎉 Grande soirée", {each: 20, rounds: true, unveil: true, wager: true, final: false}],
  ["⚡ Express", {each: 5, level: "normal", reveal: 5}],
  ["🏆 Experts", {each: 20, level: "hard", seconds: 15, reveal: 5, answers: "write"}]];
const teamName = i => ["🔴", "🔵"][i] ?? "";
let session = {}, settings = {...BASE}, game = null;

function el(tag, props = {}, ...kids) {
  const e = Object.assign(document.createElement(tag), props);
  e.append(...kids);
  return e;
}
function button(text, className, onclick) {
  const b = el("button", {type: "button", textContent: text, className});
  b.onclick = onclick;
  return b;
}
async function call(path, body) {
  const r = await fetch(path, body === undefined ? {cache: "no-store"} : {method: "POST",
    headers: {"X-Requested-With": "plexnettoyeur"}, body: JSON.stringify(body)});
  const d = await r.json();
  if (!r.ok) throw Object.assign(new Error(d.error || r.status), {status: r.status});
  return d;
}
const show = (...nodes) => { root.replaceChildren(...nodes); scrollTo(0, 0); };
const note = text => el("p", {className: "mut center", textContent: text});

/* ---------- entrée : jouer ou organiser ---------- */
function home(message = "") {
  stop();
  const code = el("input", {type: "password", placeholder: "Code organisateur", autocomplete: "current-password", required: true});
  code.setAttribute("aria-label", "Code organisateur");
  const warn = el("p", {className: "studioError", textContent: message});
  const form = el("form", {className: "studioLogin"}, el("h2", {textContent: "Organiser"}), code, warn,
    el("button", {className: "wide", textContent: "Entrer dans le Studio"}));
  form.onsubmit = async e => {
    e.preventDefault();
    FX.unlock();
    try {
      await call("/api/studio/login", {code: code.value});
      await load();
    } catch (err) { warn.textContent = err.message; }
  };
  show(el("h1", {textContent: "🎬 Studio Quiz"}),
    el("a", {className: "studioPlay", href: "/jouer", textContent: "Jouer : rejoindre une partie"}),
    session.enabled ? form : note("Pour organiser d'ici, il faut d'abord choisir un code, à la maison : ouvrez CinéMaison, " +
      "connectez-vous, touchez « Studio Quiz », puis « Organiser à distance »."));
}
async function load() {
  try { session = await call("/api/studio/session"); } catch (e) { return show(note("Serveur injoignable."), button("Réessayer", "wide", load)); }
  if (!session.logged) return home();
  if (location.hash === "#classement") return ranking();
  const asked = location.hash.match(/^#partie=(\d+)$/);          // partie créée depuis l'accueil
  if (asked) {
    history.replaceState(null, "", location.pathname);
    settings = {...BASE, ...session.settings};
    for (const key of ["decades", "countries", "worlds"]) settings[key] = [...settings[key]];
    return open(asked[1]);
  }
  settings = {...BASE, ...session.settings};
  for (const key of ["decades", "countries", "worlds"]) settings[key] = [...settings[key]];
  setup();
}

/* ---------- réglages ---------- */
function choice(key, options) {
  const row = el("div", {className: "seg", role: "group"});
  row.append(...options.map(([value, label]) => {
    const b = button(label, "", () => {
      settings[key] = value;
      [...row.children].forEach(x => x.setAttribute("aria-pressed", x === b));
    });
    b.setAttribute("aria-pressed", settings[key] === value);
    return b;
  }));
  return row;
}
function check(key, label) {
  const input = el("input", {type: "checkbox", checked: !!settings[key]});
  input.onchange = () => settings[key] = input.checked;
  return el("label", {className: "sw"}, label, input);
}
// réglage propre à cet écran (voix, sons), gardé par le navigateur
function local(label, on, change) {
  const input = el("input", {type: "checkbox", checked: on});
  input.onchange = () => change(input.checked);
  return el("label", {className: "sw"}, label, input);
}
// à la maison, l'administrateur choisit ici le code qui permettra d'organiser de partout
function remoteAccess() {
  const code = el("input", {type: "text", minLength: 8, maxLength: 40, autocomplete: "off", spellcheck: false,
    placeholder: "8 caractères minimum", required: true});
  code.setAttribute("aria-label", "Code organisateur");
  code.setAttribute("autocapitalize", "off");
  const status = el("p", {className: "mut center", textContent: session.enabled
    ? "Un code est déjà choisi. En saisir un nouveau le remplace." : "Aucun code choisi : à distance, on peut seulement jouer."});
  const form = el("form", {className: "studioLogin"}, code, status,
    el("button", {className: "wide", textContent: "Enregistrer le code"}));
  form.onsubmit = async e => {
    e.preventDefault();
    try {
      await call("/api/studio/code", {code: code.value});
      session.enabled = true;
      code.value = "";
      status.textContent = "Code enregistré. Depuis l'extérieur, saisissez-le pour créer une partie.";
    } catch (err) { status.textContent = err.message; }
  };
  return el("details", {className: "studioRemote", open: !session.enabled},
    el("summary", {textContent: "🌍 Organiser à distance"}), form,
    session.address ? el("p", {className: "mut center"}, "Votre adresse : ",
      el("a", {href: session.address, textContent: session.address.replace("https://", "")})) : "");
}
function setup(message = "") {
  stop();
  const usable = THEMES.filter(([v]) => (session.tmdb || !NEEDS_TMDB.includes(v)) && (session.plex || v !== "plex"));
  const tiles = el("div", {className: "games", role: "group"});
  const paint = () => [...tiles.children].forEach(b => b.setAttribute("aria-pressed", settings.modes.includes(b.value)));
  tiles.append(...usable.map(([value, icon, name], i) => {
    const b = button("", "game g" + (i % 6), () => {
      // « Tout mélangé » remplace les thèmes choisis ; sinon ils s'additionnent
      let modes = value === "mix" ? ["mix"] : settings.modes.filter(m => m !== "mix");
      if (value !== "mix") modes = modes.includes(value) ? modes.filter(m => m !== value) : [...modes, value];
      settings.modes = modes.length ? modes : ["mix"];
      paint();
    });
    b.value = value;
    b.append(el("span", {className: "gameIcon", textContent: icon}), el("span", {textContent: name}));
    return b;
  }));
  paint();
  const warn = el("p", {className: "studioError", textContent: message});
  const go = button("Créer la partie", "wide pri", create);
  const resume = (session.rooms || []).map(r => button(`Reprendre la partie ${r.code} (${r.players} joueur${r.players > 1 ? "s" : ""})`, "wide",
    () => { FX.unlock(); open(r.code); }));
  show(el("header", {}, el("h1", {textContent: "Studio Quiz"}),
      button("Quitter", "", async () => {
        if (session.admin) return location.assign("/");
        await call("/api/studio/logout", {}).catch(() => {});
        session.logged = false;
        home();
      })),
    ...resume,
    button("🏆 Classement des joueurs", "wide", () => ranking()),
    session.admin ? button("📸 Nos questions et nos photos", "wide", () => editor()) : "",
    session.admin ? remoteAccess() : "",
    el("h4", {textContent: "Préréglages"}),
    el("div", {className: "presets"}, ...PRESETS.map(([label, values]) => button(label, "", () => {
      settings = {...BASE, decades: [...settings.decades], countries: [...settings.countries], worlds: [...settings.worlds], ...values};
      if (values.modes?.[0] === "kids") FX.setVoice(true);       // les petits ne lisent pas encore
      setup();
    }))),
    el("h4", {textContent: "Thèmes (un ou plusieurs)"}), tiles,
    el("h4", {textContent: "Univers"}), filterChips(WORLDS, settings.worlds, "🎲 Tout", 2),
    el("h4", {textContent: "Pays d'origine"}), filterChips(COUNTRIES, settings.countries, "🌍 Tous", 3),
    el("h4", {textContent: "Époques"}), filterChips(ERAS, settings.decades, "Toutes", 4),
    el("h4", {textContent: "Réponses"}), choice("answers", [["both", "Au choix"], ["list", "Propositions"], ["write", "À écrire"]]),
    note("Au choix : chacun écrit le titre (points doublés) ou affiche les propositions."),
    el("h4", {textContent: "Nombre de questions"}), choice("each", [[5, "5"], [10, "10"], [20, "20"], [30, "30"]]),
    el("h4", {textContent: "Difficulté"}), choice("level", [["progressive", "Progressif"], ["easy", "Facile"], ["normal", "Normal"], ["hard", "Difficile"]]),
    el("h4", {textContent: "Temps pour répondre"}), choice("seconds", [[0, "Selon niveau"], [15, "15 s"], [30, "30 s"], [45, "45 s"], [-1, "Libre"]]),
    el("h4", {textContent: "Question suivante"}), choice("reveal", [[0, "Au bouton"], [5, "Après 5 s"], [8, "8 s"], [15, "15 s"]]),
    check("teams", "Deux équipes : Rouges et Bleus"), check("buzzer", "Buzzer : le premier répond"),
    check("family", "Tout public"),
    check("final", "Manche finale : points doublés"),
    el("h4", {textContent: "Animation"}),
    check("rounds", "Manches annoncées, un thème à la fois"),
    check("unveil", "Images : répondre tôt rapporte bien plus"),
    check("wager", "Mise de points avant la dernière question"),
    check("elimination", "Élimination : trois vies, le dernier gagne"),
    local("Voix de l'animateur", FX.voiceOn(), on => { FX.setVoice(on); if (on) { FX.unlock(); FX.say("C'est parti pour le quiz !"); } }),
    local("Musique et effets sonores", !FX.muted(), on => FX.setMuted(!on)),
    warn, el("div", {className: "studioBar"}, go));

  async function create() {
    FX.unlock();
    go.disabled = true;
    go.textContent = "Préparation des questions…";
    try {
      const d = await call("/api/studio/room", settings);
      session.settings = {...settings};
      open(d.code, d);
    } catch (e) {
      if (e.status === 401) return load();
      warn.textContent = e.message;
      go.disabled = false;
      go.textContent = "Créer la partie";
    }
  }
}

/* ---------- nos questions : saisies à la maison, avec nos photos ---------- */
async function shrink(file) {
  const picture = await createImageBitmap(file);
  const scale = Math.min(1, 1000 / Math.max(picture.width, picture.height));
  const canvas = el("canvas", {width: Math.round(picture.width * scale), height: Math.round(picture.height * scale)});
  canvas.getContext("2d").drawImage(picture, 0, 0, canvas.width, canvas.height);
  let quality = .82, data = canvas.toDataURL("image/jpeg", quality);
  while (data.length > 800000 && quality > .3) data = canvas.toDataURL("image/jpeg", quality -= .15);
  return data;
}
async function editor(list) {
  stop();
  try { list ||= (await call("/api/quiz/custom")).questions; } catch (e) { return setup(e.message); }
  const field = (placeholder, max, required) => {
    const input = el("input", {type: "text", placeholder, maxLength: max, required, autocomplete: "off"});
    input.setAttribute("aria-label", placeholder);
    return input;
  };
  const prompt = field("La question (ex. Qui est ce bébé ?)", 140, true), good = field("La bonne réponse", 60, true);
  const others = [field("Mauvaise réponse 1", 60, true), field("Mauvaise réponse 2", 60), field("Mauvaise réponse 3", 60)];
  const file = el("input", {type: "file", accept: "image/*"});
  const preview = el("img", {className: "editorPreview", hidden: true, alt: ""});
  const status = el("p", {className: "studioError"}), save = el("button", {className: "wide pri", textContent: "Ajouter la question"});
  let photo = "";
  file.onchange = async () => {
    status.textContent = "";
    try { photo = file.files[0] ? await shrink(file.files[0]) : ""; } catch (e) { photo = ""; status.textContent = "Cette photo ne peut pas être lue."; }
    preview.hidden = !photo;
    preview.src = photo;
  };
  const form = el("form", {className: "editorForm"}, prompt, good, ...others,
    el("label", {className: "editorFile"}, "📷 Photo (facultatif)", file), preview, status, save);
  form.onsubmit = async e => {
    e.preventDefault();
    save.disabled = true;
    try {
      editor((await call("/api/quiz/custom", {prompt: prompt.value, good: good.value, others: others.map(o => o.value), photo})).questions);
    } catch (err) { status.textContent = err.message; save.disabled = false; }
  };
  show(el("header", {}, el("h1", {textContent: "📸 Nos questions"}), button("Retour", "", () => setup())),
    note("Elles se jouent avec le thème « Chez nous ». Les photos restent sur votre serveur."), form,
    el("h4", {textContent: `${list.length} question${list.length > 1 ? "s" : ""}`}),
    el("ul", {className: "editorList"}, ...list.slice().reverse().map(q => el("li", {},
      q.photo ? el("img", {src: "/api/image?p=custom:" + q.id, alt: "", loading: "lazy"}) : el("span", {textContent: "❓"}),
      el("div", {}, el("b", {textContent: q.prompt}), el("small", {textContent: q.good})),
      button("Supprimer", "", async () => {
        if (confirm("Supprimer cette question ?")) editor((await call("/api/quiz/custom", {action: "delete", id: q.id})).questions);
      })))));
}

/* ---------- le classement et les profils ---------- */
async function ranking(by = "points", players) {
  stop();
  if (location.hash) history.replaceState(null, "", location.pathname);
  try { players ||= (await call("/api/studio/ranking")).players; } catch (e) { return e.status === 401 ? load() : setup(e.message); }
  const back = async () => {
    try { session = await call("/api/studio/session"); } catch (e) { /* on garde la liste connue */ }
    settings = {...BASE, ...session.settings};
    for (const key of ["decades", "countries", "worlds"]) settings[key] = [...settings[key]];
    setup();
  };
  const tabs = el("div", {className: "seg", role: "group"}, ...[["points", "Depuis toujours"], ["month", "Ce mois-ci"]].map(([key, label]) => {
    const b = button(label, "", () => ranking(key, players));
    b.setAttribute("aria-pressed", key === by);
    return b;
  }));
  const rows = players.filter(p => by === "points" || p.month != null).sort((a, b) => b[by] - a[by]);
  const change = async (name, action, to) => {
    try { ranking(by, (await call("/api/studio/profile", {name, action, to})).players); } catch (e) { alert(e.message); }
  };
  show(el("header", {}, el("h1", {textContent: "🏆 Classement"}), button("Retour", "", back)), tabs,
    rows.length ? el("ol", {className: "profiles"}, ...rows.map((p, i) => el("li", {},
      el("span", {className: "place", textContent: ["🥇", "🥈", "🥉"][i] || i + 1}),
      el("div", {}, el("b", {textContent: `${p.avatar} ${p.name}`.trim()}), el("small", {textContent:
        `${p.games} partie${p.games > 1 ? "s" : ""}, ${p.wins} victoire${p.wins > 1 ? "s" : ""}, ${p.rate} % de bonnes réponses, record ${p.best}`}),
        el("small", {className: "badges", textContent: p.badges.map(([badge, times]) => times > 1 ? `${badge} ×${times}` : badge).join("   ")})),
      el("strong", {textContent: p[by]}),
      el("div", {className: "profileTools"},
        button("Renommer", "", () => {
          const to = prompt("Nouveau prénom. Un prénom déjà classé additionne les deux profils.", p.name);
          if (to && to !== p.name) change(p.name, "rename", to);
        }),
        button("Supprimer", "", () => { if (confirm(`Supprimer ${p.name} et ses points ?`)) change(p.name, "delete"); }))))) :
      note(by === "month" ? "Personne n'a encore joué ce mois-ci." : "Le classement se remplit à la fin des parties jouées sur téléphone."));
}

/* ---------- l'écran de la partie ---------- */
let wake = null;
async function stayAwake() {
  // seulement en https (par le tunnel) : sinon le navigateur ne le permet pas
  try { if (game && !document.hidden) wake = await navigator.wakeLock?.request("screen"); } catch (e) { /* sans effet */ }
}
function stop() {
  FX.music(false);
  FX.hush();
  if (!game) return;
  clearTimeout(game.timer);
  game = null;
  wake?.release().catch(() => {});
}
async function open(code, first) {
  stop();
  game = {code, version: -1, shown: "", timer: 0, data: null};
  stayAwake();
  if (first) draw(first);
  poll(!first);
}
function poll(now) {
  const current = game;
  if (!current) return;
  clearTimeout(current.timer);
  current.timer = setTimeout(async () => {
    try {
      const d = await call("/api/studio/room?code=" + current.code);
      if (game === current) draw(d);
    } catch (e) {
      if (game !== current) return;
      if (e.status === 401) return load();
      if (e.message === "Cette partie est terminée.") return leave();
      const status = root.querySelector(".studioStatus");
      if (status) status.textContent = "Connexion perdue, nouvel essai…";
    }
    if (game === current) poll();
  }, now ? 0 : 700);
}
async function send(action, more = {}) {
  const current = game, d = current?.data;
  if (!d) return;
  try {
    const next = await call("/api/studio/" + action, {code: d.code, phase: d.phase, n: d.n, ...more});
    if (game === current && action !== "close") draw(next);
  } catch (e) {
    const status = root.querySelector(".studioStatus");
    if (status) status.textContent = e.message;
  }
}
async function leave() {
  stop();
  try { session = await call("/api/studio/session"); } catch (e) { session.rooms = []; }
  setup();
}
function controls(main) {
  const pause = button("⏸ Pause", "", () => send("pause", {paused: !game.data.paused}));
  const full = document.documentElement.requestFullscreen ? button("⛶ Plein écran", "", () =>
    document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen().catch(() => {})) : "";
  const quit = button("✕ Arrêter", "", async () => {
    if (!confirm("Arrêter la partie ?")) return;
    await send("close");
    leave();
  });
  return {pause, bar: el("div", {className: "studioBar"}, main, el("div", {className: "studioTools"}, pause, full, quit))};
}
function draw(d) {
  if (!game || d.version < game.version) return;          // réponse arrivée en retard
  game.version = d.version;
  game.data = d;
  fly(d.reactions);
  if (game.hold) return;                                 // roulement de tambour en cours
  const intro = d.phase === "question" && d.wait > 0 && d.question.round;
  const key = d.phase + d.n + (intro ? "intro" : "");
  FX.music(d.phase === "lobby" || d.phase === "bet");
  if (key !== game.shown) {
    if (d.phase === "reveal" && game.shown === "question" + d.n && !FX.calm()) return suspense();
    game.shown = key;
    game.update = (intro ? announce : {lobby, question, bet, reveal, end}[d.phase])(d);
  }
  game.update?.(d);
}
function suspense() {
  const current = game, veil = el("div", {className: "suspense"}, el("span", {textContent: "🥁"}), el("b", {textContent: "Et la réponse est…"}));
  current.hold = true;
  FX.hush();
  root.querySelectorAll("audio").forEach(a => a.pause());
  document.body.append(veil);
  FX.drum(1.2);
  setTimeout(() => {
    veil.remove();
    current.hold = false;
    if (game !== current) return;
    current.shown = "";
    draw(current.data);
  }, 1400);
}
// les réactions des téléphones montent le long de l'écran
function fly(list = []) {
  const last = list.length ? list[list.length - 1].id : 0;
  if (game.seen === undefined) game.seen = last;
  for (const r of list.filter(r => r.id > game.seen)) {
    const bubble = el("div", {className: "floaty"}, el("span", {textContent: r.emoji}), el("small", {textContent: r.name}));
    bubble.style.left = 5 + Math.random() * 85 + "%";
    document.body.append(bubble);
    setTimeout(() => bubble.remove(), 3200);
  }
  game.seen = Math.max(game.seen, last);
}
function announce(d) {
  const round = d.question.round;
  show(el("div", {className: "roundCard"}, el("p", {textContent: `Manche ${round.n} sur ${round.of}`}), el("h2", {textContent: round.title})));
  FX.play("go");
  FX.say(`Manche ${round.n}. ${round.title}`);
}
function bet() {
  const chips = el("div", {className: "quizPlayers big"}), left = el("p", {className: "hostCode center"});
  const {bar, pause} = controls(button("Lancer la dernière question", "wide", () => send("next")));
  show(el("div", {className: "roundCard"}, el("p", {textContent: "Dernière question"}), el("h2", {textContent: "💰 Faites vos mises"}),
    el("p", {textContent: "Sur vos téléphones : rien, un quart, la moitié ou tout."})), left, chips,
    el("p", {className: "studioStatus mut center"}), bar);
  FX.say("Dernière question. Faites vos mises !");
  return now => {
    pause.textContent = now.paused ? "▶ Reprendre" : "⏸ Pause";
    left.textContent = now.paused ? "⏸" : now.left;
    chips.replaceChildren(...now.players.filter(p => !p.out).map(p => el("span", {className: p.betted ? "now" : "",
      textContent: `${p.betted ? "✓ " : ""}${p.avatar} ${p.name} (${p.score})`})));
  };
}
function lobby(d) {
  const url = `${d.public || location.origin}/jouer?code=${d.code}`;
  const qr = qrcode(0, "M");
  qr.addData(url);
  qr.make();
  const list = el("div", {className: "quizPlayers big"});
  const go = button("En attente des joueurs…", "wide pri", async () => {
    go.disabled = true;
    FX.unlock();
    await FX.countdown();
    send("next");
  });
  const {bar, pause} = controls(go);
  pause.hidden = true;
  const invite = button("Envoyer l'invitation", "", async () => {
    try {
      if (navigator.share) await navigator.share({title: "Quiz", url});
      else { await navigator.clipboard.writeText(url); invite.textContent = "Lien copié"; }
    } catch (e) { /* partage annulé */ }
  });
  show(el("h2", {textContent: "Rejoignez la partie"}),
    el("div", {className: "hostJoin"}, el("img", {className: "hostQr", src: qr.createDataURL(8, 16), alt: "QR code de la partie"}),
      el("div", {}, el("p", {textContent: d.public ? "Scannez, où que vous soyez, ou ouvrez" : "Scannez, sur le même Wi-Fi, ou ouvrez"}),
        el("p", {className: "hostUrl", textContent: `${url.replace(/^https?:\/\//, "").split("?")[0]}`}),
        el("p", {className: "hostCode", textContent: d.code}), d.public ? invite : "")),
    d.problem ? note(d.problem) : "",
    d.wanted ? note(`${d.total} questions trouvées sur ${d.wanted} demandées avec ces réglages.`) : "", list, el("p", {className: "studioStatus mut center"}), bar);
  let joined = 0;
  return now => {
    if (now.players.length > joined) FX.play("tap");
    joined = now.players.length;
    list.replaceChildren(...now.players.map(p => button(`${teamName(p.team)} ${p.avatar} ${p.name}${p.junior ? " 🧒" : ""} ✕`.trim(), "chipPlayer",
      () => send("kick", {name: p.name}))));
    go.disabled = !now.players.length;
    go.textContent = now.players.length ? `Lancer la partie (${now.players.length} joueur${now.players.length > 1 ? "s" : ""})` : "En attente des joueurs…";
  };
}
function head(d) {
  const q = d.question;
  return [el("div", {className: "quizTop"}, el("span", {textContent: `Question ${d.n + 1} sur ${d.total}, code ${d.code}`}),
      el("progress", {max: d.total, value: d.n + 1})),
    el("div", {className: "quizRow"}, el("span", {className: "quizBadges"}, el("em", {className: "kind", textContent: QUIZ_TYPES[q.type] || "Quiz"}),
      el("em", {className: "quizLevel " + q.level, textContent: {easy: "Facile", normal: "Normal", hard: "Difficile"}[q.level]}),
      q.double ? el("em", {className: "double", textContent: "×2"}) : "")),
    el("h2", {className: "quizPrompt", textContent: q.prompt}),
    q.emoji ? el("p", {className: "quizEmoji", textContent: q.emoji}) : "",
    q.text ? el("p", {className: "quizText" + (q.type === "puzzle" ? " puzzle" : ""), textContent: q.text}) : ""];
}
function question(d) {
  const q = d.question, pad = answerPad(q);
  if (q.ask === "year") pad.node.replaceChildren(note(`Réglez l'année sur votre téléphone, entre ${q.min} et ${q.max}.`));
  const clock = el("div", {className: "quizClock", hidden: true}, el("i"), el("span"));
  const chips = el("div", {className: "quizPlayers"}), buzzed = el("p", {className: "quizBuzzed"});
  const status = el("p", {className: "studioStatus mut center"});
  const {bar, pause} = controls(button("Afficher la réponse", "wide", () => send("next")));
  if (q.double && !game.double) FX.burst("Finale ×2");
  game.double = q.double;
  let media = mediaNode(q, q.level, false, true);
  show(...head(d), chips, media, clock, buzzed, pad.node, status, bar);
  let holder = "", paused = false, ticked = 0;
  const worth = el("p", {className: "worth", hidden: true});
  clock.after(worth);
  // à voix haute, sauf quand un extrait ou une musique parle déjà
  if (!q.audio && !q.videos) FX.say(q.say || q.prompt, q.type === "kids");
  if (q.type === "kids") status.before(button("🔊 Relire la question", "wide", () => FX.say(q.say, true)));
  return now => {
    chips.replaceChildren(...now.players.map(p => el("span", {className: p.out || p.locked ? "out" : p.answered ? "now" : "",
      textContent: (p.out ? "👻 " : p.locked ? "✗ " : p.answered ? "✓ " : "") + `${teamName(p.team)} ${p.avatar} ${p.name}` +
        (p.streak > 2 ? ` 🔥${p.streak}` : "") + (p.lives == null || p.out ? "" : " " + "❤️".repeat(p.lives))})));
    worth.hidden = now.worth == null;
    worth.textContent = `Vaut ${now.worth} points`;
    if (now.left != null && now.left <= 5 && now.left > 0 && now.left !== ticked && !now.paused) { ticked = now.left; FX.play("tick"); }
    if (now.buzz !== holder) {
      holder = now.buzz;
      // pendant qu'un joueur répond, on coupe le son pour l'entendre
      if (holder) { media.querySelector("audio")?.pause(); FX.play("joker"); FX.burst(holder); }
      else if (!now.paused) media.querySelector("audio")?.play().catch(() => {});         // mauvaise réponse : la musique reprend
    }
    buzzed.textContent = holder ? `🔔 ${holder} répond` : now.buzzer ? "Au premier qui buzze !" : "";
    if (now.paused !== paused) {
      paused = now.paused;
      if (paused) { media.querySelector("audio")?.pause(); media.querySelector("iframe")?.remove(); }
      else {                                  // à la reprise, l'extrait et la musique reviennent
        const again = mediaNode(q, q.level, false, true);
        media.replaceWith(again);
        media = again;
      }
    }
    pause.textContent = now.paused ? "▶ Reprendre" : "⏸ Pause";
    status.textContent = now.paused ? "Partie en pause" : "";
    clock.hidden = now.left == null;
    if (now.left != null) {
      clock.firstChild.style.width = now.left / now.limit * 100 + "%";
      clock.lastChild.textContent = now.left + " s";
      clock.classList.toggle("urgent", now.left <= 5);
    }
  };
}
function reveal(d) {
  const q = d.question, pad = answerPad(q);
  pad.reveal(q.answer, null, d.counts);
  FX.play(d.players.some(p => p.win) ? "good" : "bad");
  if (d.players.some(p => p.win)) FX.confetti(50);
  const next = button("", "wide pri", () => send("next"));
  const {bar, pause} = controls(next);
  const results = el("div"), status = el("p", {className: "studioStatus mut center"});
  const standings = el("ol", {className: "quizRank race"});
  let raced = false;
  const names = d.players.filter(p => p.win).map(p => p.name);
  FX.say(`C'était ${q.title}. ` + (names.length ? "Bravo " + names.join(" et ") + " !" : "Personne n'a trouvé."));
  const shown = mediaNode(q, q.level, true);
  shown.classList.add("revealing");
  show(...head(d), shown,
    el("div", {className: "quizAnswer win"}, q.poster ? el("img", {src: q.poster, alt: ""}) : "",
      el("div", {}, el("p", {className: "verdict", textContent: q.title}), q.detail ? el("p", {className: "mut", textContent: q.detail}) : "")),
    pad.node, results, standings, status, bar);
  let drawn = "";
  return now => {
    const label = now.last ? "Voir le classement" : "Question suivante";      // l'élimination peut finir avant
    next.textContent = now.next_in == null || now.paused ? label : `${label} (${now.next_in} s)`;
    pause.hidden = !now.auto;
    pause.textContent = now.paused ? "▶ Reprendre" : "⏸ Pause";
    status.textContent = now.paused ? "Partie en pause" : "";
    const state = JSON.stringify(now.players);
    if (state === drawn) return;
    drawn = state;
    const written = now.players.filter(p => p.typed);
    results.replaceChildren(
      written.length ? el("ul", {className: "typedList"}, ...written.map(p => el("li", {className: p.win ? "ok" : "ko"},
        el("span", {textContent: `${p.win ? "✓" : "✗"} ${p.name} : ${p.typed}`}),
        !p.win && !now.buzzer ? button("Compter juste", "", () => send("accept", {name: p.name})) : ""))) : "",
      now.teams ? teamBoard(now.teams) : "");
    race(standings, now.players, raced);
    // si la télé est petite, on descend jusqu'au classement
    if (!raced) setTimeout(() => standings.isConnected && standings.scrollIntoView({block: "nearest", behavior: "smooth"}), 500);
    raced = true;
  };
}
const teamBoard = teams => el("div", {className: "teamBoard"}, ...teams.map(t => el("div", {className: "team" + t.team},
  el("span", {textContent: `${teamName(t.team)} ${t.name}`}), el("b", {textContent: t.score}))));
// les lignes partent de l'ancien classement, puis montent ou descendent à leur nouvelle place
function race(list, players, done) {
  const row = (p, score, rank, gain) => {
    const li = el("li", {className: (rank === 1 ? "first" : "") + (p.out ? " gone" : "")},
      el("span", {textContent: `${rank}. ${teamName(p.team)} ${p.avatar} ${p.name}` + (p.streak > 2 ? ` 🔥${p.streak}` : "") +
        (p.lives == null ? "" : " " + (p.out ? "👻" : "❤️".repeat(p.lives)))}),
      el("span", {className: "points"}, gain ? el("em", {className: gain < 0 ? "lost" : "", textContent: (gain > 0 ? "+" : "") + gain}) : "",
        el("b", {textContent: score})));
    li.dataset.name = p.name;
    return li;
  };
  const final = () => list.replaceChildren(...players.map(p => row(p, p.score, p.rank, p.gained)));
  if (done || FX.calm()) return final();
  const before = [...players].sort((a, b) => (b.score - b.gained) - (a.score - a.gained));
  list.replaceChildren(...before.map((p, i) => row(p, p.score - p.gained, i + 1, p.gained)));
  setTimeout(() => {
    if (!list.isConnected) return;
    const old = new Map([...list.children].map(li => [li.dataset.name, li.getBoundingClientRect().top]));
    final();
    [...list.children].forEach(li => {
      const p = players.find(x => x.name === li.dataset.name), move = old.get(p.name) - li.getBoundingClientRect().top;
      li.style.animation = "none";
      if (move) li.animate([{transform: `translateY(${move}px)`}, {transform: "none"}], {duration: 700, easing: "cubic-bezier(.3,1.2,.4,1)"});
      const total = li.querySelector("b");
      total.textContent = p.score - p.gained;
      climbFrom(total, p.score - p.gained, p.score);
    });
    if ([...old.keys()].join() !== players.map(p => p.name).join()) FX.play("joker");
  }, 1100);
}
function climbFrom(node, from, to) {
  const start = performance.now();
  const step = now => {
    const part = Math.min(1, (now - start) / 700);
    node.textContent = Math.round(from + (to - from) * part);
    if (part < 1) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}
// trois marches, dévoilées de la troisième à la première
function podium(players) {
  const steps = [1, 0, 2].filter(i => players[i]).map(i => {
    const p = players[i];
    return el("div", {className: `step place${i + 1}`}, el("span", {className: "face", textContent: p.avatar}),
      el("b", {textContent: p.name}), el("small", {textContent: p.score + " pts"}), el("i", {textContent: p.rank}));
  });
  return el("div", {className: "podium"}, ...steps);
}
const honours = d => [
  d.awards.length ? el("ul", {className: "awards"}, ...d.awards.map(a => el("li", {}, el("span", {textContent: a.icon}),
    el("div", {}, el("b", {textContent: a.badge.slice(a.icon.length + 1)}), el("small", {textContent: `${a.avatar} ${a.name}, ${a.why}`}))))) : "",
  d.recap.length ? el("ul", {className: "recap"}, ...d.recap.map(r => el("li", {}, el("span", {textContent: r.icon}),
    el("div", {}, el("small", {textContent: r.label}), el("b", {textContent: r.text}))))) : ""];
const board = (players, gains) => el("ol", {className: "quizRank"}, ...players.map(p => el("li", {className: p.rank === 1 ? "first" : ""},
  el("span", {textContent: `${p.rank}. ${teamName(p.team)} ${p.name}`}), el("b", {textContent: gains && p.gained ? `${p.score} (+${p.gained})` : p.score}))));
function end(d) {
  const winners = d.players.filter(p => p.rank === 1).map(p => p.name);
  let title = winners.length > 1 ? "Égalité : " + winners.join(", ") : `${winners[0]} gagne !`;
  if (d.teams) {
    const [red, blue] = d.teams;
    title = red.score === blue.score ? "Égalité entre les équipes !" : `Les ${(red.score > blue.score ? red : blue).name} gagnent !`;
  }
  const rematch = button("🔁 Revanche, mêmes joueurs", "wide pri", async () => {
    rematch.disabled = true;
    rematch.textContent = "Préparation des questions…";
    FX.unlock();
    await send("again");
    rematch.disabled = false;
    rematch.textContent = "🔁 Revanche, mêmes joueurs";
  });
  const headline = el("p", {className: "quizScore suspended", textContent: title});
  const rest = el("div", {className: "suspended"}, d.teams ? teamBoard(d.teams) : "", board(d.players), ...honours(d),
    el("h4", {textContent: "Classement général"}), board(d.general.map(r => ({name: r.name, rank: r.rank, score: r.points}))));
  show(headline, podium(d.players), rest,
    el("div", {className: "studioBar"}, rematch, el("p", {className: "studioStatus mut center"}),
      el("div", {className: "studioTools"}, button("Changer les réglages", "", async () => { await send("close"); leave(); }))));
  // la première marche arrive en dernier, après le tambour
  const reveal = () => {
    if (!headline.isConnected) return;
    headline.classList.remove("suspended");
    rest.classList.remove("suspended");
    FX.play("win");
    FX.confetti(150);
    FX.say(`${title} Félicitations !`);
  };
  if (FX.calm()) return reveal();
  setTimeout(() => headline.isConnected && FX.drum(1.3), 1700);
  setTimeout(reveal, 3100);
}
document.addEventListener("visibilitychange", () => { if (!document.hidden && game) { stayAwake(); poll(true); } });
load();
