"use strict";
/* quiz en famille : l'écran principal (partie sur cet appareil, ou avec les téléphones des joueurs) */
const GROUPS = [
  ["Films et séries", [["mix", "🎲", "Mélange"], ["video", "🎬", "Extraits"], ["image", "🖼️", "Image floue"], ["poster", "🧩", "Affiche"],
    ["cast", "🎭", "Acteurs"], ["intrus", "🕵️", "L'intrus"], ["story", "📖", "Résumé"], ["year", "📅", "Année"], ["order", "⏳", "Chronologie"]]],
  ["Musique et jeux", [["music", "🎵", "Musiques de films"], ["songs", "🎤", "Chansons"], ["games", "🕹️", "Jeux vidéo"]]],
  ["Pour se creuser", [["brain", "🧠", "Casse-tête"], ["rebus", "🔤", "Rébus"], ["tv", "📺", "Émissions TV"], ["plex", "🏠", "Mon Plex"]]]];
// niveau : secondes d'extrait, secondes pour que l'image se découvre, chrono
const LEVELS = {easy: {clip: 25, blur: 5, chrono: 30}, normal: {clip: 19, blur: 9, chrono: 20}, hard: {clip: 8, blur: 16, chrono: 10}};
const LEVEL_NAMES = {easy: "Facile", normal: "Normal", hard: "Difficile"};
const SLOW = ["video", "puzzle", "order", "intrus"];
const EMBED = "https://www.youtube-nocookie.com";
const quiz = {mode: "mix", players: 1, each: 10, family: false, timer: false, level: "progressive", final: true,
  multi: false, answers: "both", decades: [], countries: [], worlds: [], survival: false, teams: false, buzzer: false, sound: !/iPhone|iPad|Android/.test(navigator.userAgent)};
try { Object.assign(quiz, JSON.parse(localStorage.getItem("pn_quiz_set")) || {}); } catch (e) { /* réglages par défaut */ }
const saveSettings = () => { try { localStorage.setItem("pn_quiz_set", JSON.stringify(quiz)); } catch (e) { /* non mémorisé */ } };
let quizTicket = 0, quizClock = 0, quizTube = null, host = null;

function stopClip() { clearTimeout(quizTube?.timer); quizTube?.stage.replaceChildren(); quizTube = null; }
function stopQuiz() { quizTicket++; clearInterval(quizClock); stopClip(); stopHost(); }
$("#sheet").addEventListener("close", stopQuiz);
$("#quizBtn").onclick = () => quizSetup();
$("#studioBtn").onclick = () => location.assign("/studio");
addEventListener("message", e => {
  if (e.origin !== EMBED || !quizTube?.frame || e.source !== quizTube.frame.contentWindow) return;
  let d;
  try { d = JSON.parse(e.data); } catch (x) { return; }
  if (d.event === "onError") return quizTube.failed();
  const state = d.event === "onStateChange" ? d.info : d.info?.playerState;
  // la fin est coupée pour que YouTube n'affiche pas ses suggestions, qui donnent le titre
  if (state === 1 && !quizTube.timer) quizTube.timer = setTimeout(quizTube.over, quizTube.seconds * 1000);
  if (state === 0) quizTube.over();
});
function quizSheet(...nodes) {
  sheet(...nodes);
  $("#sheet").classList.add("quizMode");
  $("#sheet").classList.toggle("hosting", !!host);
  $("#sheet").scrollTop = 0;
}
const quizTitle = text => el("h2", {className: "showHead", textContent: text});
const waiting = () => quizSheet(quizTitle("Quiz"), el("p", {className: "quizWait", textContent: "🍿"}),
  el("p", {className: "mut center", textContent: "Préparation des questions…"}));
const failed = message => quizSheet(quizTitle("Quiz"), el("p", {textContent: message}), button("Retour", "wide", quizSetup));

