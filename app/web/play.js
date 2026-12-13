"use strict";
// la page des joueurs : elle n'a besoin d'aucun mot de passe et ne voit que la partie en cours
const root = document.querySelector("#play");
const code = new URLSearchParams(location.search).get("code") || "";
let me = null, media = {}, drawn = "", celebrated = "", timer = 0, pad = null, padN = -1;
let seenPhase = "", holdUntil = 0, finale = "", last = null;
const EMOJIS = ["👏", "😂", "😮", "😭", "🔥", "❤️", "👎", "🎉"];
try {
  const saved = JSON.parse(localStorage.getItem("pn_play"));
  if (saved && (!code || saved.code === code)) me = saved;
} catch (e) { /* navigation privée : il faudra se réinscrire après un rechargement */ }

function el(tag, props = {}, ...kids) {
  const e = Object.assign(document.createElement(tag), props);
  e.append(...kids);
  return e;
}
async function call(path, body) {
  const r = await fetch(path, body === undefined ? {cache: "no-store"} : {method: "POST",
    headers: {"X-Requested-With": "plexnettoyeur"}, body: JSON.stringify(body)});
  const d = await r.json();
  if (!r.ok) throw new Error(d.error || r.status);
  return d;
}
function forget() {
  me = null;
  try { localStorage.removeItem("pn_play"); } catch (e) { /* rien à effacer */ }
}
// deux ou trois choix exclusifs, avec leur valeur
function pick(options, start) {
  const row = el("div", {className: "seg", role: "group"});
  row.value = start;
  row.append(...options.map(([value, label]) => {
    const b = el("button", {type: "button", textContent: label});
    b.setAttribute("aria-pressed", value === start);
    b.onclick = () => { row.value = value; [...row.children].forEach(x => x.setAttribute("aria-pressed", x === b)); };
    return b;
  }));
  return row;
}
function join(message = "") {
  clearTimeout(timer);
  drawn = "";
  delete root.dataset.question;
  const number = el("input", {id: "code", inputMode: "numeric", maxLength: 6, value: code, required: true, placeholder: "Code de la partie"});
  const name = el("input", {id: "name", maxLength: 16, required: true, placeholder: "Ton prénom", autocomplete: "given-name"});
  const profile = pick([[true, "🧒 Enfant"], [false, "🧑 Grand"]], false);
  const teams = el("div");
  const where = pick([[false, "📺 Je vois l'écran"], [true, "🌍 Je suis loin"]], false);
  const known = el("div", {className: "knownPlayers"});
  const faces = el("div", {className: "avatars", role: "group"});
  let avatar = "";
  try { avatar = localStorage.getItem("pn_play_avatar") || ""; } catch (e) { /* navigation privée */ }
  const choose = face => {
    avatar = face;
    [...faces.children].forEach(b => b.setAttribute("aria-pressed", b.textContent === face));
  };
  try { name.value = localStorage.getItem("pn_play_name") || ""; } catch (e) { /* navigation privée */ }
  let team = null;
  const look = async () => {
    team = null;
    teams.replaceChildren();
    known.replaceChildren();
    faces.replaceChildren();
    if (number.value.length < 4) return;
    try {
      const d = await call("/api/play/peek?code=" + encodeURIComponent(number.value));
      known.replaceChildren(...d.known.map(n => {
        const b = el("button", {type: "button", textContent: n});
        b.textContent = `${d.mine[n] || ""} ${n}`.trim();
        b.onclick = () => { name.value = n; if (d.mine[n]) choose(d.mine[n]); };
        return b;
      }));
      faces.replaceChildren(...d.avatars.map(face => {
        const b = el("button", {type: "button", textContent: face, className: d.taken.includes(face) ? "taken" : ""});
        b.onclick = () => choose(face);
        return b;
      }));
      choose(avatar);
      if (d.teams) {
        team = pick(d.teams.map((n, i) => [i, ["🔴", "🔵"][i] + " " + n]), d.suggest);
        teams.replaceChildren(el("p", {className: "playNote", textContent: "Ton équipe"}), team);
      }
    } catch (e) { form.querySelector(".playNote").textContent = e.message; }
  };
  number.onchange = look;
  const form = el("form", {}, el("h1", {textContent: "🎬 Quiz"}), el("p", {className: "playNote", textContent: message}),
    number, known, name, faces, el("p", {className: "playNote", textContent: "Enfant : moins de réponses proposées."}), profile,
    el("p", {className: "playNote", textContent: "Loin de l'écran : images, extraits et musiques arrivent sur ton téléphone."}), where, teams,
    el("button", {className: "wide pri", textContent: "Rejoindre"}),
    el("p", {className: "playNote"}, el("a", {className: "playStudio", href: "/studio", textContent: "Créer une partie (organisateur)"})));
  form.onsubmit = async e => {
    e.preventDefault();
    FX.unlock();
    try {
      const d = await call("/api/play/join", {code: number.value.trim(), name: name.value, junior: profile.value, remote: where.value, team: team?.value, avatar});
      me = {code: number.value.trim(), token: d.token};
      try {
        localStorage.setItem("pn_play", JSON.stringify(me));
        localStorage.setItem("pn_play_name", name.value.trim());
        localStorage.setItem("pn_play_avatar", avatar);
      } catch (x) { /* voir plus haut */ }
      stayAwake();
      poll();
    } catch (err) { form.querySelector(".playNote").textContent = err.message; }
  };
  root.replaceChildren(form);
  look();
}
const board = (rows, name) => el("ol", {className: "quizRank"}, ...rows.map(r => el("li", {className: r.name === name ? "first" : ""},
  el("span", {textContent: `${r.rank}. ${["🔴 ", "🔵 "][r.team] || ""}${r.avatar || ""} ${r.name}` +
    (r.streak > 2 ? ` 🔥${r.streak}` : "") + (r.out ? " 👻" : "")}), el("b", {textContent: r.score}))));
