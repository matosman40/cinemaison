"use strict";
// la zone de réponse, commune à l'écran principal et aux téléphones : choix, année ou ordre de sortie
const QUIZ_TYPES = {video: "🎬 Extrait", image: "🖼️ Image", poster: "🧩 Affiche", cast: "🎭 Acteurs", intrus: "🕵️ L'intrus",
  story: "📖 Résumé", year: "📅 Année", order: "⏳ Chronologie", music: "🎵 Musique", rebus: "🔤 Rébus", puzzle: "🧠 Casse-tête", kids: "🧸 Les petits",
  custom: "📸 Chez nous"};

function quizCorrect(q, value) {
  if (q.ask === "year") return value != null && Math.abs(value - q.answer) <= q.tolerance;
  if (q.ask === "order") return Array.isArray(value) && value.join() === q.answer.join();
  return value === q.answer;
}

// les filtres : rien de coché veut dire tout ; « chosen » est modifié sur place
const ERAS = [["old", "Avant 80"], ["1980", "Années 80"], ["1990", "Années 90"], ["2000", "2000"], ["2010", "2010"], ["2020", "2020"]];
const COUNTRIES = [["FR", "🇫🇷 France"], ["US", "🇺🇸 USA"], ["GB", "🇬🇧 R.-Uni"], ["JP", "🇯🇵 Japon"], ["KR", "🇰🇷 Corée"],
  ["ES", "🇪🇸 Espagne"], ["IT", "🇮🇹 Italie"], ["ID", "🇮🇩 Indonésie"]];
const WORLDS = [["cartoon", "✏️ Dessins animés"], ["manga", "🍥 Manga"], ["disney", "🏰 Disney"], ["pixar", "💡 Pixar"],
  ["ghibli", "🌳 Miyazaki"], ["cult", "⭐ Films cultes"]];
function filterChips(options, chosen, all, columns) {
  const row = document.createElement("div");
  row.className = "chips c" + columns;
  row.setAttribute("role", "group");
  const paint = () => [...row.children].forEach(b => b.setAttribute("aria-pressed", b.value ? chosen.includes(b.value) : !chosen.length));
  row.append(...[["", all], ...options].map(([value, label]) => {
    const b = Object.assign(document.createElement("button"), {type: "button", value, textContent: label});
    b.onclick = () => {
      const at = chosen.indexOf(value);
      if (!value) chosen.length = 0;
      else if (at < 0) chosen.push(value);
      else chosen.splice(at, 1);
      if (chosen.length === options.length) chosen.length = 0;
      paint();
    };
    return b;
  }));
  paint();
  return row;
}