/* ---------- réglages ---------- */
function segmented(key, options, changed) {
  const row = el("div", {className: "seg", role: "group"});
  row.append(...options.map(([value, label]) => {
    const b = button(label, "", () => {
      quiz[key] = value;
      [...row.children].forEach(x => x.setAttribute("aria-pressed", x === b));
      changed?.();
    });
    b.setAttribute("aria-pressed", quiz[key] === value);
    return b;
  }));
  return row;
}
function toggle(label, checked, changed) {
  const input = el("input", {type: "checkbox", checked});
  input.onchange = () => changed(input.checked);
  return el("label", {className: "sw"}, label, input);
}
const setting = (key, label, changed) => toggle(label, quiz[key], value => { quiz[key] = value; changed?.(); });
function gameTiles(changed) {
  const all = [];
  return GROUPS.map(([title, games]) => {
    const grid = el("div", {className: "games", role: "group"});
    grid.append(...games.map(([value, icon, name]) => {
      const b = button("", "game g" + (all.length % 6), () => {
        quiz.mode = value;
        all.forEach(x => x.setAttribute("aria-pressed", x === b));
        changed();
      });
      b.replaceChildren(el("span", {className: "gameIcon", textContent: icon}), el("span", {textContent: name}));
      b.setAttribute("aria-pressed", quiz.mode === value);
      all.push(b);
      return b;
    }));
    return el("section", {}, el("h4", {textContent: title}), grid);
  });
}
// grades : chaque partie ajoute ses points au compteur de l'appareil
const RANKS = [[0, "Figurant"], [1500, "Second rôle"], [5000, "Tête d'affiche"], [12000, "Réalisateur"], [25000, "Producteur"], [50000, "Légende du cinéma"]];
function xp(add = 0) {
  try {
    const total = (+localStorage.getItem("pn_xp") || 0) + add;
    if (add) localStorage.setItem("pn_xp", total);
    return total;
  } catch (e) { return add; }
}
const rankOf = total => RANKS.reduce((found, r, i) => total >= r[0] ? i : found, 0);
function rankCard() {
  const total = xp(), i = rankOf(total), next = RANKS[i + 1];
  return el("div", {className: "xp"},
    el("b", {}, el("span", {textContent: "⭐ " + RANKS[i][1]}), el("span", {textContent: pl(total, "point")})),
    el("progress", {max: next ? next[0] - RANKS[i][0] : 1, value: next ? total - RANKS[i][0] : 1}),
    el("small", {className: "mut", textContent: next ? `Encore ${next[0] - total} points pour devenir « ${next[1]} »` : "Grade maximum atteint."}));
}
function bestScore(value) {
  const key = quiz.survival ? "pn_quiz_survie" + (quiz.family ? "f" : "") :
    `pn_points_${quiz.mode}_${quiz.level}_${quiz.each}${quiz.family ? "f" : ""}${quiz.timer ? "t" : ""}`;
  try {
    const old = +localStorage.getItem(key) || 0;
    if (value !== undefined && value > old) localStorage.setItem(key, value);
    return old;
  } catch (e) { return 0; }
}
function quizSetup() {
  stopQuiz();
  stopMusic();
  const go = button("", "wide pri", guard(() => { saveSettings(); return quiz.multi ? hostStart() : quizStart(); }));
  const note = el("p", {className: "mut small"});
  const solo = el("div"), together = el("div"), fixed = el("div"), each = el("h4");
  const survival = setting("survival", "Mode survie : 3 vies, en solo", () => paint());
  const paint = () => {
    const alive = quiz.survival && !quiz.multi;
    const game = GROUPS.flatMap(g => g[1]).find(g => g[0] === quiz.mode);
    survival.hidden = quiz.multi;
    note.hidden = quiz.answers === "list";
    note.textContent = (quiz.answers === "both" ? "Écrivez le titre (points doublés) ou affichez les propositions. " : "") +
      "Accents, petites fautes et articles oubliés sont acceptés." +
      (quiz.multi ? " Les joueurs « Enfant » gardent des propositions." : "");
    together.hidden = !quiz.multi;
    fixed.hidden = alive;
    solo.hidden = quiz.multi;
    each.textContent = quiz.multi ? "Nombre de questions" : "Questions par joueur";
    go.textContent = `${game[1]} ${quiz.multi ? "Créer la partie" : alive ? "Jouer en survie" : "Jouer"}`;
  };
  solo.append(el("h4", {textContent: "Joueurs, chacun son tour"}), segmented("players", [1, 2, 3, 4, 5, 6].map(n => [n, String(n)])));
  together.append(setting("teams", "Deux équipes : Rouges et Bleus"), setting("buzzer", "Buzzer : le premier répond"));
  fixed.append(el("h4", {textContent: "Difficulté"}), segmented("level", [["progressive", "Progressif"], ["easy", "Facile"], ["normal", "Normal"], ["hard", "Difficile"]]),
    solo, each, segmented("each", [[5, "5"], [10, "10"], [20, "20"]]), setting("final", "Manche finale : points doublés"));
  quizSheet(quizTitle("Quiz"), rankCard(),
    el("h4", {textContent: "Comment répondre ?"}), segmented("multi", [[false, "Sur cet écran"], [true, "Chacun son téléphone"]], paint),
    ...gameTiles(paint),
    el("h4", {textContent: "Univers"}), filterChips(WORLDS, quiz.worlds, "🎲 Tout", 2),
    el("h4", {textContent: "Pays d'origine"}), filterChips(COUNTRIES, quiz.countries, "🌍 Tous", 3),
    el("h4", {textContent: "Époques"}), filterChips(ERAS, quiz.decades, "Toutes", 4),
    el("h4", {textContent: "Réponses"}), segmented("answers", [["both", "Au choix"], ["list", "Propositions"], ["write", "À écrire"]], paint),
    note,
    together, survival, fixed,
    setting("family", "Pour toute la famille"), setting("timer", "Chrono par question"),
    toggle("Effets sonores", !FX.muted(), value => FX.setMuted(!value)),
    button("🏆 Classement des joueurs", "wide", () => location.assign("/studio#classement")),
    el("div", {className: "quizFoot"}, go));
  paint();
}