// la barre de réactions : les emojis s'envolent sur le grand écran
const reactions = () => el("div", {className: "reactBar", role: "group"}, ...EMOJIS.map(emoji => {
  const b = el("button", {type: "button", textContent: emoji});
  b.setAttribute("aria-label", "Envoyer " + emoji);
  b.onclick = () => {
    navigator.vibrate?.(20);
    call("/api/play/react", {...me, emoji}).catch(() => {});
    b.classList.remove("sent");
    void b.offsetWidth;                       // relance l'animation
    b.classList.add("sent");
  };
  return b;
}));
const hearts = d => d.lives == null ? "" : d.out ? " 👻" : " " + "❤️".repeat(d.lives);
const teamBoard = teams => el("div", {className: "teamBoard"}, ...teams.map(t => el("div", {className: "team" + t.team},
  el("span", {textContent: `${["🔴", "🔵"][t.team]} ${t.name}`}), el("b", {textContent: t.score}))));
const send = (path, d, more) => call(path, {...me, n: d.n, ...more}).then(poll, () => { drawn = ""; });

function celebrate(d) {
  // une seule fête par question et par partie, même si l'affichage est redessiné
  const moment = d.phase + d.n;
  if (moment === celebrated) return;
  celebrated = moment;
  if (d.phase === "reveal") {
    FX.play(d.win ? d.streak > 2 ? "combo" : "good" : "bad");
    if (d.win) FX.confetti(d.streak > 2 ? 110 : 70);
    FX.burst(d.win ? d.streak > 2 ? `🔥 +${d.gained}` : `+${d.gained}` : d.gained < 0 ? `${d.gained}` : "❌", d.win ? "good" : "bad");
    // chaque issue a sa vibration (Android ; l'iPhone ne laisse pas une page vibrer)
    navigator.vibrate?.(d.out ? [400, 100, 400] : d.win ? d.streak > 2 ? [60, 30, 60, 30, 60] : [40, 40, 40] : 200);
  }
  if (d.phase === "bet") navigator.vibrate?.(30);
  if (d.phase === "question" && d.question.double) FX.burst("Finale ×2");
  if (d.phase === "end") {
    navigator.vibrate?.(d.rank === 1 ? [100, 50, 100, 50, 300] : 80);
    if (d.rank === 1) { FX.play("win"); FX.confetti(120); }
  }
}
const timeText = d => (d.left == null ? "" : d.left + " s") + (d.worth == null ? "" : `, vaut ${d.worth}`);
function draw(d) {
  last = d;
  const clock = root.querySelector(".playClock");
  if (clock) clock.textContent = timeText(d);
  const intro = d.phase === "question" && d.wait > 0 && !!d.question.round;
  // le même suspense que sur le grand écran : la réponse n'arrive pas avant le tambour
  const phase = d.phase + d.n;
  if (d.phase === "reveal" && seenPhase === "question" + d.n && !FX.calm()) {
    holdUntil = Date.now() + 1400;
    drawn = "";
    delete root.dataset.question;
    root.replaceChildren(el("p", {className: "quizWait", textContent: "🥁"}), el("p", {className: "playNote", textContent: "Et la réponse est…"}));
    setTimeout(() => { holdUntil = 0; if (me && last) draw(last); }, 1450);
  }
  seenPhase = phase;
  if (Date.now() < holdUntil) return;
  // on ne redessine que si quelque chose change, pour ne pas perdre un curseur ou un ordre en cours
  const key = [intro, d.stake, d.out, d.lives, d.question?.free, d.paused, d.next_in, d.phase, d.n, d.picked, d.hidden, d.half, d.thief, d.stealing, d.locked, d.buzz, d.mine, d.win, d.score,
    d.phase === "question" ? "" : d.players].join();
  if (key === drawn) return;
  drawn = key;
  // à la fin, le téléphone attend que le podium ait fini de se dévoiler sur le grand écran
  if (d.phase === "end" && finale !== me.code + d.n && !FX.calm()) {
    finale = me.code + d.n;
    holdUntil = Date.now() + 3200;
    drawn = "";
    root.replaceChildren(el("p", {className: "quizWait", textContent: "🥁"}), el("p", {className: "playNote", textContent: "Regarde le podium…"}));
    setTimeout(() => { holdUntil = 0; if (me && last) draw(last); }, 3250);
    return;
  }
  if (d.phase === "lobby") finale = "";
  celebrate(d);
  if (d.phase !== "question" && d.phase !== "reveal") delete root.dataset.question;
  const q = d.question;
  const head = el("div", {className: "playHead"}, el("b", {textContent: `${["🔴 ", "🔵 "][d.team] ?? ""}${d.avatar} ${d.name}${hearts(d)}`}),
    el("span", {textContent: (d.streak > 2 ? `🔥${d.streak}  ` : "") + d.score + " pts"}));
  if (d.phase === "lobby")
    return root.replaceChildren(head, el("p", {className: "quizWait", textContent: "🍿"}),
      el("p", {className: "playNote", textContent: "Tu es dans la partie. Regarde l'écran principal."}),
      d.profile ? el("p", {className: "playNote", textContent:
        `Ton total : ${d.profile.points} points, ${d.profile.rank}${d.profile.rank === 1 ? "er" : "e"} au classement.`}) : "",
      reactions());
  if (d.phase === "bet") {
    const amount = part => Math.floor(d.score * part / 100);
    const names = {0: "Rien", 25: "Un quart", 50: "La moitié", 100: "Tout !"};
    return root.replaceChildren(head, el("h2", {textContent: "💰 Dernière question : ta mise ?"}),
      el("p", {className: "playNote", textContent: `Bonne réponse : tu gagnes la mise. Raté : tu la perds. (${QUIZ_TYPES[d.next_type] || "Quiz"})`}),
      el("p", {className: "playClock", textContent: timeText(d)}),
      d.out ? el("p", {className: "playNote", textContent: "👻 Tu es éliminé : encourage les autres !"}) :
      el("div", {className: "bets"}, ...d.stakes.map(part => {
        const b = el("button", {type: "button", className: d.stake === part ? "chosen" : "", disabled: d.stake != null},
          el("b", {textContent: names[part]}), el("span", {textContent: `${amount(part)} pts`}));
        b.onclick = () => { FX.unlock(); FX.play("joker"); send("/api/play/bet", d, {stake: part}); };
        return b;
      })),
      el("p", {className: "playNote", textContent: d.stake == null ? "" : "Mise enregistrée."}), reactions());
  }
  if (intro)
    return root.replaceChildren(head, el("div", {className: "roundCard"},
      el("p", {textContent: `Manche ${d.question.round.n} sur ${d.question.round.of}`}), el("h2", {textContent: d.question.round.title})));
  if (d.phase === "end")
  {
    const mine = d.awards.filter(a => a.name === d.name);
    return root.replaceChildren(head, el("p", {className: "quizWait", textContent: ["🏆", "🥈", "🥉"][d.rank - 1] || "🎉"}),
      el("p", {className: "quizScore", textContent: d.rank === 1 ? "Tu as gagné !" : `Tu finis ${d.rank}e`}),
      mine.length ? el("ul", {className: "awards"}, ...mine.map(a => el("li", {}, el("span", {textContent: a.icon}),
        el("div", {}, el("b", {textContent: a.badge.slice(a.icon.length + 1)}), el("small", {textContent: a.why}))))) : "",
      reactions(),
      d.teams ? teamBoard(d.teams) : "", board(d.ranking, d.name),
      el("p", {className: "playNote", textContent: "Reste sur cette page : la revanche s'affichera ici."}),
      el("ul", {className: "recap"}, ...d.recap.map(r => el("li", {}, el("span", {textContent: r.icon}),
        el("div", {}, el("small", {textContent: r.label}), el("b", {textContent: r.text}))))),
      el("h2", {textContent: "Classement général"}),
      board(d.general.map(r => ({name: r.name, rank: r.rank, score: r.points, avatar: r.avatar})), d.profile?.name));
  }
  const revealed = d.phase === "reveal";
  // l'extrait ou la musique ne repartent pas à chaque réaffichage : le même bloc reste en place
  const mediaKey = d.n + d.phase;
  if (media.key !== mediaKey) media = {key: mediaKey, node: d.media ? mediaNode(d.media, d.level, revealed) : ""};
  const show = (...nodes) => {
    if (root.dataset.question !== mediaKey) {
      root.dataset.question = mediaKey;
      root.replaceChildren(el("div"), el("div"), el("div"));
      root.children[1].append(media.node);
    }
    const [above, , below] = root.children;
    above.replaceChildren(...top);
    below.replaceChildren(...nodes);
  };
  const top = [head, el("p", {className: "playNote", textContent: `Question ${d.n + 1} sur ${d.total}${q.double ? ", points doublés" : ""}`}),
    el("h2", {textContent: q.prompt}),
    q.emoji ? el("p", {className: "quizEmoji", textContent: q.emoji}) : "",
    q.text ? el("p", {className: "quizText" + (q.type === "puzzle" ? " puzzle" : ""), textContent: q.text}) : ""];
  // ce qui est en train de s'écrire survit au réaffichage
  if (q.free) q.draft = pad?.input && padN === d.n ? pad.input.value : "";
  padN = d.n;
  pad = answerPad(q, value => { FX.unlock(); FX.play("tap"); send("/api/play/answer", d, {choice: value}); },
    () => { FX.unlock(); FX.play("tap"); send("/api/play/choices", d); });
  pad.hide(d.hidden);
  if (revealed) {
    pad.reveal(d.answer, d.picked, null, d.win);
    return show(pad.node,
      d.media?.poster ? el("img", {className: "playPoster", src: d.media.poster, alt: ""}) : "",
      d.next_in == null ? "" : el("p", {className: "playNote", textContent: d.paused ? "⏸ En pause" : `Question suivante dans ${d.next_in} s`}),
      el("div", {className: "quizAnswer " + (d.win ? "win" : "lose")}, el("div", {},
        el("p", {className: "verdict", textContent: d.win ? `Bravo ! +${d.gained}` : d.picked == null ? "Pas de réponse." : "Raté."}),
        el("b", {textContent: d.title}), d.streak > 1 ? el("p", {className: "quizGain", textContent: `🔥 ${d.streak} d'affilée`}) : "",
        el("p", {className: "mut", textContent: `${d.rank}${d.rank === 1 ? "er" : "e"} sur ${d.players}`}))),
      d.teams ? teamBoard(d.teams) : "", reactions());
  }
  const time = el("p", {className: "playClock", textContent: timeText(d)});
  if (d.out) return show(el("p", {className: "quizWait", textContent: "👻"}),
    el("p", {className: "playNote", textContent: "Tu es éliminé. Encourage les autres !"}), reactions());
  if (d.buzzer && !d.mine) {
    const press = el("button", {type: "button", className: "buzz", textContent: "BUZZ", disabled: d.locked || !!d.buzz});
    press.onclick = () => { FX.unlock(); FX.play("joker"); press.disabled = true; send("/api/play/buzz", d); };
    return show(time, press,
      el("p", {className: "playNote", textContent: d.locked ? "Raté pour cette question." : d.buzz ? `${d.buzz} répond…` : "Le premier qui buzze répond."}));
  }
  if (d.paused) return show(el("p", {className: "quizWait", textContent: "⏸"}), el("p", {className: "playNote", textContent: "Partie en pause."}));
  if (d.picked != null) pad.lock();
  const joker = (label, kind, on) => {
    const b = el("button", {type: "button", className: "joker", textContent: label, disabled: !on});
    b.onclick = () => { b.disabled = true; FX.unlock(); FX.play("joker"); send("/api/play/joker", d, {joker: kind}); };
    return b;
  };
  show(time,
    d.picked != null ? "" : el("div", {className: "jokers"}, q.ask ? "" : joker(q.free ? "💡 Indice" : "✨ 50/50", "half", d.half),
      joker(d.stealing ? "🦝 Vol armé" : "🦝 Voler 100", "steal", d.thief)),
    pad.node, el("p", {className: "playNote", textContent: d.picked != null ? "Réponse envoyée." : d.mine ? "À toi, vite !" : ""}),
    d.picked != null ? reactions() : "");
}
async function poll() {
  clearTimeout(timer);
  if (!me) return;
  try {
    draw(await call("/api/play/state?" + new URLSearchParams(me)));
  } catch (e) {
    if (e.message === "Cette partie est terminée.") { forget(); return join(e.message); }
    drawn = "";
    delete root.dataset.question;
    media = {};
    root.replaceChildren(el("p", {className: "playNote", textContent: "Connexion perdue, nouvel essai…"}));
  }
  timer = setTimeout(poll, 700);
}
// l'écran du téléphone reste allumé pendant la partie (en https seulement : le navigateur l'impose)
async function stayAwake() {
  try { if (me && !document.hidden) await navigator.wakeLock?.request("screen"); } catch (e) { /* sans effet */ }
}
document.addEventListener("visibilitychange", () => { if (!document.hidden && me) { stayAwake(); poll(); } });
if (me) { stayAwake(); poll(); } else join();