// onPick absent : la zone est seulement affichée (écran principal)
// onList : au choix, le joueur demande à voir les propositions
function answerPad(q, onPick, onList) {
  const make = (tag, props = {}, ...kids) => { const e = Object.assign(document.createElement(tag), props); e.append(...kids); return e; };
  const node = make("div");
  let buttons = [], lock = () => buttons.forEach(b => b.disabled = true), reveal, hide = () => {};
  if (q.free) {
    const input = make("input", {type: "text", className: "freeInput", maxLength: 80, placeholder: "Écris le titre",
      autocomplete: "off", spellcheck: false, value: q.draft || ""});
    input.setAttribute("aria-label", "Ta réponse");
    input.setAttribute("autocapitalize", "sentences");
    input.setAttribute("enterkeyhint", "send");
    const hint = make("p", {className: "freeHint", textContent: q.hint || "", hidden: !q.hint});
    const ok = make("button", {className: "wide pri", textContent: "Valider"});
    const form = make("form", {className: "freeForm"}, hint, input, ok);
    form.onsubmit = e => {
      e.preventDefault();
      if (input.value.trim() && !input.disabled) { lock(); onPick(input.value.trim()); }
    };
    const list = q.both && onList ? make("button", {type: "button", className: "wide showChoices", textContent: "Voir les propositions (points simples)"}) : "";
    if (list) list.onclick = () => { if (!input.disabled) { list.disabled = true; onList(); } };
    lock = () => { input.disabled = ok.disabled = true; if (list) list.disabled = true; };
    node.append(onPick ? form : make("p", {className: "center mut", textContent: q.both
      ? "Sur vos téléphones : écrivez le titre (points doublés) ou affichez les propositions." : "Écrivez le titre sur vos téléphones."}));
    if (list) form.append(make("p", {className: "listNote", textContent: "Écrit sans aide : points doublés."}), list);
    reveal = (answer, picked, counts, win) => {
      lock();
      ok.hidden = true;
      hint.hidden = true;
      form.querySelectorAll(".showChoices, .listNote").forEach(x => x.hidden = true);
      if (!onPick) return node.replaceChildren();
      input.value = picked || "";
      input.placeholder = "Pas de réponse";
      input.classList.add(win ? "right" : "wrong");
    };
    return {node, lock, reveal, hide, input, showHint: text => { hint.textContent = text; hint.hidden = false; }};
  }
  if (q.ask === "year") {
    const big = make("output", {className: "yearValue", textContent: "?"});
    const range = make("input", {type: "range", className: "yearRange", min: q.min, max: q.max, value: Math.round((q.min + q.max) / 2)});
    const ok = make("button", {type: "button", className: "wide pri", textContent: "Valider", disabled: true});
    range.setAttribute("aria-label", "Année");
    range.oninput = () => { big.textContent = range.value; ok.disabled = false; };
    ok.onclick = () => { lock(); onPick(+range.value); };
    lock = () => { range.disabled = ok.disabled = true; };
    node.append(big, onPick ? range : "", make("div", {className: "yearEnds"}, make("span", {textContent: q.min}), make("span", {textContent: q.max})),
      onPick ? ok : "");
    reveal = (answer, picked) => {
      lock();
      ok.hidden = true;
      big.textContent = answer;
      if (picked != null) {
        big.classList.add(Math.abs(picked - answer) <= (q.tolerance ?? 0) ? "win" : "lose");
        node.append(make("p", {className: "center mut", textContent: `Réponse donnée : ${picked}`}));
      } else big.classList.add("win");
    };
  } else {
    const order = [];
    buttons = q.choices.map((text, i) => {
      const badge = make("b", {textContent: q.ask === "order" ? "?" : "ABCDEF"[i]});
      const b = make("button", {type: "button", className: "answer c" + i}, badge, make("span", {textContent: text}));
      b.onclick = () => {
        if (!onPick) return;
        if (q.ask !== "order") { lock(); b.classList.add("picked"); return onPick(i); }
        const at = order.indexOf(i);
        if (at < 0) order.push(i); else order.splice(at, 1);
        buttons.forEach((other, k) => {
          const rank = order.indexOf(k);
          other.classList.toggle("picked", rank >= 0);
          other.firstChild.textContent = rank < 0 ? "?" : rank + 1;
        });
        if (order.length === q.choices.length) { lock(); onPick([...order]); }
      };
      return b;
    });
    node.className = "answers" + (buttons.length > 4 ? " six" : "") + (q.ask === "order" ? " order" : "");
    node.append(...buttons);
    hide = list => (list || []).forEach(i => { buttons[i].classList.add("gone"); buttons[i].disabled = true; });
    reveal = (answer, picked, counts) => {
      lock();
      buttons.forEach((b, i) => {
        if (q.ask === "order") {
          b.firstChild.textContent = answer.indexOf(i) + 1;
          b.classList.add(Array.isArray(picked) && picked.indexOf(i) !== answer.indexOf(i) ? "wrong" : "right");
          return;
        }
        if (i === answer) b.classList.add("right");
        else b.classList.add(i === picked || counts?.[i] ? "wrong" : "off");
        if (counts?.[i]) b.append(make("em", {textContent: counts[i]}));
      });
    };
  }
  return {node, lock, reveal, hide};
}