/* ---------- ce qui fait deviner ---------- */
function quizClip(q) {
  const rules = LEVELS[q.level];
  const stage = el("div", {className: "quizStage"});
  const hint = el("p", {className: "mut small center"});
  let n = 0;
  const replay = () => button("Revoir l'extrait", "wide play", play, "play");
  const sound = button("", "", () => { quiz.sound = !quiz.sound; play(); });
  function play() {
    stopVideos();
    stopClip();
    const v = q.videos[n];
    // avec le son, l'iPhone n'autorise pas le démarrage automatique : il faut toucher la vidéo
    const frame = el("iframe", {title: "Extrait à deviner", allow: "autoplay; encrypted-media",
      referrerPolicy: "strict-origin-when-cross-origin",
      src: `${EMBED}/embed/${encodeURIComponent(v.key)}?autoplay=1&mute=${quiz.sound ? 0 : 1}&playsinline=1&controls=0` +
        `&disablekb=1&fs=0&rel=0&iv_load_policy=3&enablejsapi=1&hl=fr&start=${v.start}&end=${v.start + rules.clip + 1}`});
    frame.onload = () => frame.contentWindow?.postMessage(JSON.stringify({event: "listening", id: 1}), EMBED);
    quizTube = {frame, stage, timer: 0, seconds: rules.clip, over: () => { stopClip(); stage.append(replay()); },
      failed: () => { if (n + 1 < q.videos.length) { n++; play(); } }};
    stage.replaceChildren(el("div", {className: "player quizFrame"}, frame));
    sound.textContent = quiz.sound ? "🔊 Son activé" : "🔇 Activer le son";
    sound.className = quiz.sound ? "" : "pri";
    hint.textContent = quiz.sound ? "Si la vidéo ne démarre pas, touche ▶ au milieu de l'image." : "";
  }
  const tools = el("div", {className: "quizTools"}, sound, button("Revoir", "", play));
  if (q.videos.length > 1) tools.append(button("Autre extrait", "", () => { n = (n + 1) % q.videos.length; play(); }));
  return {nodes: [stage, tools, hint], play};
}
function shot(q) {
  const picked = picture(q.image, "quizImage");
  const box = el("div", {className: "quizShot" + (q.tiles ? " tiled" : "")}, picked);
  if (q.tiles) {
    // l'affiche se découvre case par case, dans un ordre différent à chaque fois
    const cells = [...Array(24).keys()].sort(() => Math.random() - .5);
    box.append(el("div", {className: "tiles"}, ...cells.map(rank => {
      const cell = el("i");
      cell.style.animationDelay = (rank + 1) * LEVELS[q.level].blur / 16 + "s";
      return cell;
    })));
  } else if (q.type === "image") {
    picked.classList.add("blur");
    picked.style.animationDuration = LEVELS[q.level].blur + "s";
  }
  return box;
}
function quizMedia(q) {
  const clip = q.videos ? quizClip(q) : null;
  const disc = el("div", {className: "quizDisc"});
  // au premier morceau, l'iPhone peut exiger un toucher : pas de message dans ce cas
  const listen = auto => { stopMusic(); player.src = q.audio; player.play().catch(() => { if (!auto) toast("Lecture impossible"); }); };
  if (q.audio) disc.append(el("div", {className: "bars", ariaHidden: "true"}, ...Array.from({length: 7}, () => el("i"))),
    button("Écouter l'extrait", "wide play", () => listen(), "play"));
  const node = el("div", {},
    clip ? el("div", {className: "quizClip"}, ...clip.nodes) : "",
    q.emoji ? el("p", {className: "quizEmoji", textContent: q.emoji}) : "",
    q.image ? shot(q) : "",
    q.text ? el("p", {className: "quizText" + (q.type === "puzzle" ? " puzzle" : ""), textContent: q.text}) : "",
    q.people ? el("div", {className: "quizPeople" + (q.people.length > 3 ? " four" : "")}, ...q.people.map(p => el("span", {className: "actor"},
      picture(p.photo, "", "") || el("span", {className: "initial", textContent: p.name[0]}), el("b", {textContent: p.name})))) : "",
    q.audio ? disc : "");
  return {node,
    start() { if (q.audio) listen(true); if (clip) clip.play(); },
    reveal() {
      stopMusic();
      stopClip();
      node.querySelector(".quizClip")?.remove();
      node.querySelector(".quizImage")?.classList.remove("blur");
      node.querySelector(".tiles")?.remove();
    }};
}
const quizBadges = q => el("span", {className: "quizBadges"}, el("em", {className: "kind", textContent: QUIZ_TYPES[q.type] || "Quiz"}),
  el("em", {className: "quizLevel " + q.level, textContent: LEVEL_NAMES[q.level]}), q.double ? el("em", {className: "double", textContent: "×2"}) : "");
