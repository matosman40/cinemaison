"use strict";
// la page des joueurs : elle n'a besoin d'aucun mot de passe et ne voit que la partie en cours
const root = document.querySelector("#play");
const code = new URLSearchParams(location.search).get("code") || "";
let me = null, media = {}, drawn = "", celebrated = "", timer = 0, pad = null, padN = -1;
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
  let team = null;
  const look = async () => {
    team = null;
    teams.replaceChildren();
    if (number.value.length < 4) return;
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
    number, name, el("p", {className: "playNote", textContent: "Enfant : moins de réponses proposées."}), profile,
    el("p", {className: "playNote", textContent: "Loin de l'écran : images, extraits et musiques arrivent sur ton téléphone."}), where, teams,
    el("button", {className: "wide pri", textContent: "Rejoindre"}));
  form.onsubmit = async e => {
    e.preventDefault();
    FX.unlock();
    try {
      const d = await call("/api/play/join", {code: number.value.trim(), name: name.value, junior: profile.value, remote: where.value, team: team?.value});
      me = {code: number.value.trim(), token: d.token};
      try { localStorage.setItem("pn_play", JSON.stringify(me)); } catch (x) { /* voir plus haut */ }
      poll();
    } catch (err) { form.querySelector(".playNote").textContent = err.message; }
  };
  root.replaceChildren(form);
  look();
}
// pour les joueurs à distance : ce que montre l'écran principal, sur leur téléphone
const BLUR = {easy: 5, normal: 9, hard: 16}, CLIP = {easy: 25, normal: 19, hard: 8};
const EMBED = "https://www.youtube-nocookie.com";
function mediaNode(media, level, revealed) {
  const node = el("div", {className: "playMedia"});
  if (media.image) {
    const image = el("img", {className: "quizImage", src: media.image, alt: ""});
    const box = el("div", {className: "quizShot" + (media.tiles ? " tiled" : "")}, image);
    if (media.tiles && !revealed) {
      const cells = [...Array(24).keys()].sort(() => Math.random() - .5);
      box.append(el("div", {className: "tiles"}, ...cells.map(rank => {
        const cell = el("i");
        cell.style.animationDelay = (rank + 1) * BLUR[level] / 16 + "s";
        return cell;
      })));
    } else if (!media.tiles && !revealed) {
      image.classList.add("blur");
      image.style.animationDuration = BLUR[level] + "s";
    }
    node.append(box);
  }
  if (media.people) node.append(el("div", {className: "quizPeople" + (media.people.length > 3 ? " four" : "")}, ...media.people.map(p =>
    el("span", {className: "actor"}, p.photo ? el("img", {src: p.photo, alt: ""}) : el("span", {className: "initial", textContent: p.name[0]}),
      el("b", {textContent: p.name})))));
  if (media.videos && !revealed) {
    const v = media.videos[0], stage = el("div", {className: "quizStage"});
    let sound = false;
    const start = () => {
      const frame = el("iframe", {title: "Extrait à deviner", allow: "autoplay; encrypted-media",
        referrerPolicy: "strict-origin-when-cross-origin",
        src: `${EMBED}/embed/${encodeURIComponent(v.key)}?autoplay=1&mute=${sound ? 0 : 1}&playsinline=1&controls=0` +
          `&disablekb=1&fs=0&rel=0&iv_load_policy=3&hl=fr&start=${v.start}&end=${v.start + CLIP[level]}`});
      stage.replaceChildren(el("div", {className: "quizFrame"}, frame));
    };
    const tools = el("div", {className: "quizTools"}, ...[["🔊 Avec le son", true], ["Revoir", false]].map(([label, loud]) => {
      const b = el("button", {type: "button", textContent: label});
      b.onclick = () => { sound = sound || loud; start(); };
      return b;
    }));
    start();
    node.append(stage, tools);
  }
  if (media.audio && !revealed) {
    const audio = el("audio", {src: media.audio, controls: true, preload: "auto"});
    audio.setAttribute("controlslist", "nodownload noplaybackrate");
    node.append(audio);
  }
  return node;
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
  if (d.phase !== "question" && d.phase !== "reveal") delete root.dataset.question;
  const q = d.question;
  const head = el("div", {className: "playHead"}, el("b", {textContent: ["🔴 ", "🔵 "][d.team] ?? ""}, d.name), el("span", {textContent: d.score + " pts"}));
  if (d.phase === "lobby")
    return root.replaceChildren(head, el("p", {className: "quizWait", textContent: "🍿"}),
      el("p", {className: "playNote", textContent: "Tu es dans la partie. Regarde l'écran principal."}));
  if (d.phase === "end")
    return root.replaceChildren(head, el("p", {className: "quizWait", textContent: d.rank === 1 ? "🏆" : "🎉"}),
      el("p", {className: "quizScore", textContent: d.rank === 1 ? "Tu as gagné !" : `Tu finis ${d.rank}e`}),
      d.teams ? teamBoard(d.teams) : "", board(d.ranking, d.name));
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
  pad = answerPad(q, value => { FX.unlock(); FX.play("tap"); send("/api/play/answer", d, {choice: value}); });
  pad.hide(d.hidden);
  if (revealed) {
    pad.reveal(d.answer, d.picked, null, d.win);
    return show(pad.node,
      d.media?.poster ? el("img", {className: "playPoster", src: d.media.poster, alt: ""}) : "",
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
    return show(time, press,
      el("p", {className: "playNote", textContent: d.locked ? "Raté pour cette question." : d.buzz ? `${d.buzz} répond…` : "Le premier qui buzze répond."}));
  }
  if (d.picked != null) pad.lock();
  const joker = (label, kind, on) => {
    const b = el("button", {type: "button", className: "joker", textContent: label, disabled: !on});
    b.onclick = () => { b.disabled = true; FX.unlock(); FX.play("joker"); send("/api/play/joker", d, {joker: kind}); };
    return b;
  };
  show(time,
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
    delete root.dataset.question;
    media = {};
    root.replaceChildren(el("p", {className: "playNote", textContent: "Connexion perdue, nouvel essai…"}));
  }
  timer = setTimeout(poll, 700);
}
document.addEventListener("visibilitychange", () => { if (!document.hidden && me) poll(); });
if (me) poll(); else join();
