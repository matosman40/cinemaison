"use strict";
// la page des joueurs : elle n'a besoin d'aucun mot de passe et ne voit que la partie en cours
const root = document.querySelector("#play");
const code = new URLSearchParams(location.search).get("code") || "";
let me = null, drawn = "", celebrated = "", timer = 0;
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
function join(message = "") {
  clearTimeout(timer);
  drawn = "";
  const number = el("input", {id: "code", inputMode: "numeric", maxLength: 4, value: code, required: true, placeholder: "Code à 4 chiffres"});
  const name = el("input", {id: "name", maxLength: 16, required: true, placeholder: "Ton prénom", autocomplete: "given-name"});
  const form = el("form", {}, el("h1", {textContent: "Quiz"}), el("p", {className: "playNote", textContent: message}),
    number, name, el("button", {className: "wide pri", textContent: "Rejoindre"}));
  form.onsubmit = async e => {
    e.preventDefault();
    FX.unlock();
    try {
      const d = await call("/api/play/join", {code: number.value.trim(), name: name.value});
      me = {code: number.value.trim(), token: d.token};
      try { localStorage.setItem("pn_play", JSON.stringify(me)); } catch (x) { /* voir plus haut */ }
      poll();
    } catch (err) { form.querySelector(".playNote").textContent = err.message; }
  };
  root.replaceChildren(form);
}
const board = (rows, name) => el("ol", {className: "quizRank"}, ...rows.map(r => el("li", {className: r.name === name ? "first" : ""},
  el("span", {textContent: `${r.rank}. ${r.name}`}), el("b", {textContent: r.score}))));

function draw(d) {
  const key = [d.phase, d.n, d.picked, d.players].join();
  const clock = root.querySelector(".playClock");
  if (clock) clock.textContent = d.left == null ? "" : d.left + " s";
  if (key === drawn) return;
  drawn = key;
  // une seule fête par question et par partie, même si l'affichage est redessiné
  const moment = d.phase + d.n;
  const fresh = moment !== celebrated;
  celebrated = moment;
  if (fresh && d.phase === "reveal") {
    FX.play(d.win ? d.streak > 2 ? "combo" : "good" : "bad");
    if (d.win) FX.confetti(70);
    FX.burst(d.win ? d.streak > 2 ? `🔥 ×${d.streak >= 5 ? 3 : 2}` : `+${d.gained}` : "❌", d.win ? "good" : "bad");
    navigator.vibrate?.(d.win ? [40, 40, 40] : 200);
  }
  if (fresh && d.phase === "end" && d.rank === 1) { FX.play("win"); FX.confetti(120); }
  const q = d.question;
  const head = el("div", {className: "playHead"}, el("b", {textContent: d.name}), el("span", {textContent: d.score + " pts"}));
  if (d.phase === "lobby")
    return root.replaceChildren(head, el("p", {className: "quizWait", textContent: "🍿"}),
      el("p", {className: "playNote", textContent: "Tu es dans la partie. Regarde l'écran principal."}));
  if (d.phase === "end")
    return root.replaceChildren(head, el("p", {className: "quizWait", textContent: d.rank === 1 ? "🏆" : "🎉"}),
      el("p", {className: "quizScore", textContent: d.rank === 1 ? "Tu as gagné !" : `Tu finis ${d.rank}e`}), board(d.ranking, d.name));
  const answers = el("div", {className: "answers"}, ...q.choices.map((text, i) => {
    const b = el("button", {type: "button", className: "answer", disabled: d.phase === "reveal" || d.picked != null},
      el("b", {textContent: "ABCDEF"[i]}), el("span", {textContent: text}));
    if (d.picked === i) b.classList.add("picked");
    if (d.phase === "reveal") {
      if (i === d.answer) b.classList.add("right"); else if (i === d.picked) b.classList.add("wrong");
    }
    b.onclick = async () => {
      FX.unlock();
      FX.play("tap");
      [...answers.children].forEach(x => x.disabled = true);
      b.classList.add("picked");
      try { await call("/api/play/answer", {...me, n: d.n, choice: i}); } catch (e) { drawn = ""; }
    };
    return b;
  }));
  const result = d.phase !== "reveal" ? el("p", {className: "playNote", textContent: d.picked != null ? "Réponse envoyée." : ""}) :
    el("div", {className: "quizAnswer " + (d.win ? "win" : "lose")}, el("div", {},
      el("p", {className: "verdict", textContent: d.win ? `Bravo ! +${d.gained}` : d.picked == null ? "Pas de réponse." : "Raté."}),
      el("b", {textContent: d.title}), d.streak > 1 ? el("p", {className: "quizGain", textContent: `🔥 ${d.streak} d'affilée`}) : "",
      el("p", {className: "mut", textContent: `${d.rank}${d.rank === 1 ? "er" : "e"} sur ${d.players}`})));
  root.replaceChildren(head, el("p", {className: "playNote", textContent: `Question ${d.n + 1} sur ${d.total}`}),
    el("h2", {textContent: q.prompt}),
    q.emoji ? el("p", {className: "quizEmoji", textContent: q.emoji}) : "",
    q.text ? el("p", {className: "quizText", textContent: q.text}) : "",
    el("p", {className: "playClock", textContent: d.left == null || d.phase !== "question" ? "" : d.left + " s"}),
    answers, result);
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
  timer = setTimeout(poll, 1000);
}
document.addEventListener("visibilitychange", () => { if (!document.hidden && me) poll(); });
if (me) poll(); else join();