const reportButton = q => {
  const b = button("Signaler cette question (ne plus la voir)", "report", guard(async () => {
    await api("/api/quiz/report", {key: q.key});
    b.textContent = "Signalée : elle ne reviendra plus.";
    b.disabled = true;
  }));
  return b;
};
const announceFinale = (q, previous) => { if (q.double && !previous?.double) { FX.play("combo"); FX.burst("Finale ×2"); } };

/* ---------- partie sur cet appareil ---------- */
async function quizStart() {
  FX.unlock();
  FX.prime(player);               // pour que la première musique parte toute seule
  stopQuiz();
  const ticket = quizTicket;
  waiting();
  const players = quiz.survival ? 1 : quiz.players;
  let d;
  try {
    d = await api("/api/quiz?" + new URLSearchParams(quiz.survival ? {mode: quiz.mode, count: 30, family: quiz.family ? 1 : 0, level: "progressive", players: 1, free: quiz.answers === "list" ? 0 : 1, decades: quiz.decades.join(), countries: quiz.countries.join(), worlds: quiz.worlds.join()}
      : {mode: quiz.mode, count: quiz.each * players, family: quiz.family ? 1 : 0, level: quiz.level, players, final: quiz.final ? 1 : 0,
        free: quiz.answers === "list" ? 0 : 1, decades: quiz.decades.join(), countries: quiz.countries.join(), worlds: quiz.worlds.join()}));
  } catch (e) {
    if (ticket === quizTicket) failed(e.message);
    return;
  }
  if (ticket !== quizTicket || !$("#sheet").open) return;
  // chaque joueur a le même nombre de questions
  const total = d.questions.length - d.questions.length % players || d.questions.length;
  const zero = () => Array(players).fill(0);
  await FX.countdown();
  if (ticket !== quizTicket || !$("#sheet").open) return;
  quizAsk({list: d.questions.slice(0, total), n: 0, scores: zero(), hits: zero(), streaks: zero(), best: 0,
    jokers: Array(players).fill(1), lives: quiz.survival ? 3 : null, found: []});
}
const multiplier = streak => streak >= 5 ? 3 : streak >= 3 ? 2 : 1;
function quizAsk(game) {
  const {list, n, scores, hits, streaks, jokers, found} = game;
  const q = list[n], who = n % scores.length, ticket = quizTicket, began = Date.now();
  stopMusic();
  stopClip();
  const result = el("div"), clock = el("div", {className: "quizClock", hidden: true}, el("i"), el("span"));
  const media = quizMedia(q);
  const both = q.free && quiz.answers === "both";
  let listed = false;                       // au choix : propositions affichées, donc sans bonus
  let pad = answerPad(both ? {...q, both} : q, value => answer(value), () => {
    listed = true;
    FX.play("tap");
    const shown = answerPad({...q, free: false}, value => answer(value));
    pad.node.replaceWith(shown.node);
    pad = shown;
    joker.textContent = "✨ 50/50";
  });
  const chips = el("div", {className: "quizPlayers"});
  const paint = () => chips.replaceChildren(...scores.map((s, i) => el("span", {className: i === who ? "now" : "",
    textContent: scores.length > 1 ? `J${i + 1} · ${s}` : pl(s, "point")})));
  const heading = () => (game.lives == null ? `Question ${n + 1} sur ${list.length}` : `Survie, question ${n + 1} ` +
    "❤️".repeat(game.lives) + "🖤".repeat(3 - game.lives));
  const count = el("span", {textContent: heading()});
  const combo = el("p", {className: "quizCombo", textContent: streaks[who] > 1 ? `🔥 ${streaks[who]} d'affilée` +
    (multiplier(streaks[who] + 1) > 1 ? `, prochaine réponse ×${multiplier(streaks[who] + 1)}` : "") : ""});
  // le joker retire la moitié des mauvaises réponses, une fois par joueur
  const joker = button("✨ 50/50", "joker", () => {
    jokers[who] = 0;
    joker.hidden = true;
    FX.play("joker");
    if (q.free && !listed) return pad.showHint(q.hint);
    const wrong = q.choices.map((c, i) => i).filter(i => i !== q.answer).sort(() => Math.random() - .5);
    pad.hide(wrong.slice(0, Math.ceil(wrong.length / 2)));
  });
  if (q.free) joker.textContent = "💡 Indice";
  joker.hidden = !jokers[who] || !!q.ask;
  paint();
  async function answer(picked) {
    clearInterval(quizClock);
    const written = q.free && !listed;
    let win = !written && quizCorrect(q, picked);
    if (written) {
      // le temps écoulé envoie ce qui est déjà écrit
      picked = picked ?? (pad.input.value.trim() || null);
      pad.lock();
      if (picked) {
        try { win = (await api("/api/quiz/check", {answer: picked, accept: q.accept})).ok; } catch (e) { toast(e.message); }
        if (ticket !== quizTicket) return;
      }
    }
    const before = streaks[who];
    streaks[who] = win ? streaks[who] + 1 : 0;
    game.best = Math.max(game.best, streaks[who]);
    // 100 points, jusqu'à 100 de plus pour la rapidité, multipliés par les séries et la finale
    const gained = win ? (100 + Math.max(0, Math.round(100 * (1 - (Date.now() - began) / 20000)))) * multiplier(streaks[who]) * (q.double ? 2 : 1) * (written && both ? 2 : 1) : 0;
    scores[who] += gained;
    hits[who] += win ? 1 : 0;
    if (!win && game.lives != null) game.lives--;
    const record = {q, who, win};
    found.push(record);
    paint();
    joker.hidden = true;
    combo.textContent = "";
    count.textContent = heading();
    pad.reveal(q.answer, picked, null, win);
    clock.hidden = true;
    media.reveal();
    if (win) {
      const hot = multiplier(streaks[who]);
      FX.play(hot > 1 ? "combo" : "good");
      FX.confetti(30 * hot);
      FX.burst(hot > 1 ? `🔥 ×${hot}` : `+${gained}`, "good");
    } else {
      FX.play("bad");
      FX.burst(picked === null ? "⏰" : game.lives === 0 ? "💀" : "❌", "bad");
    }
    const last = n + 1 >= list.length || game.lives === 0;
    // réponse écrite refusée à tort : on peut la compter juste
    const override = !win && written && picked ? button("C'était juste : compter les points", "wide", () => {
      override.remove();
      streaks[who] = before + 1;
      const points = 100 * multiplier(streaks[who]) * (q.double ? 2 : 1) * (both ? 2 : 1);
      scores[who] += points;
      hits[who]++;
      record.win = true;
      if (game.lives != null && game.lives < 3) game.lives++;
      paint();
      count.textContent = heading();
      FX.play("good");
      FX.burst(`+${points}`, "good");
      pad.input.className = "freeInput right";
      const verdict = result.querySelector(".quizAnswer");
      verdict.className = "quizAnswer win";
      verdict.querySelector(".verdict").textContent = `Compté juste : +${points}`;
      const next = result.querySelector(".quizFoot button");
      if (n + 1 < list.length) { next.textContent = "Question suivante"; next.onclick = () => { game.n++; quizAsk(game); }; }
    }) : "";
    result.replaceChildren(
      el("div", {className: "quizAnswer " + (win ? "win" : "lose")}, q.poster ? picture(q.poster, "", "") : "",
        el("div", {}, el("p", {className: "verdict", textContent: win ? streaks[who] > 2 ? `${streaks[who]} d'affilée !` : "Bien joué !"
            : picked === null ? "Temps écoulé." : "Raté."}),
          el("b", {textContent: q.title}), q.detail ? el("p", {className: "mut small", textContent: q.detail}) : "",
          win ? el("p", {className: "quizGain", textContent: `+${gained} points`}) : "")),
      override, reportButton(q),
      el("div", {className: "quizFoot"}, button(last ? "Voir le résultat" : "Question suivante", "wide pri",
        () => last ? quizEnd(game) : (game.n++, quizAsk(game)))));
    $("#sheet").scrollTo({top: $("#sheet").scrollHeight, behavior: "smooth"});
  }
  quizSheet(el("div", {className: "quizTop"}, count, el("progress", {max: list.length, value: n + 1})),
    el("div", {className: "quizRow"}, chips, quizBadges(q)),
    el("div", {className: "quizTools2"}, combo, joker),
    el("h3", {className: "quizPrompt", textContent: q.prompt}),
    media.node, clock, pad.node, result);
  announceFinale(q, list[n - 1]);
  media.start();
  clearInterval(quizClock);
  if (quiz.timer) {
    const limit = LEVELS[q.level].chrono + (SLOW.includes(q.type) ? 10 : 0), [bar, label] = clock.children;
    let left = limit;
    const show = () => {
      bar.style.width = left / limit * 100 + "%";
      label.textContent = left + " s";
      clock.classList.toggle("urgent", left <= 5);
    };
    clock.hidden = false;
    show();
    quizClock = setInterval(() => {
      if (ticket !== quizTicket) return clearInterval(quizClock);
      left--;
      show();
      if (left <= 0) { clearInterval(quizClock); answer(null); } else if (left <= 5) FX.play("tick");
    }, 1000);
  }
}
function quizEnd({list, scores, hits, found, best, lives}) {
  stopMusic();
  stopClip();
  const alone = scores.length === 1, top = Math.max(...scores), each = list.length / scores.length;
  const old = alone ? bestScore() : 0, before = rankOf(xp());
  if (alone) bestScore(scores[0]);
  const total = xp(alone ? scores[0] : top), up = rankOf(total) > before;
  const record = alone && scores[0] > old;
  const winners = scores.map((s, i) => s === top ? i + 1 : 0).filter(Boolean);
  const ranking = scores.map((s, i) => ({s, i})).sort((a, b) => b.s - a.s);
  const big = el("p", {className: "quizScore"});
  quizSheet(quizTitle(lives === 0 ? "Partie terminée" : "Résultat"),
    el("p", {className: "quizWait", textContent: record || !alone ? "🏆" : hits[0] >= found.length / 2 ? "🎉" : "🍿"}), big,
    alone ? el("p", {className: "center", textContent: `${hits[0]} bonne${hits[0] > 1 ? "s" : ""} réponse${hits[0] > 1 ? "s" : ""} sur ${lives == null ? each : found.length}` +
        (best > 1 ? `, meilleure série : ${best}` : "")}) : "",
    alone ? el("p", {className: "mut center", textContent: record ? "Nouveau record sur cet appareil !" : `Record à battre : ${old} points.`})
      : el("ol", {className: "quizRank"}, ...ranking.map(({s, i}) => el("li", {className: s === top ? "first" : ""},
        el("span", {textContent: `${["🥇", "🥈", "🥉"][ranking.findIndex(r => r.s === s)] || "🎬"} Joueur ${i + 1} (${hits[i]}/${each})`}),
        el("b", {textContent: s})))),
    rankCard(),
    el("div", {className: "quizFoot two"}, button("Rejouer", "wide pri", guard(quizStart)), button("Changer de jeu", "wide", quizSetup)),
    el("h4", {textContent: "Les réponses"}),
    el("ul", {className: "quizRecap"}, ...found.map(({q, who, win}) => el("li", {},
      el("span", {className: win ? "ok" : "ko", textContent: win ? "✓" : "✗"}), el("span", {textContent: q.title}),
      alone ? "" : el("small", {className: "mut", textContent: "J" + (who + 1)})))));
  if (alone) FX.climb(big, scores[0], scores[0] > 1 ? " points" : " point");
  else big.textContent = winners.length > 1 ? "Égalité !" : `Le joueur ${winners[0]} gagne !`;
  if (record || up || !alone) {
    FX.play("win");
    FX.confetti(120);
    if (up) FX.burst("⭐ " + RANKS[rankOf(total)][1]);
  }
}

