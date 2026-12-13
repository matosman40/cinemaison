"use strict";
// la page des joueurs : elle n'a besoin d'aucun mot de passe et ne voit que la partie en cours
const root = document.querySelector("#play");
const code = new URLSearchParams(location.search).get("code") || "";
let me = null, drawn = "", celebrated = "", timer = 0, pad = null, padN = -1;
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
  const number = el("input", {id: "code", inputMode: "numeric", maxLength: 4, value: code, required: true, placeholder: "Code à 4 chiffres"});
  const name = el("input", {id: "name", maxLength: 16, required: true, placeholder: "Ton prénom", autocomplete: "given-name"});
  const profile = pick([[true, "🧒 Enfant"], [false, "🧑 Grand"]], false);
  const teams = el("div");
  let team = null;
  const look = async () => {
    team = null;
    teams.replaceChildren();
    if (number.value.length !== 4) return;
    try {
      const d = await call("/api/play/peek?code=" + encodeURIComponent(number.value));
      if (d.teams) {
        team = pick(d.teams.map((n, i) => [i, ["🔴", "🔵"][i] + " " + n]), d.suggest);
        teams.replaceChildren(el("p", {className: "playNote", textContent: "Ton équipe"}), team);
      }
    } catch (e) { form.querySelector(".playNote").textContent = e.message; }
  };
  number.onchange = look;
  const form = el("form", {}, el("h1", {textContent: "🎬 Quiz"}), el("p", {className: "playNote", textContent: message}),
    number, name, el("p", {className: "playNote", textContent: "Enfant : moins de réponses proposées."}), profile, teams,
    el("button", {className: "wide pri", textContent: "Rejoindre"}));
  form.onsubmit = async e => {
    e.preventDefault();
    FX.unlock();
    try {
      const d = await call("/api/play/join", {code: number.value.trim(), name: name.value, junior: profile.value, team: team?.value});
      me = {code: number.value.trim(), token: d.token};
      try { localStorage.setItem("pn_play", JSON.stringify(me)); } catch (x) { /* voir plus haut */ }
      poll();
    } catch (err) { form.querySelector(".playNote").textContent = err.message; }
  };
  root.replaceChildren(form);
  look();
}
const board = (rows, name) => el("ol", {className: "quizRank"}, ...rows.map(r => el("li", {className: r.name === name ? "first" : ""},
  el("span", {textContent: `${r.rank}. ${["🔴 ", "🔵 "][r.team] || ""}${r.name}`}), el("b", {textContent: r.score}))));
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
    if (d.win) FX.confetti(70);
    FX.burst(d.win ? `+${d.gained}` : "❌", d.win ? "good" : "bad");
    navigator.vibrate?.(d.win ? [40, 40, 40] : 200);
  }
  if (d.phase === "question" && d.question.double) FX.burst("Finale ×2");
  if (d.phase === "end" && d.rank === 1) { FX.play("win"); FX.confetti(120); }
}
function draw(d) {
  const clock = root.querySelector(".playClock");
  if (clock) clock.textContent = d.left == null ? "" : d.left + " s";
  // on ne redessine que si quelque chose change, pour ne pas perdre un curseur ou un ordre en cours
  const key = [d.phase, d.n, d.picked, d.hidden, d.half, d.thief, d.stealing, d.locked, d.buzz, d.mine, d.win, d.score,
    d.phase === "question" ? "" : d.players].join();
  if (key === drawn) return;
  drawn = key;
  celebrate(d);
  const q = d.question;
  const head = el("div", {className: "playHead"}, el("b", {textContent: ["🔴 ", "🔵 "][d.team] ?? ""}, d.name), el("span", {textContent: d.score + " pts"}));
  if (d.phase === "lobby")
    return root.replaceChildren(head, el("p", {className: "quizWait", textContent: "🍿"}),
      el("p", {className: "playNote", textContent: "Tu es dans la partie. Regarde l'écran principal."}));
  if (d.phase === "end")
    return root.replaceChildren(head, el("p", {className: "quizWait", textContent: d.rank === 1 ? "🏆" : "🎉"}),
      el("p", {className: "quizScore", textContent: d.rank === 1 ? "Tu as gagné !" : `Tu finis ${d.rank}e`}),
      d.teams ? teamBoard(d.teams) : "", board(d.ranking, d.name));
  const top = [head, el("p", {className: "playNote", textContent: `Question ${d.n + 1} sur ${d.total}${q.double ? ", points doublés" : ""}`}),
    el("h2", {textContent: q.prompt}),
    q.emoji ? el("p", {className: "quizEmoji", textContent: q.emoji}) : "",
    q.text ? el("p", {className: "quizText" + (q.type === "puzzle" ? " puzzle" : ""), textContent: q.text}) : ""];
  const revealed = d.phase === "reveal";
  // ce qui est en train de s'écrire survit au réaffichage
  if (q.free) q.draft = pad?.input && padN === d.n ? pad.input.value : "";
  padN = d.n;
  pad = answerPad(q, value => { FX.unlock(); FX.play("tap"); send("/api/play/answer", d, {choice: value}); });
  pad.hide(d.hidden);
  if (revealed) {
    pad.reveal(d.answer, d.picked, null, d.win);
    return root.replaceChildren(...top, pad.node,
      el("div", {className: "quizAnswer " + (d.win ? "win" : "lose")}, el("div", {},
        el("p", {className: "verdict", textContent: d.win ? `Bravo ! +${d.gained}` : d.picked == null ? "Pas de réponse." : "Raté."}),
        el("b", {textContent: d.title}), d.streak > 1 ? el("p", {className: "quizGain", textContent: `🔥 ${d.streak} d'affilée`}) : "",
        el("p", {className: "mut", textContent: `${d.rank}${d.rank === 1 ? "er" : "e"} sur ${d.players}`}))),
      d.teams ? teamBoard(d.teams) : "");
  }
  const time = el("p", {className: "playClock", textContent: d.left == null ? "" : d.left + " s"});
  if (d.buzzer && !d.mine) {
    const press = el("button", {type: "button", className: "buzz", textContent: "BUZZ", disabled: d.locked || !!d.buzz});
    press.onclick = () => { FX.unlock(); FX.play("joker"); press.disabled = true; send("/api/play/buzz", d); };
    return root.replaceChildren(...top, time, press,
      el("p", {className: "playNote", textContent: d.locked ? "Raté pour cette question." : d.buzz ? `${d.buzz} répond…` : "Le premier qui buzze répond."}));
  }
  if (d.picked != null) pad.lock();
  const joker = (label, kind, on) => {
    const b = el("button", {type: "button", className: "joker", textContent: label, disabled: !on});
    b.onclick = () => { b.disabled = true; FX.unlock(); FX.play("joker"); send("/api/play/joker", d, {joker: kind}); };
    return b;
  };
  root.replaceChildren(...top, time,
    d.picked != null ? "" : el("div", {className: "jokers"}, q.ask ? "" : joker(q.free ? "💡 Indice" : "✨ 50/50", "half", d.half),
      joker(d.stealing ? "🦝 Vol armé" : "🦝 Voler 100", "steal", d.thief)),
    pad.node, el("p", {className: "playNote", textContent: d.picked != null ? "Réponse envoyée." : d.mine ? "À toi, vite !" : ""}));
}
async function poll() {
  clearTimeout(timer);
  if (!me) return;
  try {
    draw(await call("/api/play/state?" + new URLSearchParams(me)));
  } catch (e) {
    if (e.message === "Cette partie est terminée.") { forget(); return join(e.message); }
    drawn = "";
    root.replaceChildren(el("p", {className: "playNote", textContent: "Connexion perdue, nouvel essai…"}));
  }
  timer = setTimeout(poll, 700);
}
document.addEventListener("visibilitychange", () => { if (!document.hidden && me) poll(); });
if (me) poll(); else join();