/* ---------- avec les téléphones : cet écran montre les questions ---------- */
function stopHost() {
  if (!host) return;
  clearTimeout(host.timer);
  api("/api/room/close", {code: host.code}).catch(() => {});
  host = null;
}
async function hostStart() {
  FX.unlock();
  stopQuiz();
  const ticket = quizTicket;
  waiting();
  let d;
  try {
    d = await api("/api/room", {mode: quiz.mode, each: quiz.each, family: quiz.family, level: quiz.level, timer: quiz.timer,
      teams: quiz.teams, buzzer: quiz.buzzer, final: quiz.final, answers: quiz.answers, decades: quiz.decades, countries: quiz.countries, worlds: quiz.worlds});
  } catch (e) {
    if (ticket === quizTicket) failed(e.message);
    return;
  }
  if (ticket !== quizTicket || !$("#sheet").open) return api("/api/room/close", {code: d.code});
  host = {code: d.code, version: -1, shown: "", timer: 0, previous: null};
  hostShow(d);
  hostPoll();
}
function hostPoll() {
  const game = host;
  if (!game) return;
  clearTimeout(game.timer);
  game.timer = setTimeout(async () => {
    try {
      const d = await api("/api/room?code=" + game.code);
      if (host === game) hostShow(d);
    } catch (e) {
      if (host !== game) return;
      toast(e.message);
      if (e.message === "Cette partie est terminée.") return quizSetup();
    }
    if (host === game) hostPoll();
  }, 700);
}
const hostNext = d => guard(async () => {
  const game = host, next = await api("/api/room/next", {code: d.code, phase: d.phase, n: d.n});
  if (game && host === game) hostShow(next);
});
function hostShow(d) {
  if (d.version < host.version) return;           // réponse arrivée en retard
  host.version = d.version;
  const key = d.phase + d.n;
  if (key !== host.shown) {
    const was = host.shown;
    host.shown = key;
    if (d.phase === "lobby") hostLobby(d);
    else if (d.phase === "question") hostQuestion(d);
    else if (d.phase === "reveal") {
      if (was !== "question" + d.n) hostQuestion(d);
      hostReveal(d);
    } else hostEnd(d);
  }
  host.update?.(d);
}
const teamName = i => ["🔴", "🔵"][i] ?? "";
function hostLobby(d) {
  // avec un tunnel Cloudflare, le QR code mène à l'adresse publique, valable partout
  const base = d.public || location.origin;
  const url = `${base}/jouer?code=${d.code}`;
  const qr = qrcode(0, "M");
  qr.addData(url);
  qr.make();
  const list = el("div", {className: "quizPlayers big"});
  const go = button("Lancer la partie", "wide pri", async () => {
    go.disabled = true;
    await FX.countdown();
    hostNext(d)();
  });
  quizSheet(quizTitle("Rejoignez la partie"),
    el("div", {className: "hostJoin"},
      el("img", {className: "hostQr", src: qr.createDataURL(8, 16), alt: "QR code de la partie"}),
      el("div", {}, el("p", {textContent: d.public ? "Scannez avec votre téléphone, où que vous soyez, ou ouvrez"
          : "Scannez avec votre téléphone, sur le même Wi-Fi, ou ouvrez"}),
        el("p", {className: "hostUrl", textContent: `${base.replace(/^https?:\/\//, "")}/jouer`}),
        el("p", {className: "hostCode", textContent: d.code}),
        d.public ? button("Copier l'invitation", "", guard(async () => {
          if (navigator.share) return navigator.share({title: "Quiz", url}).catch(() => {});
          await navigator.clipboard.writeText(url);
          toast("Lien copié : envoyez-le aux joueurs.");
        })) : "")),
    d.problem ? el("p", {className: "mut small center", textContent: d.problem}) : "",
    list, el("div", {className: "quizFoot"}, go));
  let joined = 0;
  host.update = now => {
    if (now.players.length > joined) FX.play("tap");
    joined = now.players.length;
    list.replaceChildren(...now.players.map(p => button(`${teamName(p.team)} ${p.junior ? "🧒 " : ""}${p.name} ✕`.trim(), "chipPlayer",
      guard(async () => hostShow(await api("/api/room/kick", {code: d.code, name: p.name}))))));
    go.disabled = !now.players.length;
    go.textContent = now.players.length ? `Lancer la partie (${pl(now.players.length, "joueur")})` : "En attente des joueurs…";
  };
}
function hostQuestion(d) {
  stopMusic();
  stopClip();
  const q = d.question, media = quizMedia(q), pad = answerPad(q);
  const clock = el("div", {className: "quizClock", hidden: true}, el("i"), el("span"));
  const chips = el("div", {className: "quizPlayers"}), foot = el("div", {className: "quizFoot"});
  const buzzed = el("p", {className: "quizBuzzed"});
  foot.append(button("Afficher la réponse", "wide", hostNext(d)));
  const result = el("div");
  quizSheet(el("div", {className: "quizTop"},
      el("span", {textContent: `Question ${d.n + 1} sur ${d.total} · code ${d.code}`}),
      el("progress", {max: d.total, value: d.n + 1})),
    el("div", {className: "quizRow"}, chips, quizBadges(q)),
    el("h3", {className: "quizPrompt", textContent: q.prompt}),
    media.node, clock, buzzed, pad.node, result, foot);
  if (d.phase === "question") announceFinale(q, host.previous);
  host.previous = q;
  host.screen = {media, pad, clock, buzzed, result, foot};
  let holder = "";
  host.update = now => {
    if (now.phase !== "question") return;
    chips.replaceChildren(...now.players.map(p => el("span", {className: p.answered && !p.locked ? "now" : p.locked ? "out" : "",
      textContent: (p.locked ? "✗ " : p.answered ? "✓ " : "") + teamName(p.team) + " " + p.name})));
    if (now.buzz !== holder) {
      holder = now.buzz;
      // pendant qu'un joueur répond, on coupe le son pour l'entendre
      if (holder) { player.pause(); FX.play("joker"); FX.burst(holder); }
    }
    buzzed.textContent = holder ? `🔔 ${holder} répond` : now.buzzer ? "Au premier qui buzze !" : "";
    clock.hidden = now.left == null;
    if (now.left != null) {
      clock.firstChild.style.width = now.left / now.limit * 100 + "%";
      clock.lastChild.textContent = now.left + " s";
      clock.classList.toggle("urgent", now.left <= 5);
    }
  };
  if (d.phase === "question") media.start();
}
function hostReveal(d) {
  const {media, pad, clock, buzzed, result, foot} = host.screen, q = d.question;
  host.update = null;
  media.reveal();
  clock.hidden = true;
  buzzed.textContent = "";
  pad.reveal(q.answer, null, d.counts);
  FX.play(d.players.some(p => p.win) ? "good" : "bad");
  if (d.players.some(p => p.win)) FX.confetti(50);
  const last = d.n + 1 >= d.total;
  result.replaceChildren(
    el("div", {className: "quizAnswer win"}, q.poster ? picture(q.poster, "", "") : "",
      el("div", {}, el("p", {className: "verdict", textContent: q.title}), q.detail ? el("p", {className: "mut small", textContent: q.detail}) : "")),
    ...hostResults(d), reportButton(q));
  foot.replaceChildren(button(last ? "Voir le classement" : "Question suivante", "wide pri", hostNext(d)));
  $("#sheet").scrollTo({top: $("#sheet").scrollHeight, behavior: "smooth"});
}
// les scores après la question, avec les réponses écrites et de quoi en repêcher une
function hostResults(d) {
  const written = d.players.filter(p => p.typed);
  const accept = name => guard(async () => {
    const game = host, next = await api("/api/room/accept", {code: d.code, n: d.n, name});
    if (!game || host !== game || !host.screen) return;
    host.screen.result.querySelector(".hostResults").replaceWith(hostResults(next)[0]);
  });
  return [el("div", {className: "hostResults"},
    written.length ? el("ul", {className: "typedList"}, ...written.map(p => el("li", {className: p.win ? "ok" : "ko"},
      el("span", {textContent: `${p.win ? "✓" : "✗"} ${p.name} : ${p.typed}`}),
      !p.win && !d.buzzer ? button("Compter juste", "", accept(p.name)) : ""))) : "",
    d.teams ? teamBoard(d.teams) : "", hostBoard(d.players, true))];
}
const teamBoard = teams => el("div", {className: "teamBoard"}, ...teams.map(t => el("div", {className: "team" + t.team},
  el("span", {textContent: `${teamName(t.team)} ${t.name}`}), el("b", {textContent: t.score}))));
const hostBoard = (players, gains) => el("ol", {className: "quizRank"}, ...players.map(p => el("li", {className: p.rank === 1 ? "first" : ""},
  el("span", {textContent: `${p.rank}. ${teamName(p.team)} ${p.name}`}), el("b", {textContent: gains && p.gained ? `${p.score} (+${p.gained})` : p.score}))));
function hostEnd(d) {
  stopMusic();
  stopClip();
  host.update = null;
  const winners = d.players.filter(p => p.rank === 1).map(p => p.name);
  let title = winners.length > 1 ? "Égalité : " + winners.join(", ") : `${winners[0]} gagne !`;
  if (d.teams) {
    const [red, blue] = d.teams;
    title = red.score === blue.score ? "Égalité entre les équipes !" : `Les ${(red.score > blue.score ? red : blue).name} gagnent !`;
  }
  quizSheet(quizTitle("Classement"), el("p", {className: "quizWait", textContent: "🏆"}),
    el("p", {className: "quizScore", textContent: title}), d.teams ? teamBoard(d.teams) : "", hostBoard(d.players),
    el("div", {className: "quizFoot two"}, button("Nouvelle partie", "wide pri", guard(hostStart)), button("Changer de jeu", "wide", quizSetup)));
  FX.play("win");
  FX.confetti(150);
}
