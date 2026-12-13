"use strict";
const $ = s => document.querySelector(s);
let S, selected = new Set(), filter = "all", tab = "home", detected = false, last = "", homeLoaded = false;

function toast(text) {
  $("#toast").textContent = text; $("#toast").hidden = false;
  clearTimeout(toast.t); toast.t = setTimeout(() => $("#toast").hidden = true, 3500);
}
const guard = fn => async e => { e?.preventDefault(); try { await fn(e); } catch (err) { if (!err.silent) toast(err.message); } };
function show(logged) { $("#login").hidden = logged; $("#app").hidden = $("#nav").hidden = !logged; }
async function api(path, body) {
  const r = await fetch(path, body === undefined ? {} : {method: "POST",
    headers: {"X-Requested-With": "plexnettoyeur"}, body: JSON.stringify(body)});
  const d = await r.json();
  if (r.status === 401) show(false);
  if (!r.ok) throw Object.assign(new Error(d.error || r.status), {silent: r.status === 401 && path === "/api/state"});
  return d;
}
// textContent partout : les titres ne sont jamais interprétés comme du HTML
function el(tag, props = {}, ...kids) {
  const e = Object.assign(document.createElement(tag), props);
  e.append(...kids);
  return e;
}
const gb = n => (n / 1e9).toFixed(1).replace(".", ",") + " Go";
const platforms = i => i.reasons.filter(r => r.startsWith("Disponible : ")).flatMap(r => r.slice(13).split(", "));
const matches = i => filter === "all" || i.kind === filter || platforms(i).includes(filter.slice(2)) && filter.startsWith("p:") ||
  i.reasons.some(r => filter === "vu" ? r === "Vu" : filter === "abo" && r.startsWith("Disponible"));

const img = (path, w, h) => !path ? "" : path.startsWith("https://") ? path :
  `/api/image?w=${w}&h=${h}&p=` + encodeURIComponent(path);
const facts = i => [i.year, i.minutes ? i.minutes + " min" : "", i.rating ? "★ " + Number(i.rating).toFixed(1) : "",
  ...(i.genres || [])].filter(Boolean).join(" · ");
const whenText = i => !S.config.live || !S.config.auto ? "" : i.days_left ? `, supprimé dans ${i.days_left} j` : ", supprimé au prochain passage";

function icon(name) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  const use = document.createElementNS("http://www.w3.org/2000/svg", "use");
  use.setAttribute("href", "#i-" + name); svg.append(use); svg.setAttribute("aria-hidden", "true");
  return svg;
}
function picture(src, className, fallback) {
  if (!src) return fallback || "";
  const p = el("img", {src, alt: "", className, loading: "lazy", decoding: "async"});
  p.onerror = () => p.replaceWith(fallback || "");
  return p;
}
const GREAT = 8;
const great = r => (r?.imdb || 0) >= GREAT;
const imdbBadge = v => el("span", {className: "score imdb" + (v >= GREAT ? " top" : ""), textContent: (v >= GREAT ? "★ " : "") + "IMDb " + v.toFixed(1)});
// couleurs habituelles de Metacritic : vert à partir de 61, jaune à partir de 40
const metaBadge = v => el("span", {className: "score meta " + (v >= 61 ? "good" : v >= 40 ? "mid" : "low"), textContent: "Metacritic " + Math.round(v)});
const note = r => {
  const main = r.imdb ? imdbBadge(r.imdb) : r.tmdb ? el("span", {className: "score", textContent: "TMDB " + r.tmdb.toFixed(1)}) : "";
  return Number(r.meta) > 0 ? el("span", {className: "notes"}, main, metaBadge(Number(r.meta))) : main;
};
const chip = text => el("span", {className: "tag", textContent: text});
const empty = text => el("p", {className: "empty", textContent: text});
const button = (label, className, onclick, name) => {
  const b = el("button", {type: "button", className}, name ? icon(name) : "", label);
  b.onclick = onclick;
  return b;
};

function card(i) {
  const kind = i.kind === "film" ? "film" : "tv";
  const poster = el("div", {className: "thumb"}, picture(img(i.thumb, 200, 300), "", icon(kind)));
  const pick = el("button", {className: "pick", ariaLabel: "Sélectionner " + i.title, ariaPressed: selected.has(i.key)}, icon("check"));
  pick.onclick = e => { e.stopPropagation(); selected.has(i.key) ? selected.delete(i.key) : selected.add(i.key); render(); };
  const row = el("article", {className: "row" + (selected.has(i.key) ? " sel" : ""), tabIndex: 0}, poster,
    el("div", {className: "info"}, el("h3", {textContent: i.title}),
      el("p", {className: "mut", textContent: gb(i.size) + whenText(i)}),
      el("div", {className: "tags"}, ...i.reasons.map(r => chip(r.replace("Disponible : ", ""))))), pick);
  row.onclick = () => openSheet(i);
  row.onkeydown = e => { if (e.key === "Enter" && e.target === row) openSheet(i); };
  return row;
}

function sheet(...nodes) {
  stopVideos();
  $("#sheet").classList.remove("quizMode", "hosting");
  $("#sheetBody").replaceChildren(...nodes);
  if (!$("#sheet").open) $("#sheet").showModal();
}
function closeSheet() { $("#sheet").close(); }
async function openSheet(i) {
  sheet(el("div", {className: "art sk"}));
  $("#sheet").scrollTop = 0;
  let d;
  try { d = await api("/api/details?k=" + encodeURIComponent(i.key)); }
  catch (e) { return sheet(el("p", {textContent: e.message})); }
  if (!$("#sheet").open) return;
  const text = (t, cls = "") => t ? el("p", {textContent: t, className: cls}) : "";
  const keep = el("button", {className: "wide", textContent: "Garder ce titre"});
  keep.onclick = guard(async () => { closeSheet(); await protect(i.key, i.title, true); });
  const pick = el("button", {className: "wide pri", textContent: selected.has(i.key) ? "Retirer de la sélection" : "Sélectionner pour suppression"});
  pick.onclick = () => { selected.has(i.key) ? selected.delete(i.key) : selected.add(i.key); closeSheet(); render(); };
  const cast = d.cast.map(a => {
    const face = a.photo ? el("img", {className: "face", loading: "lazy", alt: "", src: img(a.photo, 160, 160)}) : el("div", {className: "face"});
    if (a.photo) face.onerror = () => face.replaceWith(el("div", {className: "face"}));
    return el("div", {className: "actor"}, face, el("div", {textContent: a.name}), el("div", {className: "mut", textContent: a.role}));
  });
  const full = d.tmdb_id && S.config.tmdb_key ? button("Bande-annonce, images et fiche complète", "wide", () =>
    openWhere({type: d.type, id: d.tmdb_id, title: d.name, summary: d.summary, date: "", year: d.year || "",
      backdrop: d.art ? img(d.art, 960, 540) : "", poster: "", seen: false}), "play") : "";
  const art = d.still || d.art || d.poster;
  const keepShow = el("button", {className: "wide", textContent: "Garder toute la série"});
  keepShow.onclick = guard(async () => { closeSheet(); await protect("show:" + i.show_rk, d.name + " (série entière)", true); });
  sheet(picture(img(art, 960, 540), "art", el("div", {className: "gap"})),
    el("h2", {textContent: d.title}),
    text([facts({...d, genres: d.genres}), d.certificate, d.studio].filter(Boolean).join(", "), "mut"),
    ...d.reasons.map(r => el("span", {className: "tag", textContent: r})),
    text(d.tagline, "mut"),
    d.episode ? el("h3", {textContent: d.episode}) : "", text(d.episode_summary),
    d.episode && d.summary ? el("h3", {textContent: "La série"}) : "",
    text(d.summary || "Pas de résumé disponible."),
    text(d.directors.length ? "Réalisation : " + d.directors.join(", ") : "", "mut"),
    cast.length ? el("h3", {textContent: "Acteurs"}) : "", el("div", {className: "cast"}, ...cast),
    text(gb(d.size) + whenText(i), "mut"), ...d.files.map(f => text(f, "mut")),
    full, pick, keep, i.show_rk ? keepShow : "");
}
// « 1 film », « 3 films » : jamais de « (s) » à l'écran
const pl = (count, one, many = one + "s") => `${count} ${count > 1 ? many : one}`;
const dateText = r => r.date ? new Date(r.date + "T12:00:00").toLocaleDateString("fr-FR", {day: "numeric", month: "long", year: "numeric"}) : r.year;
const longDay = v => new Date(v + "T12:00:00").toLocaleDateString("fr-FR", {weekday: "short", day: "numeric", month: "long", year: "numeric"});
const country = code => { try { return new Intl.DisplayNames(["fr"], {type: "region"}).of(code); } catch { return code; } };
const inDays = v => Math.round((new Date(v + "T12:00:00") - new Date().setHours(12, 0, 0, 0)) / 86400000);
const countdown = v => { const n = inDays(v); return n === 0 ? "aujourd'hui" : n === 1 ? "demain" : n < 45 ? `dans ${n} jours` : `dans ${Math.round(n / 30)} mois`; };
const episodeName = e => `saison ${e.season}, épisode ${e.episode}`;
const dateLine = d => `${d.label}${d.country ? " (" + country(d.country) + ")" : ""} : ${longDay(d.date)}`;

function datesBlock(d) {
  if (!d) return "";
  const lines = [];
  if (d.type === "movie") lines.push(...d.dates.map(dateLine));
  else {
    if (d.date) lines.push(`Première diffusion (${country(d.origin)}${d.network ? ", " + d.network : ""}) : ${longDay(d.date)}`);
    if (d.last) lines.push(`Dernier épisode sorti, ${episodeName(d.last)} : ${longDay(d.last.date)}`);
    if (d.next) lines.push(...(d.episodes?.length ? d.episodes : [d.next]).map(e => `À venir, ${episodeName(e)} : ${longDay(e.date)}`));
    else if (d.status === "Ended" || d.status === "Canceled") lines.push(d.status === "Ended" ? "Série terminée" : "Série annulée");
    else lines.push("Prochain épisode : date pas encore annoncée");
  }
  if (!lines.length) return "";
  const note = d.type === "tv" ? "Dates du pays d'origine. La date en France n'est pas publiée à l'avance."
    : d.dates.some(x => x.estimate) ? "« Au plus tôt » : délai légal après la sortie en salles, pas une date annoncée." : "";
  return el("div", {}, el("h4", {textContent: "Dates de sortie"}), ...lines.map(t => el("p", {className: "when", textContent: t})),
    note ? el("p", {className: "mut", textContent: note}) : "");
}
function followButton(r, d) {
  if (!d) return "";
  const b = button(d.followed ? "Ne plus suivre" : "Ajouter au calendrier", "wide", guard(async () => {
    await api("/api/follow", {type: r.type, id: r.id, on: !d.followed});
    closeSheet(); toast(d.followed ? "Retiré du calendrier" : "Ajouté au calendrier");
    if (tab === "where" && whereKind === "soon") loadSoon();
    if (tab === "home") loadHomeSoon();
  }));
  return b;
}
function soonRow(i) {
  const lines = [];
  if (i.type === "tv") {
    if (i.next) lines.push(`Saison ${i.next.season}, épisode ${i.next.episode}, ${countdown(i.next.date)}`, `${longDay(i.next.date)} (${country(i.origin)})`);
    if (i.unseen && !i.next) lines.push(i.reached && i.last.season > i.reached
      ? `Saison ${i.last.season} sortie, tu en es à la saison ${i.reached}`
      : `Dernier sorti : ${episodeName(i.last)}, le ${longDay(i.last.date)}`);
    const after = (i.episodes || []).slice(1, 5);
    if (after.length) lines.push("Puis : " + after.map(e => `ép. ${e.episode} le ${new Date(e.date + "T12:00:00").toLocaleDateString("fr-FR", {day: "numeric", month: "short"})}`).join(", "));
    if (i.unseen && i.next) lines.push("Des épisodes t'attendent");
    if (!i.next && !i.unseen) lines.push(i.last ? `Après la saison ${i.last.season}, pas encore de date` : "Pas encore de date");
  } else if (i.coming) lines.push(dateLine(i.coming), countdown(i.coming.date));
  else lines.push(i.dates.length ? "Déjà sorti" : "Pas encore de date");
  if (i.guide) lines.push(`Programme TV : ${new Date(i.guide.start * 1000).toLocaleString("fr-FR", {weekday: "long", hour: "2-digit", minute: "2-digit"})}, ${i.guide.channel}`);
  const b = el("button", {type: "button", className: "soonRow"},
    el("span", {className: "mini"}, picture(i.poster, "", icon(i.type === "movie" ? "film" : "tv"))),
    el("span", {className: "info"}, el("b", {textContent: i.title}),
      ...lines.map(t => el("span", {textContent: t})),
      i.included.length ? el("span", {className: "tag", textContent: "Sur " + i.included.join(", ")}) : ""));
  b.onclick = () => openWhere(i);
  return b;
}
async function loadAiring() {             // un raccourci pour suivre ce qu'on regarde ailleurs que sur Plex
  try {
    const d = await api("/api/releases?period=week&source=abos");
    $("#airingNow").hidden = !d.series.length;
    $("#airingRail").replaceChildren(...d.series.map(tile));
  } catch { $("#airingNow").hidden = true; }
}
$("#followForm").onsubmit = guard(async e => {
  e.preventDefault();
  const q = $("#followQuery").value.trim(), box = $("#followResults");
  $("#followQuery").blur();
  if (q.length < 2) return box.replaceChildren();
  box.replaceChildren(el("p", {className: "mut", textContent: "Recherche…"}));
  const found = (await api("/api/search?q=" + encodeURIComponent(q))).slice(0, 6);
  box.replaceChildren(...(found.length ? found.map(r => {
    const add = button("Suivre", "pri", guard(async () => {
      await api("/api/follow", {type: r.type, id: r.id, on: true});
      add.disabled = true; add.textContent = "Suivi"; toast(r.title + " ajouté au calendrier");
      loadSoon();
    }));
    const info = el("button", {type: "button", className: "soonRow" + (great(r) ? " great" : "")},
      el("span", {className: "mini"}, picture(r.poster, "", icon(r.type === "movie" ? "film" : "tv"))),
      el("span", {className: "info"}, el("b", {textContent: r.title}),
        el("span", {textContent: (r.type === "movie" ? "Film" : "Série") + (r.year ? " de " + r.year : "")}), note(r)));
    info.onclick = () => openWhere(r);
    return el("div", {className: "found"}, info, add);
  }) : []), button(`Suivre « ${q} » comme émission TV`, "wide", guard(async () => {
    loadShowPresets(await api("/api/follows", {word: q, show: true})); box.replaceChildren(); $("#followQuery").value = "";
    toast(q + " ajouté au calendrier"); loadCalendar();
  })));
});
$("#followQuery").oninput = () => { if (!$("#followQuery").value) $("#followResults").replaceChildren(); };
/* calendrier mensuel */
let calData = null, calMonth = "", calDay = "", calKind = "all", calTicket = 0;
const CAL_NAMES = {series: "Série", movie: "Film", show: "Émission", sport: "Sport"};
const isoDay = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const calEvents = () => calData.events.filter(e => calKind === "all" || e.kind === calKind);
function calRow(e) {
  const b = el("button", {type: "button", className: "calRow " + e.kind},
    el("span", {className: "when", textContent: e.time || CAL_NAMES[e.kind]}),
    el("span", {className: "info"}, el("b", {textContent: e.title}),
      e.detail ? el("span", {textContent: e.detail}) : "",
      e.where?.length ? el("span", {textContent: (e.airing ? "" : "Sur ") + e.where.join(", ")}) : ""));
  const followed = !e.airing && e.kind === "show" && calData.shows?.[e.id];
  b.onclick = () => followed ? openShow(followed.name, followed.code) : e.show ? openShow(e.show.name, e.show.code)
    : e.airing ? tvSheet(e.airing) : openWhere({type: e.type, id: e.id, title: e.title, poster: e.poster, date: "", year: "", summary: "", imdb: null});
  return b;
}
function drawCalendar() {
  if (!calData) return;
  const today = calData.today, events = calEvents(), by = new Map();
  for (const e of events) by.set(e.date, [...by.get(e.date) || [], e]);
  const [year, month] = calMonth.split("-").map(Number), first = new Date(year, month - 1, 1, 12);
  const name = first.toLocaleDateString("fr-FR", {month: "long", year: "numeric"});
  $("#calTitle").textContent = name[0].toUpperCase() + name.slice(1);
  $("#calPrev").disabled = calMonth <= today.slice(0, 7);
  $("#calNext").disabled = calMonth >= (events.at(-1)?.date || today).slice(0, 7);
  const cells = Array.from({length: (first.getDay() + 6) % 7}, () => el("span"));
  for (let n = 1; n <= new Date(year, month, 0).getDate(); n++) {
    const day = `${calMonth}-${String(n).padStart(2, "0")}`, list = by.get(day) || [];
    const kinds = [...new Set(list.map(e => e.kind))].slice(0, 3);
    const b = el("button", {type: "button", className: day === today ? "today" : "", disabled: day < today,
      ariaLabel: `${n} ${name}, ${list.length} rendez-vous`}, el("span", {textContent: n}),
      el("span", {className: "dots2"}, ...kinds.map(k => el("i", {className: k}))));
    b.ariaPressed = day === calDay;
    b.onclick = () => { calDay = calDay === day ? "" : day; drawCalendar(); };
    cells.push(b);
  }
  $("#calDays").replaceChildren(...cells);
  const days = calDay ? [calDay] : [...by.keys()].filter(d => d.startsWith(calMonth)).sort();
  let shown = 0;
  const blocks = [];
  for (const day of days) {
    if (!calDay && shown >= 30) break;
    const list = by.get(day) || [];
    shown += list.length;
    const label = day === today ? "Aujourd'hui" : day === isoDay(new Date(Date.now() + 86400000)) ? "Demain"
      : new Date(day + "T12:00:00").toLocaleDateString("fr-FR", {weekday: "long", day: "numeric", month: "long"});
    blocks.push(el("h4", {textContent: label[0].toUpperCase() + label.slice(1)}), ...(list.length ? list.map(calRow) : [empty("Rien ce jour-là.")]));
  }
  if (calDay) blocks.push(button("Voir tout le mois", "wide", () => { calDay = ""; drawCalendar(); }));
  else if (days.length && shown >= 30) blocks.push(el("p", {className: "mut", textContent: "Touche un jour pour voir la suite du mois."}));
  if (!blocks.length) blocks.push(empty("Rien ce mois-ci. Ajoute ci-dessous les séries et les émissions que tu regardes."));
  $("#calList").replaceChildren(...blocks);
  $("#calInfo").textContent = calData.error || "";
}
async function loadCalendar() {
  const ticket = ++calTicket;
  if (!calData) $("#calInfo").textContent = "Préparation du calendrier…";
  let d;
  try { d = await api("/api/calendar"); } catch (e) { $("#calInfo").textContent = e.message; return; }
  if (ticket !== calTicket) return;
  calData = d;
  if (!calMonth || calMonth < d.today.slice(0, 7)) calMonth = d.today.slice(0, 7);
  drawCalendar();
  $("#ics").hidden = !d.events.length;
}
const shiftMonth = n => { const [y, m] = calMonth.split("-").map(Number); calMonth = isoDay(new Date(y, m - 1 + n, 1, 12)).slice(0, 7); calDay = ""; drawCalendar(); };
$("#calPrev").onclick = () => shiftMonth(-1);
$("#calNext").onclick = () => shiftMonth(1);
document.querySelectorAll("#calKind button").forEach(b => b.onclick = () => { calKind = b.dataset.v; segment($("#calKind"), calKind); calDay = ""; drawCalendar(); });
// fiche d'une émission : version, replay, épisodes diffusés
let showTicket = 0;
async function openShow(name, code = "FR", season = 0) {
  const ticket = ++showTicket;
  const head = () => el("h2", {className: "showHead", textContent: name});
  sheet(head(), el("p", {className: "mut", textContent: "Recherche des épisodes…"}));
  let d, f;
  try {
    [d, f] = await Promise.all([api("/api/show?" + new URLSearchParams({name, version: code, season})), api("/api/follows")]);
  } catch (e) { if (ticket === showTicket) sheet(head(), el("p", {textContent: e.message})); return; }
  if (ticket !== showTicket || !$("#sheet").open) return;
  const mine = f.items.find(x => x.show && x.words[0].toLowerCase() === name.toLowerCase() && (x.version || "FR") === d.code);
  const link = (text, href) => el("a", {className: "wideLink", textContent: text, href, target: "_blank", rel: "noopener noreferrer"});
  // « M6 Plus » et « M6+ » sont la même plateforme
  const same = n => n.toLowerCase().replace(/\s*plus$/, "+").replace(/\s/g, "");
  const where = [...(d.replay ? [d.replay.name] : []), ...d.platforms]
    .filter((n, i, all) => all.findIndex(m => same(m) === same(n)) === i);
  const onSite = d.platforms.length ? "saison sur " + d.platforms.join(", ") : d.replay ? "à chercher sur " + d.replay.name : "";
  const picker = d.versions.length > 1 ? el("div", {className: "pills"}, ...d.versions.map(v => {
    const b = button(v.label, "", () => openShow(name, v.code));
    b.setAttribute("aria-pressed", v.code === d.code);
    return b;
  })) : "";
  const episode = e => el("div", {className: "episode"},
    e.still ? picture(e.still, "still") : "",
    el("div", {className: "info"}, el("b", {textContent: `${e.number}. ${e.name}`}),
      el("span", {className: "mut small", textContent: [longDay(e.date), e.date <= calData?.today ? onSite : ""].filter(Boolean).join(", ")}),
      e.summary ? el("p", {textContent: e.summary}) : ""));
  sheet(head(),
    picker,
    button(mine ? "Retirer du calendrier" : "Ajouter au calendrier", mine ? "wide" : "wide pri", guard(async () => {
      const next = await api("/api/follows", mine ? {remove: mine.id} : {word: name, show: true, version: d.code});
      loadShowPresets(next); loadCalendar(); toast(mine ? "Retirée du calendrier" : "Ajoutée au calendrier");
      openShow(name, d.code, d.season);
    })),
    section("Revoir",
      where.length ? el("p", {textContent: where.join(", ")}) : el("p", {className: "mut", textContent: "Aucune plateforme connue pour cette version."}),
      d.replay ? link("Ouvrir " + d.replay.name, d.replay.url) : "",
      link("Chercher le replay sur le web", d.search)),
    d.broadcasts.length ? section("À la télé", ...d.broadcasts.map(p => {
      const b = el("button", {type: "button", className: "calRow show"},
        el("span", {className: "when", textContent: hour(p.start)}),
        el("span", {className: "info"}, el("b", {textContent: weekday(p.start)}),
          el("span", {textContent: [p.channel, p.ep, p.sub, p.replay ? "rediffusion" : ""].filter(Boolean).join(", ")})));
      b.onclick = () => tvSheet(p);
      return b;
    })) : "",
    youtubeBlock(d.title, "tv"),
    d.coming.length ? section("Bientôt", ...d.coming.slice(0, 6).map(episode)) : "",
    d.episodes.length || d.seasons.length ? section("Épisodes diffusés",
      d.seasons.length > 1 ? el("div", {className: "pills"}, ...[...d.seasons].reverse().map(n => {
        const b = button("Saison " + n, "", () => openShow(name, d.code, n));
        b.setAttribute("aria-pressed", n === d.season);
        return b;
      })) : "",
      ...(d.episodes.length ? d.episodes.map(episode) : [el("p", {className: "mut", textContent: "Pas d'épisode daté pour cette saison."})]),
      el("p", {className: "mut small", textContent: d.platforms.length ? "La plateforme est connue pour la saison : un épisode précis peut ne plus être en ligne."
        : "Aucune base ne dit quels épisodes sont encore en ligne : vérifiez sur la plateforme de replay."}))
      : el("p", {className: "mut", textContent: d.error || "Liste d'épisodes non disponible pour cette version (clé TMDB nécessaire)."}));
}
async function loadShowPresets(known) {
  let d = known;
  try { d = d || await api("/api/follows"); } catch { return; }
  const mine = d.items.filter(f => f.show);
  $("#showPresets").replaceChildren(
    ...mine.map(f => button(f.label, "", () => openShow(f.words[0], f.version || "FR"))),
    ...d.presets.filter(p => p.show).map(p => button("+ " + p.label, "", guard(async () => {
      loadShowPresets(await api("/api/follows", {preset: p.key})); toast(p.label + " ajouté au calendrier"); loadCalendar();
    }))));
  $("#showPresets").querySelectorAll("button").forEach((b, n) => b.ariaPressed = n < mine.length);
}
let soonTicket = 0, soonData = null;
async function loadSoon() {
  loadAiring();
  loadCalendar();
  loadShowPresets();
  const ticket = ++soonTicket;
  if (!soonData) $("#soonInfo").textContent = "Lecture des dates de sortie…";
  try { soonData = await api("/api/upcoming"); }
  catch (e) { $("#soonInfo").textContent = ""; return $("#soonRows").replaceChildren(empty(e.message)); }
  if (ticket !== soonTicket) return;
  const d = soonData, block = (title, list) => list.length ? el("div", {}, el("h2", {textContent: title}), ...list.map(soonRow)) : "";
  $("#soonInfo").textContent = d.error || "";
  $("#soonRows").replaceChildren(block("La suite t'attend", d.new),
    block("Suite sans date", d.waiting), block("Films suivis sans date", d.films),
    d.ended ? el("p", {className: "mut", textContent: `${pl(d.ended, "série terminée ou annulée", "séries terminées ou annulées")} ${d.ended > 1 ? "non affichées" : "non affichée"}.`}) : "");
}
let whereTicket = 0;
const section = (title, ...nodes) => el("section", {className: "bloc"}, el("h3", {textContent: title}), ...nodes);
const logoChip = p => el("span", {className: "brand"}, picture(p.logo, "", ""), el("span", {textContent: p.name}));
function offerGroup(label, list) {
  return list.length ? el("div", {}, el("h4", {textContent: label}), el("div", {className: "brands"}, ...list.map(logoChip))) : "";
}
// les offres payantes et les autres abonnements restent repliés
function moreOffers(p) {
  const groups = [["Autres abonnements", p.other], ["Location", p.rent], ["Achat", p.buy]].filter(g => g[1].length);
  if (!groups.length) return "";
  const count = new Set(groups.flatMap(g => g[1].map(x => x.name))).size;
  return el("details", {className: "offers"}, el("summary", {textContent: "Autres offres (" + pl(count, "plateforme") + ")"}),
    ...groups.map(g => offerGroup(...g)));
}
// diaporama : une image par écran, un compteur, et le plein écran au toucher
function slides(rail, count) {
  rail.onscroll = () => {
    const step = rail.firstElementChild.offsetWidth + parseFloat(getComputedStyle(rail).columnGap || 0);
    count.textContent = `${Math.round(rail.scrollLeft / step) + 1} / ${rail.children.length}`;
  };
}
function slideshow(stills) {
  const count = el("p", {className: "mut small count", textContent: `1 / ${stills.length}`});
  const rail = el("div", {className: "rail shots"}, ...stills.map((src, i) => {
    const b = el("button", {type: "button", className: "shot", ariaLabel: `Agrandir l'image ${i + 1}`}, picture(src, "", ""));
    b.onclick = () => viewer(stills, i);
    return b;
  }));
  slides(rail, count);
  return [rail, count];
}
function viewer(stills, start) {
  const count = el("p", {className: "count", textContent: `${start + 1} / ${stills.length}`});
  const rail = el("div", {className: "slides"}, ...stills.map(src => el("div", {}, picture(src, "", ""))));
  const box = el("dialog", {className: "viewer", ariaLabel: "Images"}, rail, count,
    button("Fermer", "shut", () => box.close()));
  box.onclose = () => box.remove();
  document.body.append(box);
  box.showModal();
  rail.scrollLeft = start * rail.clientWidth;
  slides(rail, count);
}
function face(p, sub) {
  const b = el("button", {type: "button", className: "actor"},
    el("span", {className: "face"}, picture(p.photo, "", p.name.split(" ").map(w => w[0]).slice(0, 2).join(""))),
    el("span", {textContent: p.name}), sub ? el("span", {className: "mut", textContent: sub}) : "");
  b.onclick = () => openPerson(p);
  return b;
}
// la vidéo n'est chargée qu'au toucher : rien n'est envoyé à YouTube avant
function videoTile(v, stage) {
  const b = el("button", {type: "button", className: "clip"},
    el("span", {className: "thumbv"}, picture(`https://i.ytimg.com/vi/${encodeURIComponent(v.key)}/mqdefault.jpg`, "", ""), icon("play")),
    el("span", {className: "name", textContent: v.name}),
    el("span", {className: "sub", textContent: v.kind + (v.french ? " en français" : "")}));
  b.onclick = () => playVideo(v, stage);
  return b;
}
async function loadWiki(box, r, title, ticket) {
  let d;
  try { d = await api("/api/wiki?" + new URLSearchParams({type: r.type, id: r.id, title})); } catch { return; }
  if (ticket !== whereTicket) return;
  const out = (text, url) => el("a", {textContent: text, href: url, target: "_blank", rel: "noopener noreferrer"});
  const p = d.page;
  box.replaceChildren(section("Wikipédia",
    ...(p ? [el("p", {className: "wikiText", textContent: p.intro}),
      ...p.sections.map(s => el("details", {className: "wiki"}, el("summary", {textContent: s.title + (s.spoiler ? " (révèle l'histoire)" : "")}),
        el("p", {className: "wikiText", textContent: s.text}))),
      el("p", {className: "mut small", textContent: `Texte de Wikipédia ${p.lang === "en" ? "en anglais " : ""}(licence CC BY-SA).`}),
      el("a", {className: "wideLink", textContent: "Lire l'article complet", href: p.url, target: "_blank", rel: "noopener noreferrer"})]
    : [el("p", {className: "mut", textContent: d.error || "Pas d'article trouvé automatiquement."}),
      el("a", {className: "wideLink", textContent: "Chercher sur Wikipédia", href: d.search, target: "_blank", rel: "noopener noreferrer"})])),
    section("Autres sites", el("div", {className: "tags links"}, ...d.links.map(l => out(l.name, l.url)))));
}
/* vidéos autour du titre : avec une clé elles s'affichent quand on arrive sur la rubrique (quota : 100 recherches
   par jour), sans clé chaque sujet ouvre directement YouTube */
const TUBE = [["clip", "Extraits", "extrait scène VF"], ["theory", "Théories", "théorie"], ["analysis", "Analyses", "analyse explication"],
  ["lore", "Lore expliqué", "lore univers expliqué"], ["news", "Actus", "actu"]];
const tubeSearch = query => "https://www.youtube.com/results?search_query=" + encodeURIComponent(query);
function youtubeBlock(title, type) {
  const link = (text, query, cls) => el("a", {className: cls, textContent: text, target: "_blank", rel: "noopener noreferrer", href: tubeSearch(query)});
  const what = type === "tv" ? "série" : "film";
  if (!S.config.youtube_key)
    return section("Extraits et analyses", el("div", {className: "tags links"}, ...TUBE.map(([, label, words]) =>
      link(label, `"${title}" ${what} ${words}`, ""))),
      el("p", {className: "mut small", textContent: "Ces boutons ouvrent YouTube. Pour voir les vidéos ici, ajoute une clé YouTube gratuite dans les réglages."}));
  const list = el("div"), stage = el("div"), pills = el("div", {className: "pills"});
  let asked = 0;
  async function pick(topic) {
    const ticket = ++asked;
    pills.querySelectorAll("button").forEach(b => b.setAttribute("aria-pressed", b.dataset.v === topic));
    stage.replaceChildren();
    list.replaceChildren(el("p", {className: "mut", textContent: "Recherche…"}));
    let d;
    try { d = await api("/api/youtube?" + new URLSearchParams({topic, title, type})); }
    catch (e) { if (ticket === asked) list.replaceChildren(empty(e.message)); return; }
    if (ticket !== asked) return;
    const rail = d.items.map(v => {
      const tile = videoTile({...v, kind: ""}, stage);
      tile.querySelector(".sub").textContent = [v.channel, v.date ? longDay(v.date) : ""].filter(Boolean).join(", ");
      return tile;
    });
    list.replaceChildren(rail.length ? el("div", {className: "rail clips"}, ...rail) : el("p", {className: "mut", textContent: "Aucune vidéo trouvée."}),
      link("Voir tout sur YouTube", d.query, "wideLink"));
  }
  pills.append(...TUBE.map(([v, label]) => {
    const b = button(label, "", () => pick(v));
    b.dataset.v = v; b.setAttribute("aria-pressed", false);
    return b;
  }));
  const block = section("Extraits et analyses", pills, stage, list);
  const seen = new IntersectionObserver(found => {
    if (found.some(x => x.isIntersecting)) { seen.disconnect(); if (!asked) pick("clip"); }
  });
  seen.observe(block);
  return block;
}
// aucune vidéo ne continue hors de l'écran : fiche fermée, autre onglet, application réduite
function stopVideos() {
  document.querySelectorAll(".player").forEach(p => p.parentElement.replaceChildren());
}
$("#sheet").addEventListener("close", stopVideos);
function playVideo(v, stage) {
  stopVideos();
  stopMusic();
  const key = encodeURIComponent(v.key);
  const frame = el("iframe", {title: v.name, allow: "autoplay; encrypted-media; fullscreen",
    referrerPolicy: "strict-origin-when-cross-origin", allowFullscreen: true,
    src: `https://www.youtube-nocookie.com/embed/${key}?autoplay=1&playsinline=1&rel=0&hl=fr&cc_lang_pref=fr`});
  stage.replaceChildren(el("div", {className: "player"}, frame), el("a", {className: "mut ext", target: "_blank", rel: "noreferrer",
    href: `https://www.youtube.com/watch?v=${key}`, textContent: "La vidéo ne démarre pas ? L'ouvrir dans YouTube"}));
  stage.scrollIntoView({block: "nearest", behavior: "smooth"});
}
// des noms qu'on peut toucher pour ouvrir la filmographie
function crewLine(label, list) {
  if (!list?.length) return "";
  return el("div", {className: "crew"}, el("span", {className: "mut", textContent: label}),
    ...list.map(p => button(p.name, "", () => openPerson(p))));
}
function episodeRow(e) {
  const later = e.date && inDays(e.date) > 0;
  return el("div", {className: "episode"},
    el("span", {className: "still"}, picture(e.still, "", icon("tv"))),
    el("div", {className: "info"},
      el("b", {textContent: `${e.number}. ${e.name}`}),
      el("span", {className: "mut", textContent: [e.date ? (later ? "Le " : "") + longDay(e.date) : "Date non annoncée",
        e.runtime ? e.runtime + " min" : "", e.rating ? "★ " + e.rating.toFixed(1) : ""].filter(Boolean).join(", ")}),
      el("p", {textContent: e.summary || (later ? "Résumé pas encore publié." : "Pas de résumé.")}),
      crewLine("Réalisation", e.directors), crewLine("Scénario", e.writers), crewLine("Invités", e.guests)));
}
function seasonsBlock(d) {
  if (d.type !== "tv" || !d.seasons.length) return "";
  const list = el("div"), pills = el("div", {className: "pills"});
  let asked = 0;
  async function pick(n) {
    const ticket = ++asked;
    pills.querySelectorAll("button").forEach(b => b.setAttribute("aria-pressed", +b.dataset.v === n));
    list.replaceChildren(el("div", {className: "episode sk"}), el("div", {className: "episode sk"}));
    try {
      const s = await api(`/api/season?id=${d.id}&n=${n}`);
      if (ticket === asked) list.replaceChildren(s.summary ? el("p", {textContent: s.summary}) : "", ...s.episodes.map(episodeRow));
    } catch (e) { if (ticket === asked) list.replaceChildren(empty(e.message)); }
  }
  pills.append(...d.seasons.map(s => {
    const b = button(`Saison ${s.number}`, "", () => pick(s.number));
    b.dataset.v = s.number;
    return b;
  }));
  const block = section("Épisodes", pills, list);
  const open = button(`Voir les épisodes (${d.seasons.length} saison${d.seasons.length > 1 ? "s" : ""})`, "wide", () => {
    open.remove(); pills.hidden = list.hidden = false; pick(d.seasons.at(-1).number);
  });
  pills.hidden = list.hidden = true;
  block.append(open);
  return block;
}
function hero(r, d) {
  const art = picture(d?.backdrop || r.backdrop, "art", el("div", {className: "gap"}));
  const name = d?.logo ? el("img", {className: "titlelogo", alt: d.title, src: d.logo}) : el("h2", {textContent: d?.title || r.title});
  if (d?.logo) name.onerror = () => name.replaceWith(el("h2", {textContent: d.title}));
  return [art, name];
}
async function openWhere(r) {
  const ticket = ++whereTicket;
  sheet(...hero(r), el("p", {className: "mut", textContent: dateText(r)}), el("div", {className: "tags"}, note(r)),
    el("p", {textContent: r.summary}), el("p", {className: "mut", textContent: "Chargement de la fiche…"}));
  $("#sheet").scrollTop = 0;
  const later = api(`/api/dates?type=${r.type}&id=${r.id}`).catch(() => null);
  const slot = el("div"), follow = el("div"), stage = el("div"), others = el("div", {className: "tags facts"}), sound = el("div"), press = el("div"), wikiBox = el("div");
  const [w, t] = await Promise.allSettled([api(`/api/where?type=${r.type}&id=${r.id}`), api(`/api/title?type=${r.type}&id=${r.id}`)]);
  if (!$("#sheet").open || ticket !== whereTicket) return;
  if (w.status === "rejected") return sheet(...hero(r), el("p", {textContent: w.reason.message}), el("p", {textContent: r.summary}));
  const d = w.value, f = t.status === "fulfilled" ? t.value : null;
  later.then(when => { slot.replaceChildren(datesBlock(when)); follow.replaceChildren(followButton(r, when)); });
  const names = list => list.map(name => ({name, logo: ""}));
  const p = f?.platforms || {included: names(d.included), free: names(d.free), other: names(d.other), rent: names(d.rent), buy: names(d.buy)};
  const nothing = !Object.values(p).some(list => list.length);
  const videos = f?.videos || [];
  const facts = f ? [f.date ? f.date.slice(0, 4) : "", f.type === "tv" && f.seasons.length ? pl(f.seasons.length, "saison") : "",
    f.runtime ? (f.runtime >= 60 && f.type === "movie" ? Math.floor(f.runtime / 60) + " h " + String(f.runtime % 60).padStart(2, "0") : f.runtime + " min") : "",
    f.certificate && f.certificate !== "U" ? (/^\d+$/.test(f.certificate) ? "-" + f.certificate : f.certificate) : ""] : [dateText(r)];
  const tube = youtubeBlock(f?.title || r.title, r.type);
  sheet(...hero(r, f),
    el("div", {className: "tags facts"}, note(f || r), ...facts.filter(Boolean).map(chip), ...(f?.genres || []).map(chip)),
    others,
    f?.bought ? el("p", {className: "server yes", textContent: "Tu l'as acheté sur Apple TV"}) : "",
    videos.length ? button(videos[0].kind === "Bande-annonce" ? "Voir la bande-annonce" : "Voir la vidéo", "wide pri play",
      () => playVideo(videos[0], stage), "play") : "",
    stage,
    el("div", {className: "duo acts"},
      wishButton({...r, ...(f ? {title: f.title, year: f.year, poster: f.poster} : {})}, !!f?.wished),
      button("Extraits en vidéo", "wide", () => tube.scrollIntoView({block: "start", behavior: "smooth"}))),
    el("p", {className: "server" + (d.server ? " yes" : ""), textContent: d.server === null ? "Serveur impossible à vérifier" : d.server ? "Déjà sur ton serveur" : "Pas trouvé sur ton serveur"}),
    f?.tagline ? el("p", {className: "tagline", textContent: f.tagline}) : "",
    el("p", {textContent: f?.summary || r.summary || "Pas de résumé disponible."}),
    section("Où regarder", offerGroup("Inclus dans tes abonnements", p.included), offerGroup("Gratuit ou avec publicité", p.free),
      nothing ? el("p", {textContent: "Aucune offre référencée pour le moment."})
        : !p.included.length && !p.free.length ? el("p", {textContent: "Pas inclus dans tes abonnements."}) : "",
      moreOffers(p),
      r.type === "tv" ? el("p", {className: "mut", textContent: "Pour une série, l'offre peut varier selon la saison."}) : ""),
    slot,
    tube, wikiBox,
    sound, press,
    videos.length > 1 ? section("Vidéos et extraits", el("div", {className: "rail clips"}, ...videos.map(v => videoTile(v, stage)))) : "",
    f ? seasonsBlock(f) : "",
    f?.directors.length ? section(f.type === "tv" ? "Création" : "Réalisation", el("div", {className: "cast"}, ...f.directors.map(x => face(x)))) : "",
    ...[["Réalisation des épisodes", f?.directing], ["Scénario", f?.writers], ["D'après l'œuvre de", f?.authors]].map(([name, list]) =>
      list?.length ? section(name, el("div", {className: "cast"}, ...list.map(x => face(x, x.episodes ? x.episodes + " ép." : "")))) : ""),
    f?.cast.length ? section("Distribution", el("div", {className: "cast"}, ...f.cast.map(x => face(x, x.role)))) : "",
    f?.stills.length ? section("Images", ...slideshow(f.stills)) : "",
    f?.studios.length ? section(f.type === "tv" ? "Diffuseur" : "Studios", el("div", {className: "brands"}, ...f.studios.map(logoChip))) : "",
    f?.similar.length ? section("Dans le même genre", el("div", {className: "rail"}, ...f.similar.map(tile))) : "",
    t.status === "rejected" ? el("p", {className: "mut", textContent: "Fiche détaillée indisponible : " + t.reason.message}) : "",
    r.type === "movie" && d.server === false && S.config.radarr_url ? addButton(r) : "",
    r.type === "tv" && d.server === false && S.config.sonarr_url ? sonarrButton(r) : "",
    follow, seenButton(r));
  $("#sheet").scrollTop = 0;
  loadRatings(others, {...r, title: f?.title || r.title}, ticket);
  loadMusic(sound, r, ticket);
  loadWiki(wikiBox, r, f?.title || r.title, ticket);
  loadTitleNews(press, f?.title || r.title, f?.original, ticket);
  if (r.type === "movie" && d.server) api(`/api/playable?type=movie&id=${r.id}`).then(x => {
    if (!x.rk || ticket !== whereTicket) return;
    const langs = [x.audio.length ? "Audio : " + x.audio.join(", ") : "", x.subs.length ? "Sous-titres : " + x.subs.join(", ") : ""].filter(Boolean);
    $("#sheetBody .server")?.after(button("Lire sur la télé", "wide play", () => openPlayers(x.rk, r.title), "play"),
      ...langs.map(t => el("p", {className: "mut", textContent: t})));
  }).catch(() => {});
}
async function openPerson(p) {
  const ticket = ++whereTicket;
  const head = el("div", {className: "who"}, el("span", {className: "portrait"}, picture(p.photo, "", icon("film"))),
    el("div", {}, el("h2", {textContent: p.name}), el("p", {className: "mut", textContent: p.job || ""})));
  sheet(el("div", {className: "gap"}), head, el("p", {className: "mut", textContent: "Chargement de la filmographie…"}));
  $("#sheet").scrollTop = 0;
  let d;
  try { d = await api("/api/person?id=" + p.id); }
  catch (e) { if (ticket === whereTicket) sheet(el("div", {className: "gap"}), head, el("p", {textContent: e.message})); return; }
  if (!$("#sheet").open || ticket !== whereTicket) return;
  if (d.born) head.querySelector("p").textContent = "Naissance : " + dateText({date: d.born}) + (d.place ? " à " + d.place : "");
  const bio = el("p", {className: "bio", textContent: d.biography});
  bio.onclick = () => bio.classList.toggle("full");
  const block = (title, list) => list.length ? section(`${title} (${list.length})`, el("div", {className: "grid"}, ...list.map(tile))) : "";
  const blocks = [block("Réalisation", d.directed), block("À l'écran", d.acted)];
  const written = block("Scénario et œuvres", d.written || []);
  if (d.music?.length > Math.max(d.directed.length, d.acted.length)) blocks.unshift(block("Musique", d.music));
  else blocks.push(block("Musique", d.music || []));
  if (d.acted.length > d.directed.length * 2) blocks.reverse();
  if ((d.written?.length || 0) > Math.max(d.directed.length, d.acted.length)) blocks.unshift(written); else blocks.push(written);
  const follow = button("Suivre : être alerté de ses nouveautés", "wide", guard(async () => {
    await api("/api/follows", {person: p.id, name: d.name}); follow.disabled = true; follow.textContent = "Suivi"; loadFollows();
  }));
  sheet(el("div", {className: "gap"}), head, follow, d.biography ? bio : "", ...blocks);
}
async function loadPeople(query, box, current) {
  let d;
  try { d = await api("/api/people?q=" + encodeURIComponent(query)); } catch { return box.replaceChildren(); }
  if (!current()) return;
  box.replaceChildren(...(d.items.length ? [section("Réalisateurs, acteurs",
    el("div", {className: "cast"}, ...d.items.map(x => face(x, x.job))))] : []));
}
function wishButton(r, on) {
  const label = () => on ? "Retirer de ma liste" : "Ajouter à ma liste";
  const b = button(label(), "wide", guard(async () => {
    await api("/api/wish", {type: r.type, id: r.id, title: r.title, year: r.year, poster: r.poster, on: !on});
    on = !on; b.textContent = label(); toast(on ? "Ajouté à ta liste" : "Retiré de ta liste");
    loadWish();
  }));
  return b;
}
async function loadWish() {
  try {
    const d = await api("/api/wish");
    $("#wishBlock").hidden = !d.items.length;
    $("#wishRail").replaceChildren(...d.items.map(tile));
  } catch { $("#wishBlock").hidden = true; }
}
function seenButton(r) {
  const b = button(r.seen ? "Le proposer à nouveau" : "Déjà vu, ne plus proposer", "wide", guard(async () => {
    await api("/api/seen", {type: r.type, id: r.id, on: !r.seen});
    r.seen = !r.seen; closeSheet(); toast(r.seen ? "Ne sera plus proposé" : "Pourra être proposé");
    if (tab === "where" && whereKind === "foryou") loadForYou();
    if (tab === "home") loadHome();
  }));
  return b;
}
let whereKind = "foryou", fy = null, fyTicket = 0;
function serverTile(r) {
  return r.thumb ? {...r, poster: `/api/image?p=${encodeURIComponent(r.thumb)}&w=342&h=513`,
    backdrop: `/api/image?p=${encodeURIComponent(r.thumb)}&w=640&h=360`} : r;
}
async function loadForYou() {
  const ticket = ++fyTicket;
  if (!fy) $("#fyRows").replaceChildren(el("div", {className: "rail"}, ...skeletons(4)));
  try { fy = await api("/api/foryou"); }
  catch (e) { return $("#fyRows").replaceChildren(empty(e.message)); }
  if (ticket !== fyTicket) return;
  $("#fyInfo").textContent = `Déjà vus : ${pl(fy.seen.movies, "film")} et ${pl(fy.seen.shows, "série")}.` + (fy.error ? " " + fy.error : "");
  $("#fyRandom").hidden = !fy.pick;
  $("#fyRows").replaceChildren(...(fy.rows.length ? fy.rows.map(row => el("div", {}, el("h2", {textContent: row.title}),
    el("div", {className: "rail"}, ...row.items.map(r => tile(serverTile(r)))))) : [empty("Pas encore de proposition. Active un abonnement ou regarde un premier film.")]));
}
$("#fyRandom").onclick = () => {
  const all = fy.rows.flatMap(r => r.items), good = all.filter(r => (r.imdb || r.tmdb || 0) >= 7);
  const pool = good.length ? good : all;
  openWhere(serverTile(pool[Math.floor(Math.random() * pool.length)]));
};
document.querySelectorAll("#whereKind button").forEach(b => b.onclick = () => {
  whereKind = b.dataset.v; segment($("#whereKind"), whereKind);
  $("#where").dataset.k = whereKind;
  $("#catView").hidden = $("#tonightView").hidden = true; segmentCat("");
  $("#history").hidden = whereKind !== "seen";
  if (whereKind === "seen") loadHistory();
  $("#forYou").hidden = whereKind !== "foryou"; $("#soon").hidden = whereKind !== "soon"; $("#whereAll").hidden = whereKind !== "all";
  if (whereKind === "foryou") loadForYou();
  if (whereKind === "soon") loadSoon();
});

/* ---------- catégories ---------- */
let catInfo = {items: [], genres: [], languages: [], ages: []};
const catSpec = id => catInfo.items.find(c => c.id === id);
const about = c => [c.genres.map(g => catInfo.genres.find(x => x.key === g)?.name).join(", "),
  c.language ? catInfo.languages.find(x => x.key === c.language)?.name : "", c.age ? `jusqu'à ${c.age} ans (films)` : "",
  c.min ? `IMDb ${c.min} et plus` : "", c.year ? `depuis ${c.year}` : "", c.maxrun ? `${c.maxrun} min maxi (films)` : "",
  c.keyword ? "mot-clé " + c.keyword.name : ""].filter(Boolean).join(", ");
let cat = "", catLang = "ko", catKind = "movie", catSort = "imdb", catPage = 1, catTicket = 0;
function segmentCat(value) {
  document.querySelectorAll("#whereCats button").forEach(b => b.setAttribute("aria-pressed", b.dataset.cat === value));
}
function openCategory(name) {
  const spec = catSpec(name);
  if (!spec) return;
  cat = name; catKind = name === "dramas" ? "tv" : "movie";
  $("#catMine").checked = spec.mine;
  open_("where");
  $("#where").dataset.k = "";
  whereKind = "cat"; segment($("#whereKind"), whereKind); segmentCat(name);
  for (const id of ["forYou", "soon", "history", "whereAll", "tonightView"]) $("#" + id).hidden = true;
  $("#catView").hidden = false;
  $("#catTitle").textContent = spec.name; $("#catAbout").textContent = about(spec);
  segment($("#catKind"), catKind);
  $("#catLang").hidden = name !== "dramas"; segment($("#catLang"), catLang);
  loadCategory();
}
async function loadCategory(more) {
  const ticket = ++catTicket;
  catPage = more ? catPage + 1 : 1;
  if (!more) $("#catGrid").replaceChildren(...skeletons(9));
  $("#catMore").hidden = true; $("#catInfo").textContent = "";
  let d;
  try { d = await api("/api/discover?" + new URLSearchParams({cat, lang: catLang, type: catKind, sort: catSort, page: catPage, all: $("#catMine").checked ? "0" : "1"})); }
  catch (e) { if (ticket === catTicket) $("#catGrid").replaceChildren(empty(e.message)); return; }
  if (ticket !== catTicket) return;
  const tiles = d.items.map(tile);
  if (more) $("#catGrid").append(...tiles);
  else $("#catGrid").replaceChildren(...(tiles.length ? tiles : [empty("Rien trouvé avec ce choix.")]));
  $("#catMore").hidden = !d.more;
}
const CAT_COLORS = ["var(--ok)", "#c08bff", "var(--bad)", "var(--accent)", "#4cc3ff", "#ff8fc7"];
function drawCats(d) {
  catInfo = d;
  for (const id of ["#homeCats", "#whereCats"]) $(id).replaceChildren(...d.items.map((c, n) => {
    const b = button(c.name, "", () => openCategory(c.id));
    b.dataset.cat = c.id; b.ariaPressed = c.id === cat && id === "#whereCats";
    b.style.borderBottomColor = CAT_COLORS[n % CAT_COLORS.length];
    return b;
  }));
}
async function loadCats() {
  try { drawCats(await api("/api/categories")); } catch { /* les boutons reviendront à la prochaine visite */ }
}
function choices(values, chosen, label) {          // pastilles à cocher
  const set = new Set(chosen);
  const box = el("div", {className: "choices", role: "group", ariaLabel: label}, ...values.map(v => {
    const b = button(v.name, "", () => { set.has(v.key) ? set.delete(v.key) : set.add(v.key); b.ariaPressed = set.has(v.key); });
    b.ariaPressed = set.has(v.key);
    return b;
  }));
  return {box, set};
}
const field = (label, control) => el("label", {className: "f"}, label, control);
const select = (values, value) => {
  const s = el("select", {}, ...values.map(([v, t]) => el("option", {value: v, textContent: t})));
  s.value = String(value);
  return s;
};
function editCategory(c) {
  const name = el("input", {value: c?.name || "", maxLength: 24});
  const genres = choices(catInfo.genres, c?.genres || [], "Genres voulus"), without = choices(catInfo.genres, c?.without || [], "Genres exclus");
  const language = select(catInfo.languages.map(l => [l.key, l.name]), c?.language || "");
  const age = select(catInfo.ages.map(a => [a, a ? `${a} ans maximum` : "Tous les âges"]), c?.age || 0);
  const min = select([0, 5, 6, 7, 8].map(n => [n, n ? `IMDb ${n} et plus` : "Toutes les notes"]), c?.min || 0);
  const maxrun = select([0, 90, 105, 135].map(n => [n, n ? `${n} min maximum` : "Toutes les durées"]), c?.maxrun || 0);
  const year = el("input", {type: "number", inputMode: "numeric", min: 1900, max: 2100, value: c?.year || "", placeholder: "Toutes"});
  const word = el("input", {value: c?.keyword?.name || "", maxLength: 40, placeholder: "En anglais : heist, zombie, christmas"});
  const mine = el("input", {type: "checkbox", checked: !!c?.mine}), alert = el("input", {type: "checkbox", checked: !!c?.alert});
  sheet(el("div", {className: "gap"}), el("h2", {textContent: c ? "Modifier la catégorie" : "Nouvelle catégorie"}),
    field("Nom", name), el("h4", {textContent: "Genres voulus"}), genres.box, el("h4", {textContent: "Genres exclus"}), without.box,
    field("Langue d'origine", language), field("Âge (films)", age), field("Note", min), field("Durée (films)", maxrun),
    field("Sortis depuis l'année", year), field("Mot-clé", word),
    el("label", {className: "sw"}, "Seulement dans mes abonnements", mine),
    el("label", {className: "sw"}, "M'alerter des nouveautés", alert),
    button("Enregistrer", "wide pri", guard(async () => {
      drawCats(await api("/api/categories", {id: c?.id, name: name.value, genres: [...genres.set], without: [...without.set],
        language: language.value, age: age.value, min: min.value, maxrun: maxrun.value, year: year.value,
        keyword: word.value, mine: mine.checked, alert: alert.checked}));
      closeSheet(); toast("Catégorie enregistrée");
    })));
  $("#sheet").scrollTop = 0;
}
function categorySheet() {
  sheet(el("div", {className: "gap"}), el("h2", {textContent: "Mes catégories"}),
    ...catInfo.items.map(c => el("div", {className: "version"}, el("p", {}, el("b", {textContent: c.name})),
      el("p", {className: "mut", textContent: about(c) || "Tous les titres"}),
      el("div", {className: "duo"}, button("Modifier", "", () => editCategory(c)),
        button("Supprimer", "bad", guard(async () => {
          if (!confirm(`Supprimer la catégorie « ${c.name} » ?`)) return;
          drawCats(await api("/api/categories", {remove: c.id})); categorySheet();
        }))))),
    button("Nouvelle catégorie", "wide pri", () => editCategory()),
    button("Rétablir les catégories d'origine", "wide", guard(async () => {
      if (!confirm("Remplacer tes catégories par celles d'origine ?")) return;
      drawCats(await api("/api/categories", {reset: true})); categorySheet();
    })));
  $("#sheet").scrollTop = 0;
}
$("#catEdit").onclick = categorySheet;

/* ---------- mes alertes ---------- */
const nextLine = a => `${a.title}${a.sub ? " " + a.sub : ""}`;
const nextWhen = a => `${a.live ? "En ce moment" : weekday(a.start) + " à " + hour(a.start)}, ${a.channel}`;
function matchRow(label, a) {
  const b = el("button", {type: "button", className: "soonRow"}, el("span", {className: "info"},
    el("span", {className: "tag", textContent: label}), el("b", {textContent: nextLine(a)}), el("span", {textContent: nextWhen(a)})));
  b.onclick = () => tvSheet(a);
  return b;
}
function drawFollowNext(d) {
  const next = d.items.flatMap(f => f.next.slice(0, 2).map(a => [f.label, a])).sort((x, y) => x[1].start - y[1].start);
  const seen = new Set(), unique = next.filter(([, a]) => !seen.has(a.start + a.channel) && seen.add(a.start + a.channel));
  $("#followBlock").hidden = !unique.length;
  $("#followNext").replaceChildren(...unique.slice(0, 4).map(([label, a]) => matchRow(label, a)));
}
async function loadFollows() {
  try { drawFollowNext(await api("/api/follows")); } catch { $("#followBlock").hidden = true; }
}
async function followSheet(known) {
  const ticket = ++whereTicket;
  if (!known) sheet(el("div", {className: "gap"}), el("p", {className: "mut", textContent: "Lecture du programme…"}));
  let d = known;
  try { d = d || await api("/api/follows"); }
  catch (e) { return sheet(el("div", {className: "gap"}), el("p", {textContent: e.message})); }
  if (!$("#sheet").open || ticket !== whereTicket) return;
  drawFollowNext(d);
  const send = body => guard(async () => { await followSheet(await api("/api/follows", body)); });
  const word = el("input", {maxLength: 60, placeholder: "Équipe, joueur, émission, thème"});
  const sport = select([["", "Tous les programmes"], ["foot", "Football"], ["rugby", "Rugby"], ["f1", "Formule 1"],
    ["moto", "Moto"], ["tennis", "Tennis"], ["basket", "Basket"], ["show", "Émission TV"]], "");
  const top = $("#sheet").scrollTop;
  sheet(el("div", {className: "gap"}), el("h2", {textContent: "Mes alertes"}),
    el("p", {className: "mut", textContent: "Notification quand c'est annoncé au programme, le matin même et 30 minutes avant (adresse ntfy à saisir dans les réglages). Le programme couvre 5 jours."}),
    ...d.items.map(f => el("div", {className: "version"}, el("p", {}, el("b", {textContent: f.label})),
      ...(f.kind === "person" ? [el("p", {className: "mut", textContent: "Ses nouveaux films et séries"})]
        : f.next.length ? f.next.slice(0, 3).map(a => el("p", {className: "when", textContent: `${nextLine(a)} : ${nextWhen(a)}`}))
          : [el("p", {className: "mut", textContent: "Rien au programme pour le moment."})]),
      button("Ne plus suivre", "wide", send({remove: f.id})))),
    el("h3", {textContent: "Suivre en un geste"}),
    el("div", {className: "choices"}, ...d.presets.map(p => button(p.label, "", send({preset: p.key})))),
    el("h3", {textContent: "Autre chose"}), field("Mot à repérer", word), field("Dans", sport),
    button("Suivre", "wide pri", guard(async () => {
      await followSheet(await api("/api/follows", {word: word.value, sport: sport.value, show: sport.value === "show"})); toast("Alerte ajoutée");
    })),
    el("p", {className: "mut", textContent: "Pour un acteur ou un réalisateur, ouvre sa page puis « Suivre »."}),
    el("a", {className: "wideLink", href: "/api/calendar.ics", download: "rendez-vous.ics", textContent: "Ajouter au calendrier du téléphone"}));
  $("#sheet").scrollTop = known ? top : 0;
}
$("#followManage").onclick = () => followSheet();

/* ---------- bandes-annonces à venir ---------- */
async function loadTrailers() {
  let d;
  try { d = await api("/api/trailers"); } catch { return void ($("#trailerBlock").hidden = true); }
  $("#trailerBlock").hidden = !d.items.length;
  $("#trailerRail").replaceChildren(...d.items.map(t => {
    const date = `${t.label} le ${dateText(t)}`;
    const b = el("button", {type: "button", className: "clip"},
      el("span", {className: "thumbv"}, picture(`https://i.ytimg.com/vi/${encodeURIComponent(t.video.key)}/mqdefault.jpg`, "", ""), icon("play")),
      el("span", {className: "name", textContent: t.title}), el("span", {className: "sub", textContent: date}));
    b.onclick = () => {
      ++whereTicket;
      const stage = el("div");
      sheet(el("div", {className: "gap"}), el("h2", {textContent: t.title}), el("p", {className: "mut", textContent: date}), stage,
        el("p", {textContent: t.summary}), button("Voir la fiche complète", "wide pri", () => openWhere(t)), wishButton(t, false));
      playVideo(t.video, stage);
      $("#sheet").scrollTop = 0;
    };
    return b;
  }));
}

/* ---------- notes, musique ---------- */
async function loadRatings(box, r, ticket) {
  let d;
  try { d = await api("/api/ratings?" + new URLSearchParams({type: r.type, id: r.id, title: r.title})); } catch { return; }
  if (ticket !== whereTicket) return;
  box.replaceChildren(d.meta ? metaBadge(Number(d.meta)) : "", d.rt ? chip(`Rotten Tomatoes ${d.rt} %`) : "",
    el("a", {className: "tag out", textContent: "Voir sur AlloCiné", href: d.allocine, target: "_blank", rel: "noopener noreferrer"}),
    d.error ? el("p", {className: "mut small", textContent: d.error}) : "",
    !d.has_key ? el("p", {className: "mut small", textContent: "Pour voir Metacritic et Rotten Tomatoes : ajoutez une clé OMDb gratuite dans Réglages, Connexions et clés."})
      : !d.meta && !d.error ? el("p", {className: "mut small", textContent: "Pas de note Metacritic pour ce titre."}) : "");
}
const player = new Audio();
let playing = null;
function stopMusic() {
  player.pause();
  if (playing) playing.classList.remove("on");
  playing = null;
}
player.onended = stopMusic;
$("#sheet").addEventListener("close", stopMusic);
function trackRow(t, n) {
  const length = t.seconds ? `${Math.floor(t.seconds / 60)}:${String(t.seconds % 60).padStart(2, "0")}` : "";
  const b = el("button", {type: "button", className: "track", disabled: !t.preview},
    el("span", {className: "num", textContent: n + 1}), el("span", {className: "info"}, el("b", {textContent: t.name}),
      el("span", {textContent: t.artist})), el("span", {className: "len", textContent: length}), t.preview ? icon("play") : "");
  b.onclick = () => {
    if (playing === b) return stopMusic();
    stopMusic(); playing = b; b.classList.add("on");
    player.src = t.preview; player.play().catch(() => { stopMusic(); toast("Lecture impossible"); });
  };
  return b;
}
async function loadMusic(box, r, ticket) {
  stopMusic();
  let d;
  try { d = await api(`/api/music?type=${r.type}&id=${r.id}`); } catch { return; }
  if (ticket !== whereTicket) return;
  const links = el("div", {className: "tags facts"}, ...d.links.map(([name, href]) =>
    el("a", {className: "tag out", textContent: name, href, target: "_blank", rel: "noopener noreferrer"})));
  const rest = el("div", {hidden: true}, ...d.tracks.slice(6).map((t, n) => trackRow(t, n + 6)));
  const more = d.tracks.length > 6 ? button(`Voir les ${d.tracks.length} titres`, "wide", () => { rest.hidden = false; more.remove(); }) : "";
  box.replaceChildren(section("Musique",
    d.composers.length ? el("div", {className: "cast"}, ...d.composers.map(c => face(c, "Compositeur"))) : "",
    d.album ? el("div", {className: "album"}, picture(d.album.cover, "", icon("film")),
      el("div", {}, el("b", {textContent: d.album.name}), el("p", {className: "mut", textContent: d.album.artist}))) : "",
    ...d.tracks.slice(0, 6).map(trackRow), rest, more,
    d.tracks.length ? el("p", {className: "mut", textContent: "Extraits de 30 secondes fournis par Apple Music."})
      : el("p", {className: "mut", textContent: d.failed ? "Apple Music ne répond pas pour le moment." : "Pas d'album trouvé : cherche avec les liens ci-dessous."}),
    links));
}

/* ---------- actualités ---------- */
let newsData = [];
const ago = t => {
  const h = Math.floor((Date.now() / 1000 - t) / 3600);
  return !t ? "" : h < 1 ? "à l'instant" : h < 24 ? `il y a ${h} h` : h < 48 ? "hier" : `il y a ${Math.floor(h / 24)} jours`;
};
const newsRow = x => el("a", {className: "newsRow", href: x.url, target: "_blank", rel: "noopener noreferrer"},
  el("span", {className: "mini"}, picture(x.image, "", icon("film"))),
  el("span", {className: "info"}, el("b", {textContent: x.title}), el("span", {textContent: [x.source, ago(x.time)].filter(Boolean).join(", ")})));
let newsKind = "all";
const newsShown = () => newsData.filter(x => newsKind === "all" ? x.kind !== "other" : x.kind === newsKind);
function newsCard(x, summary) {          // l'article, puis la fiche du titre dont il parle
  return el("div", {}, newsRow(x), summary ? el("p", {className: "mut small", textContent: x.summary}) : "",
    x.related ? button("Voir la fiche : " + x.related.title, "wide related",
      () => openWhere({...x.related, date: "", summary: "", imdb: null})) : "");
}
function drawNews() {
  const list = newsShown();
  $("#newsList").replaceChildren(...(list.length ? list.slice(0, 4).map(x => newsCard(x)) : [empty("Pas d'actu sur ce sujet pour le moment.")]));
}
async function loadNews() {
  let d;
  try { d = await api("/api/news"); } catch { return void ($("#newsBlock").hidden = true); }
  newsData = d.items;
  $("#newsBlock").hidden = !d.items.length;
  drawNews();
}
document.querySelectorAll("#newsKind button").forEach(b => b.onclick = () => { newsKind = b.dataset.v; segment($("#newsKind"), newsKind); drawNews(); });
async function loadTitleNews(box, title, original, ticket) {
  let d;
  try { d = await api("/api/news?" + new URLSearchParams({title, original: original || ""})); } catch { return; }
  if (ticket !== whereTicket) return;
  box.replaceChildren(section("Actus sur ce titre", ...(d.items.length ? d.items.map(newsRow)
      : [el("p", {className: "mut", textContent: "Aucun article récent dans tes flux."})]),
    el("a", {className: "wideLink", textContent: "Chercher sur Google Actualités", target: "_blank", rel: "noopener noreferrer",
      href: "https://news.google.com/search?hl=fr&gl=FR&ceid=FR%3Afr&q=" + encodeURIComponent(`"${title}"`)})));
}
$("#newsMore").onclick = () => {
  ++whereTicket;
  sheet(el("div", {className: "gap"}), el("h2", {textContent: "Actus cinéma et séries"}),
    ...newsShown().map(x => newsCard(x, true)));
  $("#sheet").scrollTop = 0;
};

/* ---------- achats Apple TV ---------- */
async function buySheet(result) {
  const ticket = ++whereTicket;
  let d = result;
  try { d = d || await api("/api/purchases"); } catch (e) { return toast(e.message); }
  if (ticket !== whereTicket) return;
  const list = el("textarea", {rows: 6, placeholder: "Un titre par ligne, par exemple :\nDune (2021)\nOppenheimer", ariaLabel: "Liste de mes achats", value: result?.left?.join("\n") || ""});
  const file = el("input", {type: "file", accept: ".csv,.txt,text/csv,text/plain", ariaLabel: "Fichier CSV d'Apple"});
  file.onchange = guard(async () => { if (file.files[0]) list.value = (await file.files[0].text()).slice(0, 200000); });
  const send = button("Ajouter à mes achats", "wide pri", guard(async () => {
    send.disabled = true; send.textContent = "Recherche des titres…";
    try {
      const r = await api("/api/purchases", {text: list.value});
      toast(pl(r.added, "titre reconnu", "titres reconnus")); buySheet(r);
    } finally { send.disabled = false; send.textContent = "Ajouter à mes achats"; }
  }));
  sheet(el("div", {className: "gap"}), el("h2", {textContent: "Mes achats Apple TV"}),
    el("p", {className: "mut", textContent: "Apple ne permet pas de lire tes achats automatiquement. Colle leurs titres ci-dessous, ou choisis le fichier CSV reçu après une demande sur privacy.apple.com (Apple Media Services)."}),
    list, file, send,
    result?.missed?.length ? el("p", {textContent: "Non reconnus : " + result.missed.slice(0, 20).join(", ")}) : "",
    result?.left?.length ? el("p", {textContent: `${result.left.length} lignes restent dans la zone : relance l'ajout.`}) : "",
    d.items.length ? el("h3", {textContent: pl(d.items.length, "achat enregistré", "achats enregistrés")}) : "",
    ...d.items.map(i => el("div", {className: "version"},
      el("p", {}, el("b", {textContent: i.title}), ` ${i.year}`, i.owned ? " (aussi sur ton serveur)" : ""),
      i.line && i.line !== i.title ? el("p", {className: "mut", textContent: "Ligne d'origine : " + i.line}) : "",
      el("div", {className: "duo"}, button("Voir la fiche", "", () => openWhere(i)),
        button("Retirer", "bad", guard(async () => buySheet(await api("/api/purchases", {type: i.type, remove: i.id}))))))));
  if (!result) $("#sheet").scrollTop = 0;
}
$("#buyOpen").onclick = () => buySheet();

document.querySelectorAll("#catKind button").forEach(b => b.onclick = () => { catKind = b.dataset.v; segment($("#catKind"), catKind); loadCategory(); });
document.querySelectorAll("#catLang button").forEach(b => b.onclick = () => { catLang = b.dataset.v; segment($("#catLang"), catLang); loadCategory(); });
document.querySelectorAll("#catSort button").forEach(b => b.onclick = () => { catSort = b.dataset.v; segment($("#catSort"), catSort); loadCategory(); });
$("#catMine").onchange = () => loadCategory();
$("#catMore").onclick = () => loadCategory(true);

/* ---------- ce soir, reprendre, lire sur la télé ---------- */
let tnWho = "all", tnMax = "0", tnTicket = 0;
function openTonight() {
  open_("where");
  $("#where").dataset.k = "";
  whereKind = "tonight"; segment($("#whereKind"), whereKind); segmentCat("");
  for (const id of ["forYou", "soon", "history", "whereAll", "catView"]) $("#" + id).hidden = true;
  $("#tonightView").hidden = false;
  loadTonight();
}
async function loadTonight() {
  const ticket = ++tnTicket;
  $("#tnInfo").textContent = "Je regarde la télé, tes abonnements et ton serveur…";
  $("#tnRows").replaceChildren(el("div", {className: "rail"}, ...skeletons(4)));
  let d;
  try { d = await api(`/api/tonight?who=${tnWho}&max=${tnMax}`); }
  catch (e) { if (ticket === tnTicket) { $("#tnInfo").textContent = ""; $("#tnRows").replaceChildren(empty(e.message)); } return; }
  if (ticket !== tnTicket) return;
  $("#tnInfo").textContent = d.errors.join(" ");
  const rail = (title, items) => items.length ? el("div", {}, el("h2", {textContent: title}), el("div", {className: "rail"}, ...items)) : "";
  const rows = [rail("Dans tes abonnements", d.abos.map(tile)),
    rail("Sur ton serveur, pas encore vus", d.server.map(r => tile(serverTile(r))))];
  $("#tnRows").replaceChildren(d.tv.length ? el("div", {}, el("h2", {textContent: "À la télé"}), ...d.tv.map(tvRow)) : "", ...rows);
  if (!d.tv.length && !d.abos.length && !d.server.length) $("#tnRows").replaceChildren(empty("Rien avec ces critères. Essaie une durée plus longue."));
}
$("#tonightBtn").onclick = openTonight;
document.querySelectorAll("#tnWho button").forEach(b => b.onclick = () => { tnWho = b.dataset.v; segment($("#tnWho"), tnWho); loadTonight(); });
document.querySelectorAll("#tnMax button").forEach(b => b.onclick = () => { tnMax = b.dataset.v; segment($("#tnMax"), tnMax); loadTonight(); });

const thumbUrl = (path, w, h) => `/api/image?p=${encodeURIComponent(path)}&w=${w}&h=${h}`;
async function loadDeck() {
  let d;
  try { d = await api("/api/deck"); } catch { return void ($("#deckBlock").hidden = true); }
  $("#deckBlock").hidden = !d.items.length;
  $("#deckRail").replaceChildren(...d.items.map(i => {
    const b = el("button", {type: "button", className: "tile"},
      el("div", {className: "cover"}, picture(i.thumb ? thumbUrl(i.thumb, 342, 513) : "", "", icon("film")),
        el("progress", {max: 1, value: i.progress, ariaLabel: "Avancement"})),
      el("span", {className: "name", textContent: i.title}), el("span", {className: "sub", textContent: i.sub}));
    b.onclick = () => {
      sheet(el("div", {className: "gap"}), el("h2", {textContent: i.title}),
        el("p", {className: "mut", textContent: [i.episode, i.sub].filter(Boolean).join(", ")}),
        el("p", {textContent: i.summary}), button("Lire sur la télé", "wide pri play", () => openPlayers(i.rk, i.title), "play"));
      $("#sheet").scrollTop = 0;
    };
    return b;
  }));
}
async function openPlayers(rk, title) {
  const ticket = ++whereTicket;
  const head = () => [el("div", {className: "gap"}), el("h2", {textContent: title})];
  sheet(...head(), el("p", {className: "mut", textContent: "Recherche des lecteurs allumés…"}));
  let d;
  try { d = await api("/api/players"); }
  catch (e) { return sheet(...head(), el("p", {textContent: e.message})); }
  if (!$("#sheet").open || ticket !== whereTicket) return;
  sheet(...head(), ...(d.items.length
    ? d.items.map(p => button(p.name, "wide pri play", guard(async () => {
        await api("/api/play", {rk, player: p.id}); closeSheet(); toast("Lecture lancée sur " + p.name);
      }), "play"))
    : [el("p", {textContent: "Aucun lecteur visible. Ouvre Plex sur la télé, puis réessaie. Certaines télés ne se laissent pas piloter."})]),
    button("Réessayer", "wide", () => openPlayers(rk, title)));
}

/* ---------- recherche par thème ---------- */
const THEMES = ["Dinosaures", "Voyage dans le temps", "Absurde", "Zombies", "Espace", "Braquage", "Super-héros", "Robots et IA",
  "Pirates", "Magie", "Dragons", "Survie", "Histoire vraie", "Twist final", "Fin du monde", "Enquête", "Espionnage", "Arts martiaux", "Animaux", "Noël"];
let theme = "", themeKind = "movie", themeSort = "popular", themePage = 1, themeWord = "", themeTicket = 0;
function openTheme(name) {
  theme = name.trim();
  if (theme.length < 2) return;
  $("#themeQuery").value = theme;
  $("#themeChips").querySelectorAll("button").forEach(b => b.ariaPressed = b.textContent === theme);
  loadTheme().then(() => $("#themeKind").scrollIntoView({block: "start"}));
}
async function loadTheme(more) {
  const ticket = ++themeTicket;
  themePage = more === true ? themePage + 1 : 1;
  $("#themeBox").hidden = false;
  $("#themeInfo").textContent = "Recherche…";
  $("#themeMore").hidden = true;
  if (themePage === 1) { $("#themeGrid").replaceChildren(); $("#themeKeep").hidden = true; }
  let d;
  try {
    d = await api("/api/theme?" + new URLSearchParams({q: theme, type: themeKind, sort: themeSort, page: themePage,
      mine: $("#themeMine").checked ? "1" : "0"}));
  } catch (e) { if (ticket === themeTicket) $("#themeInfo").textContent = e.message; return; }
  if (ticket !== themeTicket) return;
  themeWord = d.keyword;
  $("#themeGrid").append(...d.items.map(tile));
  $("#themeInfo").textContent = $("#themeGrid").childElementCount ? ""
    : "Rien trouvé. Essaie un autre mot, ou son équivalent en anglais.";
  $("#themeMore").hidden = !d.more;
  $("#themeKeep").hidden = !$("#themeGrid").childElementCount;
}
$("#themeChips").replaceChildren(...THEMES.map(name => {
  const b = button(name, "", () => openTheme(name)); b.ariaPressed = false; return b;
}));
$("#themeForm").onsubmit = e => { e.preventDefault(); $("#themeQuery").blur(); openTheme($("#themeQuery").value); };
for (const [id, set] of [["#themeKind", v => themeKind = v], ["#themeSort", v => themeSort = v]])
  document.querySelectorAll(id + " button").forEach(b => b.onclick = () => { set(b.dataset.v); segment($(id), b.dataset.v); loadTheme(); });
$("#themeMine").onchange = () => loadTheme();
$("#themeMore").onclick = () => loadTheme(true);
$("#themeKeep").onclick = guard(async () => {
  drawCats(await api("/api/categories", {name: theme.slice(0, 24), keyword: themeWord, mine: $("#themeMine").checked}));
  $("#themeKeep").hidden = true; toast("Catégorie ajoutée à l'accueil");
});

/* ---------- meilleurs films récents ---------- */
let gemDays = "30", gemMin = "7", gemList = [], gemTicket = 0;
async function loadGems() {
  const ticket = ++gemTicket;
  $("#gemBlock").hidden = !S.config.tmdb_key;
  if (!S.config.tmdb_key) return;
  $("#gemInfo").textContent = "Recherche des meilleurs films…";
  $("#gemRail").replaceChildren(...skeletons(4));
  $("#gemAll").hidden = true;
  let d;
  try { d = await api("/api/gems?" + new URLSearchParams({days: gemDays, min: gemMin})); }
  catch (e) { if (ticket === gemTicket) { $("#gemInfo").textContent = e.message; $("#gemRail").replaceChildren(); } return; }
  if (ticket !== gemTicket) return;
  gemList = d.items;
  $("#gemInfo").textContent = !gemList.length ? "Aucun film à ce niveau sur cette période : élargis la durée ou baisse la note."
    : `${pl(gemList.length, "film")} pas encore ${gemList.length > 1 ? "vus" : "vu"}${d.rated ? "" : " (note TMDB, IMDb indisponible)"}`;
  $("#gemRail").replaceChildren(...gemList.slice(0, 12).map(tile));
  $("#gemAll").hidden = gemList.length <= 3;
}
for (const [id, set] of [["#gemDays", v => gemDays = v], ["#gemMin", v => gemMin = v]])
  document.querySelectorAll(id + " button").forEach(b => b.onclick = () => { set(b.dataset.v); segment($(id), b.dataset.v); loadGems(); });
$("#gemAll").onclick = () => {
  ++whereTicket;
  sheet(el("div", {className: "gap"}), el("h2", {textContent: "Les meilleurs films récents"}),
    el("div", {className: "grid"}, ...gemList.map(tile)));
  $("#sheet").scrollTop = 0;
};

/* ---------- pépites ---------- */
async function loadGreat() {             // en arrière-plan : films et séries 8+ pas encore vus
  try {
    const [m, s] = await Promise.all(["movie", "tv"].map(type => api(`/api/discover?type=${type}&sort=imdb&min=${GREAT}&unseen=1`)));
    const mix = m.items.flatMap((x, n) => [x, s.items[n]]).concat(s.items.slice(m.items.length)).filter(Boolean).slice(0, 20);
    $("#greatBlock").hidden = !mix.length;
    $("#greatRail").replaceChildren(...mix.map(tile));
  } catch { $("#greatBlock").hidden = true; }
}

/* ---------- historique ---------- */
let past = null, hKind = "all", hShown = 60;
async function loadHistory() {
  if (!past) $("#hInfo").textContent = "Lecture de l'historique…";
  try { past = await api("/api/history"); }
  catch (e) { $("#hInfo").textContent = ""; return $("#hRows").replaceChildren(empty(e.message)); }
  drawHistory();
}
function historyRow(i) {
  const date = i.when ? new Date(i.when * 1000).toLocaleDateString("fr-FR", {day: "numeric", month: "long"}) : "";
  const facts = [{movie: "Film", tv: "Série", other: "Vidéo"}[i.type] + (i.year ? " de " + i.year : ""),
    i.type === "tv" && i.episodes ? pl(i.episodes, "épisode vu", "épisodes vus") : i.plays > 1 ? `vu ${i.plays} fois` : "",
    date ? "le " + date : ""].filter(Boolean);
  const poster = i.thumb ? img(i.thumb, 200, 300) : i.poster;
  const open = i.id && i.type !== "other";
  const b = el("button", {type: "button", className: "soonRow", disabled: !open},
    el("span", {className: "mini"}, picture(poster, "", icon(i.type === "tv" ? "tv" : "film"))),
    el("span", {className: "info"}, el("b", {textContent: i.title}), el("span", {textContent: facts.join(", ")}),
      i.owned ? el("span", {className: "tag", textContent: "Sur ton serveur"}) : ""));
  if (open) b.onclick = () => openWhere({...i, seen: i.type === "movie", summary: "", date: "",
    poster, backdrop: ""});
  return b;
}
function drawHistory() {
  if (!past) return;
  const q = plain($("#hQuery").value);
  const list = past.items.filter(i => (hKind === "all" || i.type === hKind) && plain(i.title + " " + i.year).includes(q));
  const count = t => list.filter(i => i.type === t).length;
  $("#hInfo").textContent = `${pl(count("movie"), "film")}, ${pl(count("tv"), "série")}, ${pl(count("other"), "autre")}.`
    + (past.error ? " " + past.error : "");
  const months = new Map();
  for (const i of list.slice(0, hShown)) {
    const name = i.when ? new Date(i.when * 1000).toLocaleDateString("fr-FR", {month: "long", year: "numeric"}) : "date inconnue";
    months.set(name, [...months.get(name) || [], i]);
  }
  $("#hRows").replaceChildren(...(list.length ? [...months].map(([name, rows]) => el("div", {},
    el("h2", {textContent: name[0].toUpperCase() + name.slice(1)}), ...rows.map(historyRow)))
    : [empty("Rien dans l'historique avec ces filtres.")]));
  $("#hMore").hidden = list.length <= hShown;
}
$("#hQuery").oninput = () => { hShown = 60; drawHistory(); };
$("#hMore").onclick = () => { hShown += 60; drawHistory(); };
document.querySelectorAll("#hKind button").forEach(b => b.onclick = () => {
  hKind = b.dataset.v; hShown = 60; segment($("#hKind"), hKind); drawHistory();
});

/* ---------- Trakt ---------- */
let traktTimer = 0;
async function traktStatus() {
  try { traktShow(await api("/api/trakt")); } catch (e) { $("#traktState").textContent = e.message; }
}
function traktShow(d) {
  $("#traktConnect").hidden = d.connected;
  if (!d.connected) return $("#traktState").replaceChildren(d.error ? el("p", {className: "why", textContent: d.error}) : "");
  $("#traktState").replaceChildren(
    el("p", {textContent: `Connecté : ${pl(d.movies, "film")} et ${pl(d.shows, "série")} vus. Mis à jour le ${d.updated || "jamais"}.`}),
    d.error ? el("p", {className: "why", textContent: d.error}) : "",
    button("Synchroniser maintenant", "wide", guard(async () => traktShow(await api("/api/trakt/sync", {})))),
    button("Déconnecter", "wide", guard(async () => traktShow(await api("/api/trakt/disconnect", {})))));
}
$("#traktConnect").onclick = guard(async () => {
  clearTimeout(traktTimer);
  if (!await save()) return;
  const d = await api("/api/trakt/start", {});
  $("#traktState").replaceChildren(el("p", {textContent: "Ouvre la page Trakt et saisis ce code :"}),
    el("p", {className: "code", textContent: d.code}),
    el("a", {className: "open", textContent: "Ouvrir Trakt", href: /^https:\/\//.test(d.url) ? d.url : "https://trakt.tv/activate", target: "_blank", rel: "noopener noreferrer"}),
    el("p", {className: "mut", textContent: "En attente de ta validation…"}));
  const wait = async () => {
    try {
      const result = await api("/api/trakt/poll", {});
      if (!result.done) return void (traktTimer = setTimeout(wait, d.interval * 1000));
      traktShow(result); toast("Trakt connecté");
    } catch (e) { $("#traktState").replaceChildren(el("p", {className: "why", textContent: e.message})); }
  };
  traktTimer = setTimeout(wait, d.interval * 1000);
});

function addButton(r) {
  const b = button("Ajouter à Radarr", "wide pri", guard(async () => {
    if (!confirm(`Ajouter « ${r.title} » à Radarr et lancer sa recherche ?`)) return;
    b.disabled = true;
    try { await api("/api/radarr/add", {id: r.id}); b.textContent = "Ajouté à Radarr"; }
    catch (e) { b.disabled = false; throw e; }
  }));
  return b;
}
function tile(r) {
  const b = el("button", {type: "button", className: "tile" + (great(r) ? " great" : "")},
    el("div", {className: "cover"}, picture(r.poster, "", icon(r.type === "movie" ? "film" : "tv")), note(r),
      r.owned ? el("span", {className: "owned", title: "Sur ton serveur"}, icon("library")) : "",
      r.seen ? el("span", {className: "seen", textContent: "Vu"}) : r.bought ? el("span", {className: "seen", textContent: "Acheté"}) : ""),
    el("span", {className: "name", textContent: r.title}), r.sub ? el("span", {className: "sub", textContent: r.sub}) : "");
  b.onclick = () => r.id ? openWhere(r)          // sans identifiant TMDB, seulement ce que Plex sait
    : sheet(el("div", {className: "gap"}), el("h2", {textContent: r.title}), el("p", {textContent: r.summary || "Pas de fiche détaillée pour ce titre."}));
  return b;
}
const skeletons = n => Array.from({length: n}, () => el("div", {className: "tile"}, el("div", {className: "cover sk"})));

/* ---------- mes films ---------- */
let lib = null, libPreset = "all", libAsc = true, libShown = 60, libBusy = false;
const picked = new Set();
const score = m => m.imdb || m.tmdb || m.audience || null;
const plain = s => String(s).normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
const day = v => v ? new Date(typeof v === "number" ? v * 1000 : v + "T12:00:00").toLocaleDateString("fr-FR", {day: "numeric", month: "short", year: "numeric"}) : "";

function badges(m) {
  const out = [];
  if (m.imdb) out.push(imdbBadge(m.imdb));
  if (m.tmdb) out.push(el("span", {className: "score", textContent: "TMDB " + m.tmdb.toFixed(1)}));
  if (m.rt) out.push(el("span", {className: "score", textContent: "Rotten " + Math.round(m.rt) + " %"}));
  if (m.meta) out.push(metaBadge(m.meta));
  if (!m.imdb && !m.tmdb && m.audience) out.push(el("span", {className: "score", textContent: "Public " + m.audience.toFixed(1)}));
  if (m.mine) out.push(el("span", {className: "score mine", textContent: "Ma note " + m.mine}));
  return out.length ? out : [chip("Sans note")];
}

async function loadLibrary() {
  if (libBusy) return;
  libBusy = true;
  $("#libSummary").textContent = "Lecture de ta bibliothèque… (plus long la première fois)";
  $("#libList").replaceChildren(el("div", {className: "row sk tall"}), el("div", {className: "row sk tall"}), el("div", {className: "row sk tall"}));
  try {
    // d'abord la dernière liste connue, puis la lecture à jour
    lib = await api("/api/library?cached=1");
    if (!lib.fresh) { drawLibrary(); lib = await api("/api/library"); }
  } catch (e) {
    $("#libSummary").textContent = "";
    return $("#libList").replaceChildren(empty(e.message));
  } finally { libBusy = false; }
  // on conserve la sélection faite pendant le rafraîchissement, pour les films encore supprimables
  const possible = new Set(lib.movies.filter(m => !m.blocked).map(m => m.id));
  for (const id of picked) if (!possible.has(id)) picked.delete(id);
  const fill = (select, values, label = v => v) => {
    const first = select.options[0], old = select.value;
    select.replaceChildren(first, ...values.map(v => el("option", {value: v, textContent: label(v)})));
    select.value = old;
  };
  fill($("#libGenre"), [...new Set(lib.movies.flatMap(m => m.genres))].sort((a, b) => a.localeCompare(b, "fr")));
  fill($("#libDecade"), [...new Set(lib.movies.filter(m => m.year).map(m => Math.floor(m.year / 10) * 10))].sort((a, b) => b - a), v => `Années ${v}`);
  fill($("#libQuality"), [...new Set(lib.movies.map(m => m.quality).filter(Boolean))].sort(), v => /^\d+$/.test(v) ? v + "p" : v.toUpperCase());
  drawLibrary();
  loadDisks(); loadLanguages();
}
let langs = {};
async function loadLanguages() {
  try { langs = await api("/api/languages"); } catch (e) { return; }
  for (const [id, key] of [["#libAudio", "audio"], ["#libSubs", "subs"]]) {
    const select = $(id), first = select.options[0], old = select.value;
    select.replaceChildren(first, ...[...new Set(Object.values(langs).flatMap(v => v[key]))].sort((a, b) => a.localeCompare(b, "fr"))
      .map(v => el("option", {value: v, textContent: v})));
    select.value = old;
  }
}
async function loadDisks() {
  let disks;
  try { disks = await api("/api/disk"); } catch (e) { return; }
  $("#disks").replaceChildren(...disks.map(d => el("div", {className: "disk"},
    el("p", {className: "mut", textContent: `${d.path} : ${gb(d.free)} libres sur ${gb(d.total)}`}),
    d.days !== null && d.days < 180 ? el("p", {className: d.days < 30 ? "server no" : "mut", textContent: `Plein dans environ ${pl(d.days, "jour")} au rythme actuel.`}) : "",
    el("progress", {max: d.total, value: d.total - d.free, ariaLabel: "Occupation du disque"}))));
}

async function openDownloads() {
  const ticket = ++whereTicket;
  const head = () => [el("div", {className: "gap"}), el("h2", {textContent: "Téléchargements"})];
  sheet(...head(), el("p", {className: "mut", textContent: "Lecture des files d'attente…"}));
  let d;
  try { d = await api("/api/downloads"); }
  catch (e) { return sheet(...head(), el("p", {textContent: e.message})); }
  if (!$("#sheet").open || ticket !== whereTicket) return;
  sheet(...head(), ...d.errors.map(t => el("p", {className: "server no", textContent: t})),
    ...d.items.map(i => el("div", {className: "version"}, el("p", {textContent: i.title}),
      el("p", {className: "mut", textContent: `${i.from}, ${Math.round(i.progress * 100)} % de ${gb(i.size)}, ${i.note}`}),
      el("progress", {max: 1, value: i.progress, ariaLabel: "Avancement"}))),
    d.items.length ? "" : empty("Aucun téléchargement en cours."),
    button("Actualiser", "wide", openDownloads));
}
$("#dlStart").onclick = openDownloads;
$("#restoreFile").onchange = guard(async e => {
  const file = e.target.files[0];
  e.target.value = "";
  if (!file) return;
  let data;
  try { data = JSON.parse(await file.text()); } catch { throw new Error("Fichier illisible."); }
  if (!confirm("Remplacer les réglages et les listes actuels par ceux de la sauvegarde ?")) return;
  await api("/api/restore", data);
  await refresh(); await fillSettings();
  toast("Sauvegarde restaurée. La suppression réelle reste désactivée.");
});
function sonarrButton(r) {
  const box = el("div");
  const add = (label, mode) => button(label, "wide pri", guard(async () => {
    await api("/api/sonarr/add", {id: r.id, mode});
    box.replaceChildren(el("p", {className: "server yes", textContent: "Ajoutée à Sonarr."}));
  }));
  const open = button("Ajouter à Sonarr", "wide pri", () => box.replaceChildren(
    add("Toute la série, et chercher maintenant", "all"), add("Seulement les prochains épisodes", "future")));
  box.append(open);
  return box;
}

function libFiltered() {
  const words = plain($("#libQuery").value).split(/\s+/).filter(Boolean);
  const genre = $("#libGenre").value, decade = +$("#libDecade").value, quality = $("#libQuality").value;
  const audio = $("#libAudio").value, subtitle = $("#libSubs").value;
  const min = +$("#libMin").value, max = +$("#libMax").value, month = Date.now() / 1000 - 30 * 86400;
  const preset = {all: () => true, bad: m => score(m) !== null && score(m) < 6, never: m => !m.watched, seen: m => m.watched,
    big: m => m.size > 1e10, recent: m => m.added > month, dup: m => m.duplicate, abo: m => m.streaming.length, kept: m => m.blocked.startsWith("Gardé"), picked: m => picked.has(m.id)}[libPreset];
  const key = $("#libSort").value;
  const value = m => key === "note" ? score(m) : key === "title" ? m.title : m[key];
  return lib.movies.filter(m => {
    if (!preset(m) || genre && !m.genres.includes(genre) || quality && m.quality !== quality) return false;
    if (decade && !(m.year >= decade && m.year < decade + 10)) return false;
    if (audio && !langs[m.id]?.audio.includes(audio) || subtitle && !langs[m.id]?.subs.includes(subtitle)) return false;
    if (min && !(score(m) >= min) || max && !(score(m) !== null && score(m) < max)) return false;
    if (!words.length) return true;
    const text = plain([m.title, m.original, m.year, ...m.genres, ...m.directors, ...m.actors].join(" "));
    return words.every(w => text.includes(w));
  }).sort((a, b) => {
    const x = value(a), y = value(b);
    if (!x || !y) return (x ? -1 : 0) + (y ? 1 : 0);          // sans valeur : toujours à la fin
    const d = typeof x === "string" ? x.localeCompare(y, "fr") : x - y;
    return (libAsc ? d : -d) || a.title.localeCompare(b.title, "fr");
  });
}

function libRow(m) {
  const poster = el("div", {className: "thumb"}, picture(img(m.thumb, 200, 300), "", icon("film")));
  const facts = [m.year, gb(m.size), m.watched ? "vu" : "jamais vu"].filter(Boolean).join(", ");
  const extra = {released: m.released && "Sorti le " + day(m.released), added: m.added && "Ajouté le " + day(m.added),
    lastView: m.lastView && "Vu le " + day(m.lastView), minutes: m.minutes && m.minutes + " min"}[$("#libSort").value];
  const pick = el("button", {type: "button", className: "pick", ariaLabel: "Sélectionner " + m.title, ariaPressed: picked.has(m.id), disabled: !!m.blocked, title: m.blocked}, icon("check"));
  const row = el("article", {className: "row" + (picked.has(m.id) ? " sel" : ""), tabIndex: 0}, poster,
    el("div", {className: "info"}, el("h3", {textContent: m.title}), el("p", {className: "mut", textContent: facts}),
      extra ? el("p", {className: "mut", textContent: extra}) : "", el("div", {className: "tags"}, ...badges(m)),
      m.blocked ? el("p", {className: "why", textContent: m.blocked}) : ""), pick);
  pick.onclick = e => { e.stopPropagation(); togglePick(m); row.classList.toggle("sel", picked.has(m.id)); pick.ariaPressed = picked.has(m.id); };
  row.onclick = () => openMovie(m);
  row.onkeydown = e => { if (e.key === "Enter" && e.target === row) openMovie(m); };
  return row;
}

function drawBar() {
  const size = lib.movies.filter(m => picked.has(m.id)).reduce((a, m) => a + m.size, 0);
  $("#libActions").hidden = !picked.size;
  $("#libDelete").textContent = `${lib.live ? "Supprimer" : "Simuler"} ${picked.size} (${gb(size)})`;
}
function togglePick(m) { picked.has(m.id) ? picked.delete(m.id) : picked.add(m.id); drawBar(); }

async function allowUnmanaged() {
  if (!confirm("Autoriser la suppression des fichiers que Radarr et Sonarr ne suivent pas ?\n\nIls sont effacés par Plex, sans corbeille. Dans Plex, l'option « Autoriser la suppression de médias » doit être activée.")) return false;
  await api("/api/config", {delete_unmanaged: true});
  await refresh();
  if (libKind === "movies") { await loadLibrary(); ser = null; } else { lib = null; await loadSeries(); }
  toast("Autorisé. Tu peux maintenant les cocher.");
  return true;
}
function drawHelp() {
  const blocked = lib.movies.filter(m => m.blocked.startsWith("Hors Radarr")).length;
  const steps = [];
  if (blocked) steps.push(el("p", {textContent: blocked > 1 ? `${blocked} films ne sont pas suivis par Radarr : ils ne peuvent pas être cochés.` : "1 film n'est pas suivi par Radarr : il ne peut pas être coché."}),
    button("Autoriser la suppression", "wide pri", guard(allowUnmanaged)));
  if (!lib.live) steps.push(el("p", {textContent: "Mode simulation : le bouton « Simuler » n'efface rien. Pour supprimer vraiment, active « Suppression réelle »."}),
    button("Ouvrir les réglages", "wide", () => open_("settings")));
  $("#libHelp").replaceChildren(steps.length ? el("div", {className: "panel"}, ...steps) : "");
}
function drawLibrary() {
  if (!lib) return;
  drawHelp();
  const list = libFiltered(), total = lib.movies.reduce((a, m) => a + m.size, 0);
  $("#libSummary").textContent = `${pl(lib.movies.length, "film")}, ${gb(total)}` + (lib.live ? "" : ". Mode simulation : rien ne sera effacé.");
  const names = {title: ["A à Z", "Z à A"], released: ["Plus anciens", "Plus récents"], added: ["Plus anciens", "Plus récents"], lastView: ["Plus anciens", "Plus récents"], size: ["Plus petits", "Plus gros"], minutes: ["Plus courts", "Plus longs"]};
  $("#libDir").textContent = (names[$("#libSort").value] || ["Pires d'abord", "Meilleurs d'abord"])[libAsc ? 0 : 1];
  $("#libCount").textContent = `${pl(list.length, "résultat")}, ${gb(list.reduce((a, m) => a + m.size, 0))}`;
  $("#libList").replaceChildren(...(list.length ? list.slice(0, libShown).map(libRow) : [empty("Aucun film avec cette recherche. Efface un filtre.")]));
  $("#libNext").hidden = list.length <= libShown;
  drawBar();
}
const redraw = () => { libShown = 60; drawLibrary(); };

function versionBlock(m) {
  if (!m.versions.length) return [];
  return [el("h4", {textContent: "Versions sur le serveur"}), ...m.versions.map(v => {
    const label = [v.quality && (/^\d+$/.test(v.quality) ? v.quality + "p" : v.quality), gb(v.size), v.radarr && "suivie par Radarr"].filter(Boolean).join(", ");
    return el("div", {className: "version"}, el("p", {}, label, el("br"), el("span", {className: "mut", textContent: v.file})),
      button(lib.live ? "Supprimer cette version" : "Simuler", "wide", guard(async () => {
        if (!confirm(`${lib.live ? "Supprimer définitivement" : "Simuler la suppression de"} la version ${label} de ${m.title} ?`)) return;
        const r = await api("/api/version/delete", {id: m.id, media: v.id});
        toast(r.simulated ? "Simulation : rien n'a été effacé" : "Version supprimée");
        if (!r.simulated) { closeSheet(); await loadLibrary(); }
      })));
  })];
}

async function openMovie(m) {
  const line = (label, value) => value ? el("p", {}, el("span", {className: "mut", textContent: label + " : "}), value) : "";
  const reviews = el("div", {});
  const load = button("Lire les critiques", "wide", async () => {
    load.disabled = true; load.textContent = "Recherche des critiques…";
    try {
      const d = await api("/api/reviews?k=" + m.id);
      load.remove();
      reviews.replaceChildren(...(d.reviews.length ? d.reviews.map(r => el("article", {className: "review"},
          el("h4", {textContent: `${r.author} (${r.source}${r.rating ? ", " + r.rating + "/10" : ""})`}), el("p", {textContent: r.text})))
        : [el("p", {className: "mut", textContent: "Aucune critique écrite trouvée. Essaie les sites ci-dessous."})]),
        el("div", {className: "links"}, ...d.links.map(l => el("a", {href: l.url, target: "_blank", rel: "noopener noreferrer", textContent: "Voir sur " + l.name}))));
    } catch (e) { load.disabled = false; load.textContent = "Réessayer les critiques"; toast(e.message); }
  });
  const select = m.blocked.startsWith("Hors Radarr")
    ? button("Autoriser à le supprimer", "wide pri", guard(async () => {
        if (await allowUnmanaged()) openMovie(lib.movies.find(x => x.id === m.id) || m);
      }))
    : button(picked.has(m.id) ? "Retirer de la sélection" : "Sélectionner pour suppression", "wide pri", () => { togglePick(m); closeSheet(); drawLibrary(); });
  select.disabled = m.blocked && !m.blocked.startsWith("Hors Radarr");
  const keep = button(m.kept ? "Ne plus garder" : "Garder ce film", "wide", guard(async () => {
    await api("/api/protect", {key: "movie:" + m.id, title: m.title, on: !m.kept});
    closeSheet(); await refresh(); await loadLibrary();
  }));
  sheet(picture(img(m.art, 960, 540), "art", el("div", {className: "gap"})), el("h2", {textContent: m.title}),
    el("p", {className: "mut", textContent: [m.original !== m.title && m.original, m.released ? day(m.released) : m.year, m.minutes && m.minutes + " min", m.genres.join(", ")].filter(Boolean).join(", ")}),
    el("div", {className: "tags"}, ...badges(m)), el("p", {textContent: m.summary || "Pas de résumé."}),
    line("Réalisation", m.directors.join(", ")), line("Avec", m.actors.join(", ")),
    line("Fichier", [gb(m.size), m.quality && (/^\d+$/.test(m.quality) ? m.quality + "p" : m.quality), m.copies > 1 && m.copies + " versions"].filter(Boolean).join(", ")),
    line("Ajouté le", day(m.added)), line("Visionnage", m.watched ? "vu" + (m.lastView ? " le " + day(m.lastView) : "") : "jamais vu"),
    line("Audio", (langs[m.id]?.audio || []).join(", ")), line("Sous-titres", (langs[m.id]?.subs || []).join(", ")),
    m.kids ? el("p", {className: "why", textContent: "Film jeunesse"}) : "",
    line("Disponible sur", m.streaming.join(", ")), ...versionBlock(m), m.blocked ? el("p", {className: "why", textContent: m.blocked}) : "",
    select, keep, load, reviews);
  $("#sheet").scrollTop = 0;
}

$("#libQuery").oninput = redraw;
["#libGenre", "#libDecade", "#libQuality", "#libMin", "#libMax", "#libAudio", "#libSubs"].forEach(id => $(id).onchange = redraw);
$("#libSort").onchange = () => { libAsc = ["note", "imdb", "tmdb", "rt", "meta", "audience", "mine", "title"].includes($("#libSort").value); redraw(); };
$("#libDir").onclick = () => { libAsc = !libAsc; redraw(); };
document.querySelectorAll("#libPreset button").forEach(b => b.onclick = () => { libPreset = b.dataset.v; segment($("#libPreset"), libPreset); redraw(); });
$("#libReset").onclick = () => {
  for (const id of ["#libQuery", "#libGenre", "#libDecade", "#libQuality", "#libMin", "#libMax", "#libAudio", "#libSubs"]) $(id).value = "";
  libPreset = "all"; segment($("#libPreset"), libPreset); redraw();
};
$("#libNext").onclick = () => { libShown += 60; drawLibrary(); };
$("#libReload").onclick = () => libKind === "movies" ? loadLibrary() : loadSeries();
$("#libClear").onclick = () => { picked.clear(); drawLibrary(); };
$("#libDelete").onclick = guard(async () => {
  const chosen = lib.movies.filter(m => picked.has(m.id));
  const names = chosen.slice(0, 8).map(m => m.title).join("\n") + (chosen.length > 8 ? `\n… et ${pl(chosen.length - 8, "autre")}` : "");
  const limit = chosen.length > lib.max ? `Seuls ${lib.max} seront traités (plafond des réglages).\n` : "";
  if (!confirm(limit + (lib.live ? "Supprimer définitivement ces films ?" : "Simuler la suppression de ces films ?") + "\n\n" + names)) return;
  $("#libDelete").disabled = true;
  try {
    const r = await api("/api/library/delete", {ids: [...picked]});
    const gone = new Set(r.done);
    if (!r.simulated) lib.movies = lib.movies.filter(m => !gone.has(m.id));
    picked.clear(); drawLibrary(); last = ""; refresh();
    const summary = r.simulated ? `Simulation : ${pl(r.done.length, "film")} à supprimer` : pl(r.done.length, "film supprimé", "films supprimés");
    if (!r.refused.length) return toast(summary);
    sheet(el("div", {className: "gap"}), el("h2", {textContent: summary}), el("h3", {textContent: "Non supprimés"}),
      ...r.refused.map(x => el("p", {textContent: `${x.title} : ${x.why}`})));
  } finally { $("#libDelete").disabled = false; }
});

/* ---------- tri rapide : un film à la fois ---------- */
let queue = [], qi = 0, keeping = false;
function drawSwipe() {
  const m = queue[qi];
  $("#swipeCount").textContent = `${Math.min(qi + 1, queue.length)} sur ${queue.length}, ${picked.size} à supprimer`;
  for (const id of ["#swipeDel", "#swipeSkip", "#swipeKeep"]) $(id).disabled = !m;
  if (!m) return $("#swipeCard").replaceChildren(el("h2", {textContent: "Terminé"}),
    el("p", {textContent: picked.size ? "Touche « Terminer » pour vérifier la sélection avant de supprimer." : "Aucun film marqué à supprimer."}));
  const card = el("article", {className: "swipecard"},
    picture(img(m.thumb, 600, 900), "", el("div", {className: "gap"})),
    el("h2", {textContent: m.title}),
    el("p", {className: "mut", textContent: [m.year, gb(m.size), m.watched ? "vu" : "jamais vu"].filter(Boolean).join(", ")}),
    el("div", {className: "tags"}, ...badges(m)), el("p", {textContent: m.summary}));
  let x0 = null, dx = 0;
  card.onpointerdown = e => { x0 = e.clientX; dx = 0; try { card.setPointerCapture(e.pointerId); } catch (x) { /* pointeur déjà relâché */ } };
  card.onpointermove = e => {
    if (x0 === null) return;
    dx = e.clientX - x0;
    card.style.transform = `translateX(${dx}px) rotate(${dx / 30}deg)`;
    card.dataset.intent = dx < -60 ? "delete" : dx > 60 ? "keep" : "";
  };
  card.onpointerup = card.onpointercancel = e => {
    x0 = null;
    if (e.type === "pointerup" && Math.abs(dx) > 100) return dx < 0 ? swipeDelete() : swipeKeep();
    card.style.transform = ""; card.dataset.intent = "";
  };
  $("#swipeCard").replaceChildren(card);
}
function swipeNext() { qi++; drawSwipe(); }
function swipeDelete() { if (queue[qi]) { picked.add(queue[qi].id); swipeNext(); } }
const swipeKeep = guard(async () => {
  const m = queue[qi];
  if (!m || keeping) return;
  keeping = true;
  try {
    await api("/api/protect", {key: "movie:" + m.id, title: m.title, on: true});
    m.kept = true; m.blocked = "Gardé : protégé dans l'application"; picked.delete(m.id);
    swipeNext();
  } finally { keeping = false; }
});
$("#swipeStart").onclick = () => {
  if (!lib) return toast("La bibliothèque est encore en cours de lecture");
  queue = libFiltered().filter(m => !m.blocked && !picked.has(m.id)); qi = 0;
  if (!queue.length) return toast("Aucun film à trier avec ces filtres");
  drawSwipe(); $("#swipe").showModal();
};
$("#swipeDel").onclick = swipeDelete; $("#swipeSkip").onclick = swipeNext; $("#swipeKeep").onclick = swipeKeep;
$("#swipeClose").onclick = () => $("#swipe").close();
$("#swipe").onclose = () => { last = ""; drawLibrary(); refresh(); };

/* ---------- objectif d'espace ---------- */
$("#goalStart").onclick = () => {
  if (!lib) return toast("La bibliothèque est encore en cours de lecture");
  const input = el("input", {type: "number", inputMode: "numeric", min: 1, value: 100, ariaLabel: "Espace à libérer en Go"});
  sheet(el("div", {className: "gap"}), el("h2", {textContent: "Libérer de l'espace"}),
    el("p", {className: "mut", textContent: "Je coche les films les moins intéressants à garder : mal notés, déjà vus ou oubliés. Rien n'est supprimé sans ta confirmation."}),
    el("label", {className: "f", textContent: "Combien de Go ?"}), input,
    button("Proposer une sélection", "wide pri", () => {
      const goal = +input.value * 1e9, old = Date.now() / 1000 - 180 * 86400;
      // plus le score est haut, plus le film est un bon candidat ; les bien notés et les récents sont exclus
      const worth = m => 7 - (score(m) ?? 6) + (m.watched ? 1.5 : 0) + (!m.watched && m.added && m.added < old ? 1 : 0);
      const list = lib.movies.filter(m => !m.blocked && !m.kids && !(lib.keep && score(m) >= lib.keep)
        && !(m.added > Date.now() / 1000 - 30 * 86400)).sort((a, b) => worth(b) - worth(a) || b.size - a.size);
      picked.clear();
      let total = 0;
      for (const m of list) { if (total >= goal || picked.size >= lib.max) break; picked.add(m.id); total += m.size; }
      closeSheet();
      libPreset = "picked"; segment($("#libPreset"), libPreset); redraw();
      toast(total >= goal ? `${pl(picked.size, "film proposé", "films proposés")}, ${gb(total)}` : `Seulement ${gb(total)} trouvés (plafond ou films protégés)`);
    }));
};

/* ---------- sagas incomplètes ---------- */
$("#sagaStart").onclick = guard(async () => {
  const head = () => [el("div", {className: "gap"}), el("h2", {textContent: "Sagas incomplètes"})];
  sheet(...head(), el("p", {className: "mut", textContent: "Recherche des sagas (plus long la première fois)…"}));
  const list = await api("/api/sagas");
  if (!$("#sheet").open) return;
  sheet(...head(), ...(list.length ? list.map(s => el("div", {}, el("h3", {textContent: s.name}),
    el("p", {className: "mut", textContent: `Tu as ${pl(s.have, "film")} sur ${s.total}.`}),
    el("div", {className: "rail"}, ...s.missing.map(tile)))) : [empty("Aucune saga commencée ne manque de films.")]));
});

/* ---------- programme TV ---------- */
let tvTheme = "tonight", tvDay = 0, tvData = null, tvTicket = 0, tvTimer = 0, tvLimit = 60, tvRounds = 0;
const hour = t => new Date(t * 1000).toLocaleTimeString("fr-FR", {hour: "2-digit", minute: "2-digit"});
const weekday = t => new Date(t * 1000).toLocaleDateString("fr-FR", {weekday: "long", day: "numeric", month: "long"});
function tvDays() {
  $("#tvDays").replaceChildren(...[0, 1, 2, 3, 4].map(n => {
    const label = n === 0 ? "Aujourd'hui" : n === 1 ? "Demain" : new Date(Date.now() + n * 86400000).toLocaleDateString("fr-FR", {weekday: "short", day: "numeric"});
    const b = el("button", {type: "button", textContent: label, ariaPressed: n === tvDay});
    b.onclick = () => { tvDay = n; tvDays(); loadTv(); };
    return b;
  }));
}
/* les applications incluses : replay et à la demande */
const APPS = {
  canal: ["CANAL+", "https://www.canalplus.com/"], netflix: ["Netflix", "https://www.netflix.com/"],
  apple: ["Apple TV", "https://tv.apple.com/fr"], paramount: ["Paramount+", "https://www.paramountplus.com/"],
  max: ["HBO Max", "https://www.hbomax.com/"], tf1: ["TF1+", "https://www.tf1.fr/"],
  francetv: ["france.tv", "https://www.france.tv/"], m6: ["M6+", "https://www.m6.fr/"],
  arte: ["arte.tv", "https://www.arte.tv/fr/"], rmc: ["RMC+", "https://www.rmcplus.fr/"],
  bein: ["beIN SPORTS", "https://www.beinsports.com/fr-fr"], f1: ["F1 TV", "https://f1tv.formula1.com/"],
  equipe: ["L'Équipe", "https://www.lequipe.fr/"], tv5: ["TV5MONDE", "https://www.tv5monde.com/"],
  senat: ["Public Sénat", "https://www.publicsenat.fr/"], info: ["France 24", "https://www.france24.com/fr/"],
  dailymotion: ["Dailymotion", "https://www.dailymotion.com/fr"],
};
function appFor(channel) {
  const c = plain(channel);
  if (/^(tf1|tmc|tfx)/.test(c)) return "tf1";
  if (/^france ?[2345]$/.test(c)) return "francetv";
  if (/^(m6|w9|6ter|gulli)$/.test(c)) return "m6";
  if (/^arte/.test(c)) return "arte";
  if (/^rmc (story|life|decouverte)|^bfm ?tv/.test(c)) return "rmc";
  return "canal";
}
function appLink(key, className) {
  return el("a", {className, textContent: APPS[key][0], href: APPS[key][1], target: "_blank", rel: "noopener noreferrer"});
}
async function loadTv(again) {
  const ticket = ++tvTicket, query = $("#tvQuery").value.trim();
  const inReplay = tvTheme === "replay" && !query;
  if (again !== true) tvRounds = 0;
  clearTimeout(tvTimer);
  tvDays();
  $("#tvGuide").hidden = inReplay; $("#tvReplay").hidden = !inReplay;
  if (inReplay) return loadReplay();
  $("#tvDays").hidden = tvTheme === "live" || tvTheme === "fav" || !!query;
  if (!query) $("#tvDemand").replaceChildren();
  if (!tvData) $("#tvList").replaceChildren(el("div", {className: "row sk tall"}), el("div", {className: "row sk tall"}));
  let d;
  const params = {theme: tvTheme, day: tvDay, q: query, channel: $("#tvChannel").value, limit: tvLimit};
  try { d = await api("/api/tv?" + new URLSearchParams(params)); }
  catch (e) { return $("#tvList").replaceChildren(empty(e.message)); }
  if (ticket !== tvTicket) return;
  tvData = d;
  tvChannels(d.channels);
  if (query && again !== true) loadDemand(query, ticket);
  if (d.loading) {
    $("#tvInfo").textContent = "Téléchargement du programme, une à deux minutes la première fois…";
    tvTimer = setTimeout(() => { if (tab === "tv") loadTv(true); }, 5000);
    return;
  }
  $("#tvInfo").textContent = d.updated ? `${query ? "À la télé : " : ""}${pl(d.total, "programme")}. Mis à jour le ${d.updated}.` : "";
  let day = "";
  const nodes = [];
  for (const p of d.items) {
    const label = weekday(p.start);
    if (!p.live && tvTheme !== "tonight" && label !== day) { day = label; nodes.push(el("h4", {textContent: label})); }
    nodes.push(tvRow(p));
  }
  const none = tvTheme === "fav" && !d.words.length ? "Aucun favori pour le moment. Touche « Favoris » pour ajouter une équipe ou un sport."
    : d.error ? "Programme indisponible : " + d.error : "Rien à la télé avec ce choix.";
  $("#tvList").replaceChildren(...(nodes.length ? nodes : [empty(none)]));
  $("#tvMore").hidden = d.total <= d.items.length || tvLimit >= 600;
  // les affiches et les notes arrivent au fil de l'eau
  if (d.pending && tvRounds++ < 4) tvTimer = setTimeout(() => { if (tab === "tv") loadTv(true); }, 3500);
}
function tvChannels(list) {
  const select = $("#tvChannel"), shown = list.filter(c => !c.hidden);
  if (select.options.length === shown.length + 1) return;
  const chosen = select.value;
  select.replaceChildren(el("option", {value: "", textContent: "Toutes les chaînes"}),
    ...shown.slice().sort((a, b) => a.name.localeCompare(b.name, "fr", {numeric: true}))
      .map(c => el("option", {value: c.id, textContent: c.name})));
  select.value = chosen;
}
const duration = p => { const m = Math.round((p.stop - p.start) / 60); return m < 60 ? `${m} min` : `${Math.floor(m / 60)} h ${String(m % 60).padStart(2, "0")}`; };
const tvImage = p => p.img || p.meta?.backdrop || p.meta?.poster || "";
const tvNotes = p => [p.meta ? note(p.meta) : "", p.stars ? el("span", {className: "score", textContent: "Presse " + p.stars}) : "",
  p.meta?.owned ? chip("Sur ton serveur") : "", p.meta?.seen ? chip("Vu") : ""].filter(Boolean);
const channelLogo = p => p.logo ? picture(p.logo, "chan", "") : "";
function tvRow(p) {
  const bar = p.live ? el("progress", {max: p.stop - p.start, value: Date.now() / 1000 - p.start, ariaLabel: "Avancement"}) : "";
  const about = [p.ep || "", p.sub || ""].filter(Boolean).join(", ");
  const kind = [p.categories[0] || "", p.year || ""].filter(Boolean).join(", ");
  const row = el("button", {type: "button", className: "prog" + (p.favorite ? " fav" : "") + (great(p.meta) ? " great" : "")},
    el("span", {className: "shot"}, picture(tvImage(p), "", icon("tv")), el("span", {className: "at", textContent: hour(p.start)})),
    el("span", {className: "info"}, el("b", {textContent: p.title}), about ? el("span", {textContent: about}) : "",
      el("small", {}, channelLogo(p), `${p.channel}, ${p.live ? "en cours" : duration(p)}${p.replay ? ", rediffusion" : ""}`),
      kind ? el("small", {textContent: kind}) : "", el("span", {className: "tags"}, ...tvNotes(p)), bar));
  row.onclick = () => tvSheet(p);
  return row;
}
async function tvSheet(p) {
  const word = el("input", {value: p.title.split(":")[0].trim(), maxLength: 60, ariaLabel: "Mot à suivre"});
  const others = el("div"), app = appFor(p.channel);
  const line = (label, value) => value ? el("p", {className: "when"}, el("b", {textContent: label + " : "}), value) : "";
  const meta = p.meta;
  sheet(picture(tvImage(p), "art", el("div", {className: "gap"})), el("h2", {textContent: p.title}),
    p.ep || p.sub ? el("p", {textContent: [p.ep, p.sub].filter(Boolean).join(", ")}) : "",
    el("p", {className: "mut"}, channelLogo(p), `${p.channel}, ${weekday(p.start)} de ${hour(p.start)} à ${hour(p.stop)} (${duration(p)})`),
    el("div", {className: "tags"}, ...tvNotes(p), ...p.categories.map(chip), ...[p.year, p.country, p.age].filter(Boolean).map(chip)),
    el("p", {textContent: p.desc || meta?.summary || ""}),
    line("Réalisation", p.dir?.join(", ")), line("Avec", p.cast?.join(", ")),
    meta ? button("Voir la fiche complète", "wide pri play", () => openWhere(meta), "play") : "",
    Object.assign(appLink(app, "open"), {textContent: "Ouvrir " + APPS[app][0]}),
    others,
    button("Versions, replays et épisodes", "wide", () => openShow(p.title.split(":")[0].replace(/\s+(US|UK)$/i, "").trim())),
    button("Ajouter cette émission au calendrier", "wide", guard(async () => {
      await api("/api/follows", {word: p.title.split(":")[0].trim(), show: true});
      closeSheet(); toast("Ajoutée au calendrier"); loadFollows(); loadCalendar();
    })),
    el("label", {className: "f", textContent: "Suivre une équipe, un sport ou un mot"}), word,
    button("Ajouter aux favoris", "wide", guard(async () => {
      await saveFav({words: [...tvData.words, word.value]});
      closeSheet(); toast("Ajouté aux favoris"); loadTv();
    })));
  $("#sheet").scrollTop = 0;
  const ticket = ++whereTicket;
  let d;
  try { d = await api("/api/tv/airings?" + new URLSearchParams({title: p.title})); } catch { return; }
  const next = d.items.filter(x => x.start !== p.start || x.channel !== p.channel);
  if (ticket !== whereTicket || !next.length) return;
  others.replaceChildren(el("h4", {textContent: "Autres diffusions"}), ...next.map(x => el("p", {className: "when",
    textContent: `${weekday(x.start)} à ${hour(x.start)}, ${x.channel}${x.ep ? ", " + x.ep : ""}`})));
}
const offerLines = o => !o ? ["Offres impossibles à vérifier"] : [
  o.included.length ? "Inclus : " + o.included.join(", ") : "", o.free.length ? "Gratuit ou replay : " + o.free.join(", ") : "",
  o.other.length ? "Autres abonnements : " + o.other.join(", ") : ""].filter(Boolean);
async function loadDemand(query, ticket) {
  if (query.length < 2) return $("#tvDemand").replaceChildren();
  $("#tvDemand").replaceChildren(el("p", {className: "mut", textContent: "Recherche à la demande…"}));
  const names = el("div");
  loadPeople(query, names, () => names.isConnected);
  let d;
  try { d = await api("/api/find?q=" + encodeURIComponent(query)); }
  catch (e) { return $("#tvDemand").replaceChildren(empty(e.message)); }
  if (ticket !== tvTicket && $("#tvQuery").value.trim() !== query) return;
  $("#tvDemand").replaceChildren(names, el("h2", {textContent: "Où regarder à la demande"}), ...(d.items.length ? d.items.map(r => {
    const lines = offerLines(r.offers);
    const b = el("button", {type: "button", className: "soonRow" + (great(r) ? " great" : "")},
      el("span", {className: "mini"}, picture(r.poster, "", icon(r.type === "movie" ? "film" : "tv"))),
      el("span", {className: "info"}, el("b", {textContent: r.title}),
        el("span", {textContent: [r.type === "movie" ? "Film" : "Série", r.year].filter(Boolean).join(", ")}), note(r),
        r.owned ? el("span", {className: "tag", textContent: "Sur ton serveur"}) : "",
        ...(lines.length ? lines : ["Pas d'offre par abonnement ni gratuite"]).map(t => el("span", {textContent: t}))));
    b.onclick = () => openWhere(r);
    return b;
  }) : [empty("Aucun film ou série de ce nom.")]));
}
let rpList = null, rpId = 0, rpKind = "movie", rpPage = 1, rpTicket = 0;
async function loadReplay() {
  $("#rpApps").replaceChildren(...Object.keys(APPS).map(k => appLink(k, "app")));
  if (!rpList) {
    try { rpList = (await api("/api/replay/platforms")).platforms; }
    catch (e) { return $("#rpInfo").textContent = e.message; }
    rpId = rpList[0]?.id || 0;
    $("#rpPlatform").replaceChildren(...rpList.map(p => {
      const b = el("button", {type: "button", ariaPressed: p.id === rpId}, picture(p.logo, "", ""), p.name);
      b.dataset.v = p.id;
      b.onclick = () => { rpId = p.id; segment($("#rpPlatform"), String(p.id)); drawReplay(1); };
      return b;
    }));
  }
  drawReplay(1);
}
async function drawReplay(page) {
  const ticket = ++rpTicket;
  if (!rpId) return $("#rpInfo").textContent = "Aucune plateforme trouvée.";
  if (page === 1) $("#rpGrid").replaceChildren(...skeletons(6));
  $("#rpInfo").textContent = "";
  let d;
  try { d = await api(`/api/replay?platform=${rpId}&type=${rpKind}&page=${page}`); }
  catch (e) { return $("#rpInfo").textContent = e.message; }
  if (ticket !== rpTicket) return;
  rpPage = page;
  const tiles = d.items.map(tile);
  page === 1 ? $("#rpGrid").replaceChildren(...tiles) : $("#rpGrid").append(...tiles);
  $("#rpInfo").textContent = d.items.length || page > 1 ? "Les plus populaires d'abord. La liste des replays gratuits peut être incomplète." : "Rien de référencé sur cette application.";
  $("#rpMore").hidden = !d.more;
}
$("#rpMore").onclick = () => drawReplay(rpPage + 1);
document.querySelectorAll("#rpKind button").forEach(b => b.onclick = () => { rpKind = b.dataset.v; segment($("#rpKind"), rpKind); drawReplay(1); });
$("#tvMore").onclick = () => { tvLimit += 90; loadTv(); };
$("#tvChannel").onchange = () => {
  tvLimit = 60;
  if ($("#tvChannel").value && (tvTheme === "tonight" || tvTheme === "live")) {   // une chaîne choisie : toute sa journée
    tvTheme = "all"; segment($("#tvTheme"), tvTheme);
  }
  loadTv();
};
async function saveFav(change) {
  const d = await api("/api/tv/favorites", change);
  tvData.words = d.words;
}
function favSheet() {
  if (!tvData) return;
  const input = el("input", {placeholder: "Équipe, sport, émission", maxLength: 60, ariaLabel: "Nouveau favori"});
  const add = guard(async word => {
    if (!word.trim()) return;
    await saveFav({words: [...tvData.words, word]}); favSheet(); loadTv();
  });
  const ideas = ["Formule 1", "MotoGP", "Ligue des champions", "Top 14", "Premier League", "Équipe de France", "Roland-Garros", "NBA"]
    .filter(w => !tvData.words.some(x => plain(x) === plain(w)));
  const channels = tvData.channels.map(c => {
    const box = el("input", {type: "checkbox", checked: !c.hidden});
    box.onchange = guard(async () => {
      c.hidden = !box.checked;
      const current = tvData.channels.find(x => x.id === c.id);
      if (current) current.hidden = c.hidden;
      await saveFav({hidden: tvData.channels.filter(x => x.hidden).map(x => x.id)}); loadTv();
    });
    return el("label", {className: "sw"}, c.name, box);
  });
  sheet(el("div", {className: "gap"}), el("h2", {textContent: "Mes favoris"}),
    el("p", {className: "mut", textContent: "Tout programme dont le titre, le sous-titre ou la catégorie contient un de ces mots apparaît dans « Mes favoris », avec un rappel si les notifications sont réglées."}),
    el("div", {className: "tags"}, ...tvData.words.map(w => button(w, "", guard(async () => {
      await saveFav({words: tvData.words.filter(x => x !== w)}); favSheet(); loadTv();
    }), "close"))),
    input, button("Ajouter", "wide pri", () => add(input.value)),
    el("h4", {textContent: "Idées"}), el("div", {className: "tags"}, ...ideas.map(w => button(w, "", () => add(w)))),
    el("details", {}, el("summary", {textContent: `Choisir les chaînes (${tvData.channels.length})`}), ...channels));
}
$("#favManage").onclick = favSheet;
document.querySelectorAll("#tvTheme button").forEach(b => b.onclick = () => { tvTheme = b.dataset.v; segment($("#tvTheme"), tvTheme); loadTv(); });
let tvTyping = 0;
$("#tvQuery").oninput = () => { clearTimeout(tvTyping); tvTyping = setTimeout(loadTv, 300); };

/* ---------- séries, saison par saison ---------- */
let ser = null, libKind = "movies", serPreset = "all";
const pickedSeasons = new Set();
async function loadSeries() {
  $("#serList").replaceChildren(el("div", {className: "row sk tall"}), el("div", {className: "row sk tall"}));
  try { ser = await api("/api/series"); }
  catch (e) { return $("#serList").replaceChildren(empty(e.message)); }
  pickedSeasons.clear(); drawSeries(); loadDisks();
}
function seasonRow(c) {
  const pick = el("button", {type: "button", className: "pick", ariaLabel: `Sélectionner ${c.title} saison ${c.season}`, ariaPressed: pickedSeasons.has(c.id), disabled: !!c.blocked}, icon("check"));
  const row = el("article", {className: "row" + (pickedSeasons.has(c.id) ? " sel" : ""), tabIndex: 0},
    el("div", {className: "thumb"}, picture(img(c.thumb, 200, 300), "", icon("tv"))),
    el("div", {className: "info"}, el("h3", {textContent: c.title}),
      el("p", {className: "mut", textContent: `${c.season ? "Saison " + c.season : "Spéciaux"}, ${c.watched} vus sur ${c.episodes}, ${gb(c.size)}`}),
      el("div", {className: "tags"}, chip(c.state), c.rating ? chip("Public " + c.rating.toFixed(1)) : "", c.kids ? chip("jeunesse") : ""),
      c.blocked ? el("p", {className: "why", textContent: c.blocked}) : ""), pick);
  pick.onclick = e => { e.stopPropagation(); pickedSeasons.has(c.id) ? pickedSeasons.delete(c.id) : pickedSeasons.add(c.id); drawSeries(); };
  row.onclick = () => sheet(el("div", {className: "gap"}), el("h2", {textContent: c.title}),
    el("p", {textContent: `${c.season ? "Saison " + c.season : "Spéciaux"} : ${c.watched} épisodes vus sur ${c.episodes}, ${gb(c.size)}.`}),
    el("p", {className: "mut", textContent: c.lastView ? "Dernier visionnage le " + day(c.lastView) : "Jamais regardée"}),
    button(c.kept ? "Ne plus garder la série" : "Garder toute la série", "wide", guard(async () => {
      await api("/api/protect", {key: "show:" + c.show, title: c.title, on: !c.kept});
      closeSheet(); await refresh(); await loadSeries();
    })));
  return row;
}
function drawSeries() {
  if (!ser) return;
  const q = plain($("#serQuery").value), key = $("#serSort").value;
  const list = ser.seasons.filter(c => (serPreset === "all" || c.state === serPreset) && plain(c.title).includes(q))
    .sort((a, b) => key === "size" ? b.size - a.size : key === "old" ? (a.lastView || 9e12) - (b.lastView || 9e12)
      : key === "rating" ? (a.rating || 99) - (b.rating || 99) : a.title.localeCompare(b.title, "fr") || a.season - b.season);
  const unmanaged = ser.seasons.filter(c => c.blocked.startsWith("Hors Sonarr")).length;
  $("#serHelp").replaceChildren(unmanaged ? el("div", {className: "panel"},
    el("p", {textContent: unmanaged > 1 ? `${unmanaged} saisons ne sont pas suivies par Sonarr : elles ne peuvent pas être cochées.` : "1 saison n'est pas suivie par Sonarr : elle ne peut pas être cochée."}),
    button("Autoriser la suppression", "wide pri", guard(allowUnmanaged))) : "");
  $("#serCount").textContent = `${pl(list.length, "saison")}, ${gb(list.reduce((a, c) => a + c.size, 0))}` + (ser.live ? "" : ". Mode simulation.");
  $("#serList").replaceChildren(...(list.length ? list.map(seasonRow) : [empty("Aucune saison avec ces filtres.")]));
  const size = ser.seasons.filter(c => pickedSeasons.has(c.id)).reduce((a, c) => a + c.size, 0);
  $("#serActions").hidden = !pickedSeasons.size;
  $("#serDelete").textContent = `${ser.live ? "Supprimer" : "Simuler"} ${pickedSeasons.size} (${gb(size)})`;
}
$("#serQuery").oninput = drawSeries; $("#serSort").onchange = drawSeries;
document.querySelectorAll("#serPreset button").forEach(b => b.onclick = () => { serPreset = b.dataset.v; segment($("#serPreset"), serPreset); drawSeries(); });
$("#serClear").onclick = () => { pickedSeasons.clear(); drawSeries(); };
$("#serDelete").onclick = guard(async () => {
  const names = ser.seasons.filter(c => pickedSeasons.has(c.id)).slice(0, 8).map(c => `${c.title} saison ${c.season}`).join("\n");
  if (!confirm((ser.live ? "Supprimer définitivement ces saisons ?" : "Simuler la suppression de ces saisons ?") + "\n\n" + names)) return;
  $("#serDelete").disabled = true;
  try {
    const r = await api("/api/series/delete", {ids: [...pickedSeasons]});
    const summary = r.simulated ? `Simulation : ${pl(r.done.length, "saison")} à supprimer` : pl(r.done.length, "saison supprimée", "saisons supprimées");
    pickedSeasons.clear(); last = "";
    if (!r.simulated) await loadSeries(); else drawSeries();
    refresh();
    if (!r.refused.length) return toast(summary);
    sheet(el("div", {className: "gap"}), el("h2", {textContent: summary}), el("h3", {textContent: "Non supprimés"}),
      ...r.refused.map(x => el("p", {textContent: `${x.title} : ${x.why}`})));
  } finally { $("#serDelete").disabled = false; }
});
document.querySelectorAll("#libKind button").forEach(b => b.onclick = () => {
  libKind = b.dataset.v; segment($("#libKind"), libKind);
  $("#libMovies").hidden = libKind !== "movies"; $("#libSeries").hidden = libKind !== "series";
  $("#libSummary").hidden = libKind !== "movies";
  libKind === "movies" ? lib || loadLibrary() : ser || loadSeries();
});

/* ---------- profils enfants ---------- */
let kidData = null, kidShown = 30;
const ASK_STATE = {wait: "En attente", yes: "Acceptée", no: "Pas cette fois"};
function kidTile(t, extra) {
  const poster = t.thumb ? img(t.thumb, 200, 300) : t.poster || "";
  const cover = el("button", {type: "button", className: "tile"},
    el("div", {className: "cover"}, picture(poster, "", icon("film"))), el("span", {className: "name", textContent: t.title}));
  cover.onclick = () => {
    sheet(el("div", {className: "gap"}), el("h2", {textContent: t.title}), el("p", {textContent: t.summary || "Pas de résumé."}));
    $("#sheet").scrollTop = 0;
  };
  return extra ? el("div", {className: "tile"}, cover, extra) : cover;
}
function drawKid() {
  const d = kidData;
  $("#kidHello").textContent = "Bonjour " + d.name;
  $("#kidInfo").textContent = d.errors.length ? "Certaines listes sont indisponibles pour le moment." : "";
  $("#kidFilms").replaceChildren(...(d.films.length ? d.films.slice(0, kidShown).map(t => kidTile(t)) : [empty("Pas encore de film.")]));
  $("#kidMore").hidden = d.films.length <= kidShown;
  $("#kidShows").replaceChildren(...(d.shows.length ? d.shows.map(t => kidTile(t)) : [empty("Pas encore de série.")]));
  const asked = new Set(d.asks.map(a => a.type + a.tmdb));
  $("#kidIdeas").replaceChildren(...(d.ideas.length ? d.ideas.map(t => {
    const b = button(asked.has(t.type + t.id) ? "Demandé" : "Demander", "pri", guard(async () => {
      await api("/api/kid/ask", {type: t.type, id: t.id}); toast("Demande envoyée"); await enterKid();
    }));
    b.disabled = asked.has(t.type + t.id);
    return kidTile(t, b);
  }) : [empty("Rien à proposer pour le moment.")]));
  $("#kidAsks").replaceChildren(...(d.asks.length ? [el("h2", {textContent: "Tes demandes"}),
    ...d.asks.slice(0, 5).map(a => el("p", {textContent: `${a.title} : ${ASK_STATE[a.state]}`}))] : []));
}
async function enterKid() {
  $("#login").hidden = true; $("#kid").hidden = false;
  if (!kidData) $("#kidFilms").replaceChildren(...skeletons(6));
  kidData = await api("/api/kid");
  drawKid();
}
$("#kidMore").onclick = () => { kidShown += 30; drawKid(); };
$("#kidOut").onclick = guard(async () => { await api("/api/logout", {}); location.reload(); });

function drawKids(d) {                 // côté parents : demandes à l'accueil, profils dans les réglages
  const waiting = d.asks.filter(a => a.state === "wait");
  $("#asksBlock").hidden = !waiting.length;
  $("#asksRows").replaceChildren(...waiting.map(a => {
    const reply = yes => guard(async () => {
      drawKids(await api("/api/kids/answer", {id: a.id, yes}));
      toast(yes ? "Ajouté, la recherche est lancée" : "Demande refusée");
    });
    return el("div", {className: "ask"}, el("span", {className: "mini"}, picture(a.poster, "", icon("film"))),
      el("div", {className: "info"}, el("b", {textContent: a.title}), el("p", {className: "mut", textContent: "Demandé par " + a.name}),
        el("div", {className: "duo"}, button("Accepter", "pri", reply(true)), button("Refuser", "", reply(false)))));
  }));
  $("#kidList").replaceChildren(...d.profiles.map(p => el("div", {className: "version"},
    el("p", {textContent: `${p.name}, ${p.age} ans`}),
    button("Supprimer le profil", "wide", guard(async () => {
      if (confirm(`Supprimer le profil de ${p.name} ?`)) drawKids(await api("/api/kids", {remove: p.id}));
    })))));
}
async function loadKids() {
  try { drawKids(await api("/api/kids")); } catch { $("#asksBlock").hidden = true; }
}
$("#kidAdd").onclick = guard(async () => {
  drawKids(await api("/api/kids", {name: $("#kidName").value, age: $("#kidAge").value, code: $("#kidCode").value}));
  $("#kidName").value = $("#kidAge").value = $("#kidCode").value = "";
  toast("Profil créé");
});

/* ---------- accès famille ---------- */
let famData = [], famShown = 60;
function drawFamily() {
  const q = plain($("#famQuery").value);
  const list = famData.filter(m => plain(m.title).includes(q)).sort((a, b) => b.soon - a.soon || a.title.localeCompare(b.title, "fr"));
  $("#famList").replaceChildren(...(list.length ? list.slice(0, famShown).map(m => {
    const keep = button(m.kept ? "Gardé" : "Garder", m.kept ? "" : "pri", guard(async () => {
      const name = $("#famName").value.trim();
      if (!name) { $("#famName").focus(); return toast("Écris d'abord ton prénom"); }
      try { localStorage.setItem("pn_name", name); } catch (e) { /* facultatif */ }
      await api("/api/family/keep", {id: m.id, name});
      m.kept = true; drawFamily(); toast("Gardé : " + m.title);
    }));
    keep.disabled = m.kept;
    return el("div", {className: "tile"}, el("div", {className: "cover"}, picture(img(m.thumb, 200, 300), "", icon("film"))),
      el("span", {className: "name", textContent: m.title}), m.soon && !m.kept ? el("span", {className: "why", textContent: "Bientôt supprimé"}) : "", keep);
  }) : [empty("Aucun film.")]));
  $("#famNext").hidden = list.length <= famShown;
}
$("#famQuery").oninput = () => { famShown = 60; drawFamily(); };
$("#famNext").onclick = () => { famShown += 60; drawFamily(); };
$("#famOut").onclick = guard(async () => { await api("/api/logout", {}); location.reload(); });

/* ---------- accueil : sorties du jour et de la semaine ---------- */
let period = "week", source = "tendances", hTicket = 0;
let homeTime = 0;
const releaseCache = new Map();
let recent = null, recentKind = "movies";
function drawRecent() {
  $("#recentBlock").hidden = !recent || !(recent.movies.length || recent.shows.length);
  if (!recent) return;
  const list = recent[recentKind].map(r => serverTile({...r, sub: r.sub || addedText(r.added)}));
  $("#recentRail").replaceChildren(...(list.length ? list.map(tile) : [empty("Aucun ajout récent.")]));
}
const addedText = t => {
  if (!t) return "";
  const n = Math.round((new Date().setHours(12, 0, 0, 0) - new Date(t * 1000).setHours(12, 0, 0, 0)) / 86400000);
  return n <= 0 ? "Aujourd'hui" : n === 1 ? "Hier" : n < 30 ? `Il y a ${n} jours` : new Date(t * 1000).toLocaleDateString("fr-FR", {day: "numeric", month: "short", year: "numeric"});
};
async function loadRecent() {
  try { recent = await api("/api/recent"); } catch { recent = null; }
  drawRecent();
}
document.querySelectorAll("#recentKind button").forEach(b => b.onclick = () => {
  recentKind = b.dataset.v; segment($("#recentKind"), recentKind); drawRecent();
});
async function loadHomeSoon() {
  let d;                       // en arrière-plan : l'accueil n'attend pas le calendrier
  try { d = soonData = await api("/api/upcoming"); } catch { return $("#homeSoon").replaceChildren(); }
  const next = d.soon.filter(i => inDays(i.when) <= 30).slice(0, 3);
  const list = next.length ? next : d.new.slice(0, 3);
  $("#homeSoon").replaceChildren(...(list.length ? [el("h2", {textContent: next.length ? "Bientôt pour toi" : "La suite t'attend"}),
    ...list.map(soonRow), button("Voir tout le calendrier", "wide", () => {
      open_("where"); document.querySelector("#whereKind [data-v=soon]").click();
    })] : []));
}
async function loadHome() {
  const ticket = ++hTicket;
  homeTime = Date.now();
  loadRecent();
  loadHomeSoon();
  loadGems();
  loadGreat();
  loadKids();
  loadDeck();
  loadWish();
  loadCats();
  loadFollows();
  loadTrailers();
  loadNews();
  const key = period + source, known = releaseCache.get(key);
  if (known) drawHome(known);
  else {
    $("#homeMovies").replaceChildren(...skeletons(4));
    $("#homeSeries").replaceChildren(...skeletons(4));
    $("#hero").replaceChildren(el("div", {className: "hero sk"}));
  }
  let d;
  try { d = await api(`/api/releases?period=${period}&source=${source}`); }
  catch (e) {
    if (ticket !== hTicket || known) return;
    $("#hero").replaceChildren(); $("#homeSeries").replaceChildren();
    return $("#homeMovies").replaceChildren(empty(e.message));
  }
  if (ticket !== hTicket) return;
  releaseCache.set(key, d);
  if (!known || JSON.stringify(known) !== JSON.stringify(d)) drawHome(d);
}
function drawHero(list) {
  const slides = list.map(r => {
    const name = el("div", {className: "heroName"}, el("h2", {textContent: r.title}));
    const where = el("div", {className: "heroWhere"}, note(r));
    const h = el("button", {type: "button", className: "hero"}, picture(r.backdrop, ""), el("div", {className: "over"}, name, where));
    h.onclick = () => openWhere(r);
    h.dress = async () => {           // logo du titre et plateformes, demandés quand l'affiche devient visible
      h.dress = null;
      try {
        const f = await api(`/api/title?type=${r.type}&id=${r.id}`);
        if (f.logo) {
          const logo = el("img", {className: "titlelogo", alt: r.title, src: f.logo});
          logo.onerror = () => logo.replaceWith(el("h2", {textContent: r.title}));
          name.replaceChildren(logo);
        }
        const on = [...f.platforms.included, ...f.platforms.free].filter(x => x.logo).slice(0, 4);
        where.append(...on.map(x => el("img", {className: "mini-brand", alt: x.name, title: x.name, src: x.logo})));
      } catch { /* l'affiche se suffit à elle-même */ }
    };
    return h;
  });
  if (!slides.length) return $("#hero").replaceChildren();
  const rail = el("div", {className: "heroes"}, ...slides);
  const dots = el("div", {className: "dots"}, ...(slides.length > 1 ? slides.map(() => el("span")) : []));
  const current = () => {
    const n = Math.max(0, Math.min(slides.length - 1, Math.round(rail.scrollLeft / (slides[0]?.offsetWidth + 12 || 1))));
    [...dots.children].forEach((x, i) => x.classList.toggle("on", i === n));
    slides[n]?.dress?.(); slides[n + 1]?.dress?.();
  };
  rail.onscroll = current;
  $("#hero").replaceChildren(rail, dots);
  current();
}
function drawHome(d) {
  const when = period === "day" ? "aujourd'hui" : "ces 7 derniers jours";
  const titles = {tendances: ["Films qui montent", "Séries qui montent"], cinema: ["Films au cinéma", "Nouvelles séries"],
    vod: ["Films en VOD", "Nouveaux épisodes en VOD"], plateformes: ["Films sur les plateformes", "Épisodes sur les plateformes"],
    abos: ["Films dans mes abonnements", "Épisodes dans mes abonnements"]}[source];
  $("#moviesTitle").textContent = titles[0]; $("#seriesTitle").textContent = titles[1];
  const mix = d.movies.flatMap((m, n) => [m, d.series[n]]).concat(d.series.slice(d.movies.length));
  drawHero(mix.filter(r => r?.backdrop).slice(0, 6));
  $("#homeMovies").replaceChildren(...(d.movies.length ? d.movies.map(tile) : [empty("Aucun film " + when + ".")]));
  $("#homeSeries").replaceChildren(...(d.series.length ? d.series.map(tile) : [empty("Aucune série " + when + ".")]));
}
function segment(box, value) {
  box.querySelectorAll("button").forEach(b => b.setAttribute("aria-pressed", b.dataset.v === value));
}
document.querySelectorAll("#period button").forEach(b => b.onclick = () => { period = b.dataset.v; segment($("#period"), period); loadHome(); });
document.querySelectorAll("#source button").forEach(b => b.onclick = () => { source = b.dataset.v; segment($("#source"), source); loadHome(); });
document.querySelectorAll("#cleanSeg button").forEach(b => b.onclick = () => {
  segment($("#cleanSeg"), b.dataset.v);
  for (const id of ["candidates", "kept", "journal"]) $("#" + id).hidden = id !== b.dataset.v;
  $("#actions").classList.toggle("off", b.dataset.v !== "candidates");
});

let dPage = 1, dRequest = 0, dReady = false;
async function loadDiscover(more) {
  const ticket = ++dRequest;           // seule la dernière demande s'affiche
  dPage = more ? dPage + 1 : 1;
  if (!more) $("#results").replaceChildren(...skeletons(9));
  $("#more").hidden = true; $("#dInfo").textContent = "";
  const query = new URLSearchParams({type: $("#dType").value, sort: $("#dSort").value, providers: $("#dPlatform").value,
    genre: $("#dGenre").value, min: $("#dMin").value, year: $("#dYear").value, hide: $("#dHide").checked ? "1" : "0",
    unseen: $("#dUnseen").checked ? "1" : "0", page: dPage});
  let d;
  try { d = await api("/api/discover?" + query); }
  catch (e) { if (ticket === dRequest) $("#results").replaceChildren(empty(e.message)); return; }
  if (ticket !== dRequest) return;
  const rows = d.items.map(tile);
  if (more) $("#results").append(...rows);
  else $("#results").replaceChildren(...(rows.length ? rows : [empty("Aucun titre avec ces filtres. Élargis la note, l'année ou la plateforme.")]));
  $("#more").hidden = !d.more;
  $("#dInfo").textContent = !d.rated ? "Notes IMDb indisponibles pour le moment."
    : $("#dSort").value === "imdb" ? "Classement IMDb établi parmi les 100 titres les mieux notés sur TMDB." : "";
}
async function loadGenres() {
  try {
    const list = await api("/api/genres?type=" + $("#dType").value);
    $("#dGenre").replaceChildren(el("option", {value: "", textContent: "Tout genre"}),
      ...list.map(g => el("option", {value: g.id, textContent: g.name})));
  } catch (e) { /* le filtre reste sur « tous » */ }
}
async function initDiscover() {
  if (!dReady) {
    dReady = true;
    for (let y = new Date().getFullYear(); y >= 1980; y -= y > 2020 ? 1 : 10)
      $("#dYear").append(el("option", {value: y, textContent: "Depuis " + y}));
    loadGenres();
    try {
      const list = await api("/api/providers");
      const brands = [...new Set(list.map(p => p.brand).filter(Boolean))];
      $("#dPlatform").append(...brands.map(b => el("option", {textContent: b,
        value: list.filter(p => p.brand === b).map(p => p.id).join(",")})));
    } catch (e) { dReady = false; }
  }
  loadDiscover();
}
document.querySelectorAll("#filters select, #dHide, #dUnseen").forEach(f => f.onchange = () => {
  if (f.id === "dType") { $("#dGenre").value = ""; loadGenres(); }
  loadDiscover();
});
$("#more").onclick = guard(() => loadDiscover(true));
$("#searchForm").onsubmit = guard(async () => {
  $("#query").blur();
  if (!$("#query").value.trim()) { $("#people").replaceChildren(); return loadDiscover(); }
  const ticket = ++dRequest;
  $("#more").hidden = true; $("#dInfo").textContent = "Résultats de la recherche (vide le champ puis OK pour revenir).";
  $("#people").replaceChildren();
  loadPeople($("#query").value.trim(), $("#people"), () => ticket === dRequest);
  const list = await api("/api/search?q=" + encodeURIComponent($("#query").value));
  if (ticket !== dRequest) return;
  $("#results").replaceChildren(...(list.length ? list.map(tile) : [empty("Aucun résultat. Vérifie l'orthographe du titre.")]));
});
async function browse(app, path) {
  const d = await api(`/api/folders?app=${app}&path=` + encodeURIComponent(path));
  const go = (label, target) => { const b = el("button", {type: "button", className: "wide", textContent: label}); b.onclick = guard(() => browse(app, target)); return b; };
  const use = el("button", {className: "wide pri", textContent: "Choisir " + (path || "/")});
  use.onclick = () => { $("#bin-" + app).value = path; closeSheet(); toast("Pense à enregistrer"); };
  sheet(el("div", {className: "gap"}), el("h3", {textContent: "Dossiers vus par " + app}), path ? use : "",
    d.parent !== undefined && d.parent !== null && path ? go("Remonter", d.parent) : "",
    ...d.folders.map(f => go(f.name, f.path)));
}

function render() {
  const c = S.config, items = S.scan.items, visible = items.filter(matches);
  const found = [...new Set(items.flatMap(platforms))].sort();
  if (filter.startsWith("p:") && !found.includes(filter.slice(2))) setFilter("all");
  $("#platformChips").replaceChildren(...found.map(name => {
    const b = el("button", {textContent: name, ariaPressed: filter === "p:" + name});
    b.onclick = () => { setFilter("p:" + name); render(); };
    return b;
  }));
  $("#mode").textContent = c.live ? "Suppression active" : "Simulation";
  $("#mode").className = "pill" + (c.live ? " live" : "");
  selected = new Set([...selected].filter(k => items.some(i => i.key === k)));
  $("#total").textContent = gb(items.reduce((a, i) => a + i.size, 0));
  $("#summary").textContent = S.busy ? "Analyse en cours…" : `récupérables sur ${pl(items.length, "titre")}`;
  $("#freeUp").hidden = !items.length;
  $("#freeSize").textContent = `${gb(items.reduce((a, i) => a + i.size, 0))} à libérer`;
  $("#next").textContent = (S.scan.time ? "Dernière analyse : " + S.scan.time : "Aucune analyse pour l'instant")
    + (c.auto ? `, puis toutes les ${c.auto_hours} h` : "");
  $("#scan").disabled = S.busy;
  $("#setup").hidden = !!c.plex_token;
  $("#items").replaceChildren(...(visible.length ? visible.map(card) : [empty("Rien à supprimer pour le moment.")]));
  $("#notesBox").hidden = !S.scan.notes.length;
  $("#notesTitle").textContent = pl(S.scan.notes.length, "remarque");
  $("#notes").replaceChildren(...S.scan.notes.map(n => el("div", {textContent: n})));
  $("#actions").hidden = !items.length;
  const size = items.filter(i => selected.has(i.key)).reduce((a, i) => a + i.size, 0);
  $("#del").disabled = S.busy || !selected.size;
  const verb = c.live ? "Supprimer" : "Simuler";
  const shown = S.scan.items.filter(matches);
  $("#all").textContent = shown.length && shown.every(i => selected.has(i.key)) ? "Tout décocher" : "Tout cocher";
  $("#del").textContent = selected.size ? `${verb} ${selected.size} (${gb(size)})` : verb;
  const kept = Object.entries(S.protected);
  $("#keptList").replaceChildren(...(kept.length ? kept.map(([k, t]) => {
    const b = el("button", {textContent: "Retirer la protection", className: "wide"});
    b.onclick = guard(() => protect(k, t, false));
    return el("div", {className: "panel"}, el("b", {textContent: t || k}), b);
  }) : [empty("Aucun titre protégé. Ouvre une fiche et touche « Garder ».")]));
  $("#log").textContent = S.log.slice().reverse().join("\n") || "Le journal est vide.";
}

async function refresh() {
  S = await api("/api/state");
  show(true);
  const now = JSON.stringify(S);
  if (now !== last) { last = now; render(); }
  $("#setupHint").hidden = true;
  const ready = S.config.tmdb_key + "|" + S.config.providers;
  if (ready !== homeLoaded) { homeLoaded = ready; $("#setupHome").hidden = !!S.config.tmdb_key; loadHome(); }
  if (!S.config.plex_token && !detected) { detected = true; detect(false); }
}
async function detect(loud) {
  const d = await api("/api/detect", {});
  if (d.found.length) { toast("Relié : " + d.found.join(", ")); await refresh(); await fillSettings(); }
  else if (loud) toast("Rien de nouveau détecté, saisis les champs à la main.");
}
async function protect(key, title, on) {
  await api("/api/protect", {key, title, on});
  if (on) { S.scan.items = S.scan.items.filter(i => i.key !== key && "show:" + i.show_rk !== key); toast("Protégé : " + title); }
  else await api("/api/scan", {});
  last = "";
  await refresh();
}

function checklist(box, list, field) {
  const chosen = new Set(S.config[field]);
  box.replaceChildren(...list.slice().sort((a, b) => chosen.has(b.id) - chosen.has(a.id)).map(p =>
    el("label", {className: "sw"}, p.name, el("input", {type: "checkbox", checked: chosen.has(p.id), value: p.id}))));
}
async function loadRadarrOptions() {
  if (!S.config.radarr_url) return;
  let o;
  try { o = await api("/api/radarr-options"); } catch (e) { return; }
  const fill = (name, list) => {
    const select = $(`[name=${name}]`);
    select.replaceChildren(select.options[0], ...list.map(([value, label]) => el("option", {value, textContent: label})));
    select.value = S.config[name];
  };
  fill("radarr_profile", o.profiles.map(p => [p.id, p.name]));
  fill("radarr_root", o.roots.map(r => [r, r]));
}
async function fillSettings() {
  // valeur enregistrée conservée même si Radarr ne répond pas
  for (const name of ["radarr_profile", "radarr_root"]) {
    const select = $(`[name=${name}]`), value = String(S.config[name]);
    if (![...select.options].some(o => o.value === value)) select.append(el("option", {value, textContent: value}));
  }
  loadRadarrOptions();
  for (const input of $("#form").elements) {
    if (!input.name) continue;
    if (input.type === "checkbox") input.checked = S.config[input.name];
    else input.value = S.config[input.name];
  }
  if (!S.config.plex_token || !S.config.tmdb_key) $("#conn").open = true;     // sans refermer les résultats du test
  loadLibraries(); loadBins(); loadPlatforms();
  const box = $("#accounts");
  box.replaceChildren(el("div", {className: "mut", textContent: "Chargement…"}));
  try { checklist(box, await api("/api/accounts"), "accounts"); }
  catch (e) { box.replaceChildren(el("div", {className: "mut", textContent: "Disponible après la connexion."})); }
}
let subs = null;           // identifiants cochés ; null tant que la liste n'est pas chargée
async function loadPlatforms() {
  subs = null;
  $("#providers").replaceChildren();
  $("#brands").replaceChildren(el("p", {className: "mut", textContent: "Chargement…"}));
  let list;
  try { list = await api("/api/providers"); }
  catch (e) { return $("#brands").replaceChildren(el("p", {className: "mut", textContent: "Saisis la clé TMDB dans Connexions, puis enregistre."})); }
  subs = new Set(S.config.providers);
  drawPlatforms(list);
}
function drawPlatforms(list) {
  const toggle = (label, ids) => {
    const input = el("input", {type: "checkbox", checked: ids.some(id => subs.has(id))});
    input.onchange = () => { ids.forEach(id => input.checked ? subs.add(id) : subs.delete(id)); drawPlatforms(list); };
    return el("label", {className: "sw"}, label, input);
  };
  const names = ["Canal+", "Prime Video", "Netflix", "Disney+", "Apple TV+", "Paramount+", "Max", "OCS", "Crunchyroll"];
  $("#brands").replaceChildren(...names.map(n => [n, list.filter(p => p.brand === n).map(p => p.id)])
    .filter(([, ids]) => ids.length).map(([n, ids]) => toggle(n, ids)));
  $("#providers").replaceChildren(...list.filter(p => !p.brand).map(p => toggle(p.name, [p.id])));
  $("#filter").dispatchEvent(new Event("input"));
}
async function loadLibraries() {
  const box = $("#libraries");
  try {
    const list = await api("/api/libraries");
    box.replaceChildren(...list.map(l => el("label", {className: "sw"},
      el("span", {}, l.name, el("div", {className: "mut", textContent: l.folders.join(", ")})),
      el("input", {type: "checkbox", value: l.id, checked: !S.config.skip_libraries.includes(l.id)}))));
  } catch (e) { box.replaceChildren(el("div", {className: "mut", textContent: "Disponible après la connexion."})); }
}
async function loadBins() {
  for (const app of ["radarr", "sonarr"]) {
    const input = $("#bin-" + app);
    delete input.dataset.initial; input.value = ""; input.disabled = true;
    try { input.value = input.dataset.initial = (await api("/api/recycle?app=" + app)).path; input.disabled = false; }
    catch (e) { input.placeholder = "Disponible après la connexion"; }
  }
}
async function save() {
  const body = {};
  for (const input of $("#form").elements)
    if (input.name) body[input.name] = input.type === "checkbox" ? input.checked : input.value;
  // liste non chargée : on conserve le choix enregistré
  const boxes = [...document.querySelectorAll("#accounts input")];
  if (boxes.length) body.accounts = boxes.filter(b => b.checked).map(b => +b.value);
  if (subs) body.providers = [...subs];
  if (body.live && !S.config.live && !confirm("Activer la suppression réelle des fichiers ?")) return false;
  const libs = [...document.querySelectorAll("#libraries input")];
  if (libs.length) body.skip_libraries = libs.filter(b => !b.checked).map(b => +b.value);
  for (const app of ["radarr", "sonarr"]) {            // avant : la suppression réelle l'exige
    const input = $("#bin-" + app);
    if (input.dataset.initial !== undefined && input.value !== input.dataset.initial)
      await api("/api/recycle", {app, path: input.value});
  }
  lib = null; ser = null; picked.clear(); pickedSeasons.clear();   // à relire avec les nouveaux réglages
  try { await api("/api/config", body); }
  finally { await refresh(); await fillSettings(); }
  return true;
}

let firstTime = false;
$("#loginForm").onsubmit = guard(async () => {
  await api(firstTime ? "/api/setup" : "/api/login", {password: $("#pw").value});
  $("#pw").value = ""; firstTime = false; await enter((await api("/api/session")).role);
});
async function enter(role) {
  if (role?.startsWith("kid:")) return enterKid();
  if (role !== "family") return refresh();
  $("#login").hidden = true; $("#family").hidden = false;
  try { $("#famName").value = localStorage.getItem("pn_name") || ""; } catch (e) { /* facultatif */ }
  $("#famList").replaceChildren(...skeletons(9));
  famData = (await api("/api/family")).movies;
  drawFamily();
}
async function start() {
  const session = await api("/api/session");
  firstTime = session.setup;
  $("#setupHint").hidden = !firstTime;
  $("#loginBtn").textContent = firstTime ? "Créer le mot de passe" : "Se connecter";
  if (firstTime || !session.role) show(false); else await enter(session.role);
}
$("#close").onclick = closeSheet;
$("#sheet").onclick = e => { if (e.target.id === "sheet") closeSheet(); };
$("#freeUp").onclick = () => open_("clean");
$("#gear").onclick = () => open_("settings");
$("#mode").onclick = () => open_("settings");
$("#setupHome button").onclick = () => open_("settings");
document.querySelectorAll("[data-browse]").forEach(b => b.onclick = guard(() => browse(b.dataset.browse, $("#bin-" + b.dataset.browse).value)));
$("#test").onclick = guard(async () => {
  if (!await save()) return;
  $("#status").replaceChildren(el("p", {className: "mut", textContent: "Test en cours…"}));
  const list = await api("/api/test", {});
  svcStates(list);
  const bad = list.filter(t => t.ok === false), fine = list.filter(t => t.ok).length;
  $("#status").replaceChildren(el("p", {className: "server " + (bad.length ? "no" : "yes"),
    textContent: `${pl(fine, "connexion")} en ordre, ${pl(bad.length, "en échec", "en échec")}`}),
    ...bad.map(t => el("p", {className: "why", textContent: `${t.name} : ${t.info}`})));
});
function svcStates(list) {
  for (const t of list) {
    const state = document.querySelector(`.svc[data-svc="${t.id}"] .svcState`);
    if (!state) continue;
    state.className = "svcState server" + (t.ok === true ? " yes" : t.ok === false ? " no" : "");
    state.textContent = t.info;
  }
}
document.querySelectorAll("[data-test]").forEach(b => b.onclick = guard(async () => {
  if (!await save()) return;
  svcStates([{id: b.dataset.test, ok: null, info: "Test en cours…"}]);
  svcStates(await api("/api/test", {only: b.dataset.test}));
}));
$("#syncNow").onclick = guard(async () => {
  if (!await save()) return;
  $("#status").replaceChildren(el("p", {className: "mut", textContent: "Synchronisation en cours, cela peut prendre une ou deux minutes…"}));
  const list = await api("/api/sync", {});
  svcStates(list);
  $("#status").replaceChildren(...list.map(t => el("p", {className: "server" + (t.ok ? " yes" : t.ok === false ? " no" : ""), textContent: `${t.name} : ${t.info}`})));
  refresh();
});
$("#diag").onclick = guard(async () => {
  sheet(el("div", {className: "gap"}), el("p", {className: "mut", textContent: "Diagnostic en cours…"}));
  const lines = await api("/api/diagnostic");
  sheet(el("div", {className: "gap"}), el("h2", {textContent: "Diagnostic"}), ...lines.map(l => el("div", {className: "diag"},
    el("p", {className: "server" + (l.ok === true ? " yes" : l.ok === false ? " no" : ""), textContent: l.title}),
    el("p", {className: "mut", textContent: l.text}))));
});
$("#changePw").onclick = guard(async () => {
  await api("/api/password", {old: $("#oldPw").value, new: $("#newPw").value});
  $("#oldPw").value = $("#newPw").value = ""; toast("Mot de passe changé");
});
$("#form").onsubmit = guard(async () => { if (await save()) toast("Enregistré"); });
$("#detect").onclick = guard(() => detect(true));
$("#ntfyNew").onclick = () => {
  const code = [...crypto.getRandomValues(new Uint8Array(10))].map(b => b.toString(36)).join("");
  $("[name=ntfy_url]").value = "https://ntfy.sh/nettoyeur-" + code;
};
$("#filter").oninput = e => {
  for (const l of $("#providers").children) l.hidden = !l.textContent.toLowerCase().includes(e.target.value.toLowerCase());
};
function open_(name) {
  stopVideos();
  stopMusic();
  const swap = () => {
    tab = name;
    document.querySelectorAll("nav button").forEach(x => x.setAttribute("aria-current", x.dataset.tab === name ? "page" : "false"));
    document.querySelectorAll(".view").forEach(s => s.hidden = s.id !== name);
    scrollTo(0, 0);
  };
  document.startViewTransition ? document.startViewTransition(swap) : swap();
  if (name === "settings") { fillSettings(); traktStatus(); }
  if (name === "where") { initDiscover(); if (whereKind === "foryou") loadForYou(); if (whereKind === "soon") loadSoon(); if (whereKind === "seen") loadHistory(); }
  if (name === "tv") loadTv();
  if (name === "films") libKind === "movies" ? lib || loadLibrary() : ser || loadSeries();
}
document.querySelectorAll("nav button").forEach(b => b.onclick = () => open_(b.dataset.tab));
$("#goSettings").onclick = () => open_("settings");
function setFilter(value) {
  filter = value;
  selected.clear();          // jamais de sélection invisible
  document.querySelectorAll("#chips [data-f]").forEach(x => x.setAttribute("aria-pressed", x.dataset.f === value));
}
document.querySelectorAll("#chips [data-f]").forEach(b => b.onclick = () => { setFilter(b.dataset.f); render(); });
$("#scan").onclick = guard(async () => { await api("/api/scan", {}); toast("Analyse lancée"); setTimeout(refresh, 500); });
$("#all").onclick = () => {
  const keys = S.scan.items.filter(matches).map(i => i.key);
  selected = keys.every(k => selected.has(k)) ? new Set() : new Set(keys);
  render();
};
$("#del").onclick = guard(async () => {
  const limit = selected.size > S.config.max_delete ? `Seuls ${S.config.max_delete} seront traités (plafond des réglages).\n` : "";
  if (!confirm(limit + (S.config.live ? `Supprimer définitivement ${pl(selected.size, "titre")} ?` : `Simuler la suppression de ${pl(selected.size, "titre")} ?`))) return;
  if (!(await api("/api/delete", {keys: [...selected]})).started) return toast("Une analyse est en cours, réessaie dans un instant");
  toast(S.config.live ? "Suppression lancée" : "Simulation lancée, voir le Journal");
  selected.clear(); last = ""; setTimeout(refresh, 500);
});
start().catch(e => { if (!e.silent) toast(e.message); });
// suit les analyses automatiques sans recharger la page
let polled = 0;                 // toutes les 2 s pendant une analyse, sinon toutes les 15 s
setInterval(() => {
  if ($("#app").hidden || document.hidden || !(S && S.busy || Date.now() - polled >= 15000)) return;
  polled = Date.now();
  refresh().catch(() => {});
}, 2000);
document.addEventListener("visibilitychange", () => {
  if (document.hidden) { stopVideos(); stopMusic(); }
  if (document.hidden || $("#app").hidden) return;
  refresh().catch(() => {});
  if (tab === "tv") loadTv();
  if (tab === "home" && Date.now() - homeTime > 30 * 60000) loadHome();
});

/* quiz en famille : chansons, jeux vidéo, extraits vidéo, rébus, blind test, images, acteurs, résumés, émissions */
const GAMES = [["mix", "🎲", "Mélange", "Un peu de tout"], ["video", "🎬", "Extraits vidéo", "Reconnaître la scène"],
  ["music", "🎵", "Musiques de films", "Blind test"],
  ["songs", "🎤", "Chansons", "Titre et artiste"], ["games", "🕹️", "Jeux vidéo", "Images, sons, rébus"], ["rebus", "🧩", "Rébus", "Des emojis à décoder"],
  ["image", "🖼️", "Image mystère", "Elle sort du flou"], ["cast", "🎭", "Acteurs", "Trois visages"],
  ["story", "📖", "Résumé", "Titre masqué"], ["tv", "📺", "Émissions TV", "En rébus"]];
// niveau : secondes d'extrait, secondes pour que l'image soit nette, chrono
const LEVELS = {easy: {clip: 25, blur: 5, chrono: 30}, normal: {clip: 19, blur: 9, chrono: 20}, hard: {clip: 8, blur: 16, chrono: 10}};
const EMBED = "https://www.youtube-nocookie.com";
let quiz = {mode: "mix", players: 1, each: 10, family: false, timer: false, level: "progressive",
  multi: false, survival: false, sound: !/iPhone|iPad|Android/.test(navigator.userAgent)}, quizTicket = 0, quizClock = 0, quizTube = null;
function stopClip() { clearTimeout(quizTube?.timer); quizTube?.stage.replaceChildren(); quizTube = null; }
function stopQuiz() { quizTicket++; clearInterval(quizClock); stopClip(); stopHost(); }
$("#sheet").addEventListener("close", stopQuiz);
$("#quizBtn").onclick = () => quizSetup();
addEventListener("message", e => {
  if (!quizTube?.frame || e.source !== quizTube.frame.contentWindow) return;
  let d;
  try { d = JSON.parse(e.data); } catch (x) { return; }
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
function choicePills(key, options, changed) {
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
function quizSwitch(key, label, changed) {
  const input = el("input", {type: "checkbox", checked: quiz[key]});
  input.onchange = () => { quiz[key] = input.checked; changed?.(); };
  return el("label", {className: "sw"}, label, input);
}
function gameCards() {
  const grid = el("div", {className: "games", role: "group"});
  grid.append(...GAMES.map(([value, icon, name, hint]) => {
    const b = button("", "game", () => {
      quiz.mode = value;
      [...grid.children].forEach(x => x.setAttribute("aria-pressed", x === b));
    });
    b.replaceChildren(el("span", {className: "gameIcon", textContent: icon}), el("b", {textContent: name}), el("small", {textContent: hint}));
    b.setAttribute("aria-pressed", quiz.mode === value);
    return b;
  }));
  return grid;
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
  const solo = el("div", {}, el("h4", {textContent: "Joueurs, chacun son tour"}), choicePills("players", [1, 2, 3, 4, 5, 6].map(n => [n, String(n)])));
  const each = el("h4"), go = button("", "wide pri", guard(() => quiz.multi ? hostStart() : quizStart()));
  const survival = quizSwitch("survival", "Mode survie : 3 vies, un seul joueur", () => paint());
  const effects = el("input", {type: "checkbox", checked: !FX.muted()});
  effects.onchange = () => FX.setMuted(!effects.checked);
  const fixed = el("div");
  const paint = () => {
    const alive = quiz.survival && !quiz.multi;
    survival.hidden = quiz.multi;
    fixed.hidden = alive;
    solo.hidden = quiz.multi;
    each.textContent = quiz.multi ? "Nombre de questions" : "Questions par joueur";
    go.textContent = quiz.multi ? "Créer la partie" : alive ? "Jouer en survie" : "Commencer";
  };
  quizSheet(el("h2", {className: "showHead", textContent: "Quiz"}), rankCard(),
    el("h4", {textContent: "Comment répondre ?"}), choicePills("multi", [[false, "Sur cet écran"], [true, "Chacun son téléphone"]], paint),
    gameCards(),
    survival, fixed,
    quizSwitch("family", "Pour toute la famille"), quizSwitch("timer", "Chrono par question"),
    el("label", {className: "sw"}, "Effets sonores", effects),
    el("div", {className: "quizFoot"}, go));
  fixed.append(el("h4", {textContent: "Difficulté"}), choicePills("level", [["progressive", "Progressif"], ["easy", "Facile"], ["normal", "Normal"], ["hard", "Difficile"]]),
    solo, each, choicePills("each", [[5, "5"], [10, "10"], [20, "20"]]));
  paint();
}
/* à plusieurs : cet écran montre les questions, chaque joueur répond sur son téléphone */
let host = null;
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
  quizSheet(el("h2", {className: "showHead", textContent: "Quiz"}),
    el("p", {className: "quizWait", textContent: "🍿"}), el("p", {className: "mut center", textContent: "Préparation des questions…"}));
  let d;
  try {
    d = await api("/api/room", {mode: quiz.mode, each: quiz.each, family: quiz.family, level: quiz.level, timer: quiz.timer});
  } catch (e) {
    if (ticket === quizTicket) quizSheet(el("h2", {className: "showHead", textContent: "Quiz"}), el("p", {textContent: e.message}), button("Retour", "wide", quizSetup));
    return;
  }
  if (ticket !== quizTicket || !$("#sheet").open) return api("/api/room/close", {code: d.code});
  host = {code: d.code, version: -1, shown: "", timer: 0};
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
  }, 1000);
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
function hostLobby(d) {
  const url = `${location.origin}/jouer?code=${d.code}`;
  const qr = qrcode(0, "M");
  qr.addData(url);
  qr.make();
  const list = el("div", {className: "quizPlayers big"});
  const go = button("Lancer la partie", "wide pri", async () => {
    go.disabled = true;
    await FX.countdown();
    hostNext(d)();
  });
  quizSheet(el("h2", {className: "showHead", textContent: "Rejoignez la partie"}),
    el("div", {className: "hostJoin"},
      el("img", {className: "hostQr", src: qr.createDataURL(8, 16), alt: "QR code de la partie"}),
      el("div", {}, el("p", {textContent: "Scannez avec votre téléphone, sur le même Wi-Fi, ou ouvrez"}),
        el("p", {className: "hostUrl", textContent: `${location.host}/jouer`}), el("p", {className: "hostCode", textContent: d.code}))),
    list, el("div", {className: "quizFoot"}, go));
  let joined = 0;
  host.update = now => {
    if (now.players.length > joined) FX.play("tap");
    joined = now.players.length;
    list.replaceChildren(...now.players.map(p => el("span", {textContent: p.name})));
    go.disabled = !now.players.length;
    go.textContent = now.players.length ? `Lancer la partie (${pl(now.players.length, "joueur")})` : "En attente des joueurs…";
  };
}
function hostQuestion(d) {
  stopMusic();
  stopClip();
  const q = d.question, media = quizMedia(q);
  const answers = q.choices.map((text, i) => answerButton(text, i));
  answers.forEach(b => b.classList.add("shown"));
  const clock = el("div", {className: "quizClock", hidden: true}, el("i"), el("span"));
  const chips = el("div", {className: "quizPlayers"}), foot = el("div", {className: "quizFoot"});
  foot.append(button("Afficher la réponse", "wide", hostNext(d)));
  const result = el("div");
  quizSheet(el("div", {className: "quizTop"},
      el("span", {textContent: `Question ${d.n + 1} sur ${d.total} · code ${d.code}`}),
      el("progress", {max: d.total, value: d.n + 1})),
    el("div", {className: "quizRow"}, chips, levelBadge(q.level)),
    el("h3", {className: "quizPrompt", textContent: q.prompt}),
    media.node, clock, answerGrid(answers), result, foot);
  host.screen = {media, answers, clock, result, foot};
  host.update = now => {
    if (now.phase !== "question") return;
    chips.replaceChildren(...now.players.map(p => el("span", {className: p.answered ? "now" : "", textContent: (p.answered ? "✓ " : "") + p.name})));
    clock.hidden = now.left == null;
    if (now.left != null) {
      clock.firstChild.style.width = now.left / now.limit * 100 + "%";
      clock.lastChild.textContent = now.left + " s";
    }
  };
  if (d.phase === "question") media.start();
}
function hostReveal(d) {
  const {media, answers, clock, result, foot} = host.screen, q = d.question;
  host.update = null;
  media.reveal();
  FX.play(d.players.some(p => p.win) ? "good" : "bad");
  if (d.players.some(p => p.win)) FX.confetti(50);
  clock.hidden = true;
  answers.forEach((b, i) => {
    b.classList.remove("shown");
    b.classList.add(i === q.answer ? "right" : "wrong");
    if (i !== q.answer && !d.counts[i]) b.classList.replace("wrong", "off");
    if (d.counts[i]) b.append(el("em", {textContent: d.counts[i]}));
  });
  const last = d.n + 1 >= d.total;
  result.replaceChildren(
    el("div", {className: "quizAnswer win"}, q.poster ? picture(q.poster, "", "") : "",
      el("div", {}, el("p", {className: "verdict", textContent: q.title}), q.detail ? el("p", {className: "mut small", textContent: q.detail}) : "")),
    hostBoard(d.players, true));
  foot.replaceChildren(button(last ? "Voir le classement" : "Question suivante", "wide pri", hostNext(d)));
  $("#sheet").scrollTo({top: $("#sheet").scrollHeight, behavior: "smooth"});
}
const hostBoard = (players, gains) => el("ol", {className: "quizRank"}, ...players.map(p => el("li", {className: p.rank === 1 ? "first" : ""},
  el("span", {textContent: `${p.rank}. ${p.name}`}), el("b", {textContent: gains && p.gained ? `${p.score} (+${p.gained})` : p.score}))));
function hostEnd(d) {
  stopMusic();
  stopClip();
  host.update = null;
  const winners = d.players.filter(p => p.rank === 1).map(p => p.name);
  quizSheet(el("h2", {className: "showHead", textContent: "Classement"}),
    el("p", {className: "quizWait", textContent: "🏆"}),
    el("p", {className: "quizScore", textContent: winners.length > 1 ? "Égalité : " + winners.join(", ") : `${winners[0]} gagne !`}),
    hostBoard(d.players),
    el("div", {className: "quizFoot two"}, button("Nouvelle partie", "wide pri", guard(hostStart)), button("Changer de jeu", "wide", quizSetup)));
  FX.play("win");
  FX.confetti(150);
}
async function quizStart() {
  FX.unlock();
  stopQuiz();
  const ticket = quizTicket;
  quizSheet(el("h2", {className: "showHead", textContent: "Quiz"}),
    el("p", {className: "quizWait", textContent: "🍿"}), el("p", {className: "mut center", textContent: "Préparation des questions…"}));
  let d;
  try {
    d = await api("/api/quiz?" + new URLSearchParams(quiz.survival ? {mode: quiz.mode, count: 30, family: quiz.family ? 1 : 0, level: "progressive", players: 1}
      : {mode: quiz.mode, count: quiz.each * quiz.players, family: quiz.family ? 1 : 0, level: quiz.level, players: quiz.players}));
  } catch (e) {
    if (ticket === quizTicket) quizSheet(el("h2", {className: "showHead", textContent: "Quiz"}), el("p", {textContent: e.message}), button("Retour", "wide", quizSetup));
    return;
  }
  if (ticket !== quizTicket || !$("#sheet").open) return;
  // chaque joueur a le même nombre de questions
  const players = quiz.survival ? 1 : quiz.players;
  const total = d.questions.length - d.questions.length % players || d.questions.length;
  const zero = () => Array(players).fill(0);
  await FX.countdown();
  if (ticket !== quizTicket || !$("#sheet").open) return;
  quizAsk({list: d.questions.slice(0, total), n: 0, scores: zero(), hits: zero(), streaks: zero(), best: 0,
    jokers: Array(players).fill(1), lives: quiz.survival ? 3 : null, found: []});
}
/* extrait vidéo : le cadre est recadré pour que le titre de la vidéo reste hors champ */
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
    quizTube = {frame, stage, timer: 0, seconds: rules.clip, over: () => { stopClip(); stage.append(replay()); }};
    stage.replaceChildren(el("div", {className: "player quizFrame"}, frame));
    sound.textContent = quiz.sound ? "🔊 Son activé" : "🔇 Activer le son";
    sound.className = quiz.sound ? "" : "pri";
    hint.textContent = quiz.sound ? "Si la vidéo ne démarre pas, touche ▶ au milieu de l'image." : "";
  }
  const tools = el("div", {className: "quizTools"}, sound, button("Revoir", "", play));
  if (q.videos.length > 1) tools.append(button("Autre extrait", "", () => { n = (n + 1) % q.videos.length; play(); }));
  return {nodes: [stage, tools, hint], play};
}
// ce qui fait deviner : vidéo, emojis, image, résumé, visages ou musique
function quizMedia(q) {
  const clip = q.videos ? quizClip(q) : null;
  // au premier morceau, l'iPhone peut exiger un toucher : pas de message dans ce cas
  const listen = auto => { stopMusic(); player.src = q.audio; player.play().catch(() => { if (!auto) toast("Lecture impossible"); }); };
  const node = el("div", {},
    clip ? el("div", {className: "quizClip"}, ...clip.nodes) : "",
    q.emoji ? el("p", {className: "quizEmoji", textContent: q.emoji}) : "",
    q.image ? el("div", {className: "quizShot"}, picture(q.image, "quizImage")) : "",
    q.text ? el("p", {className: "quizText", textContent: q.text}) : "",
    q.people ? el("div", {className: "quizPeople"}, ...q.people.map(p => el("span", {className: "actor"},
      picture(p.photo, "", "") || el("span", {className: "initial", textContent: p.name[0]}), el("b", {textContent: p.name})))) : "",
    q.audio ? el("div", {className: "quizDisc"}, button("Écouter l'extrait", "wide play", () => listen(), "play")) : "");
  const shot = node.querySelector(".quizImage");
  if (shot) shot.style.animationDuration = LEVELS[q.level].blur + "s";
  return {node,
    start() { if (q.audio) listen(true); if (clip) clip.play(); },
    reveal() { stopMusic(); stopClip(); node.querySelector(".quizClip")?.remove(); node.querySelector(".quizImage")?.classList.add("clear"); }};
}
const levelBadge = level => el("em", {className: "quizLevel " + level, textContent: {easy: "Facile", normal: "Normal", hard: "Difficile"}[level]});
function answerButton(text, i, onclick) {
  const b = button("", "answer", onclick);
  b.replaceChildren(el("b", {textContent: "ABCDEF"[i]}), el("span", {textContent: text}));
  return b;
}
const answerGrid = answers => el("div", {className: answers.length > 4 ? "answers six" : "answers"}, ...answers);
const multiplier = streak => streak >= 5 ? 3 : streak >= 3 ? 2 : 1;
function quizAsk(game) {
  const {list, n, scores, hits, streaks, jokers, found} = game;
  const q = list[n], who = n % scores.length, ticket = quizTicket, began = Date.now();
  stopMusic();
  stopClip();
  const result = el("div"), clock = el("div", {className: "quizClock", hidden: true}, el("i"), el("span"));
  const media = quizMedia(q);
  const answers = q.choices.map((text, i) => answerButton(text, i, () => answer(i)));
  const chips = el("div", {className: "quizPlayers"});
  const paint = () => chips.replaceChildren(...scores.map((s, i) => el("span", {className: i === who ? "now" : "",
    textContent: scores.length > 1 ? `J${i + 1} · ${s}` : pl(s, "point")})));
  const hearts = () => game.lives == null ? "" : " " + "❤️".repeat(game.lives) + "🖤".repeat(3 - game.lives);
  const count = el("span", {textContent: (game.lives == null ? `Question ${n + 1} sur ${list.length}` : `Survie, question ${n + 1}`) + hearts()});
  const combo = el("p", {className: "quizCombo", textContent: streaks[who] > 1 ? `🔥 ${streaks[who]} d'affilée` +
    (multiplier(streaks[who] + 1) > 1 ? `, prochaine réponse ×${multiplier(streaks[who] + 1)}` : "") : ""});
  // le joker retire la moitié des mauvaises réponses, une fois par joueur
  const joker = button("✨ Joker 50/50", "joker", () => {
    jokers[who] = 0;
    joker.hidden = true;
    FX.play("joker");
    const wrong = answers.filter((b, i) => i !== q.answer).sort(() => Math.random() - .5);
    wrong.slice(0, Math.ceil(wrong.length / 2)).forEach(b => { b.classList.add("gone"); b.disabled = true; });
  });
  joker.hidden = !jokers[who];
  paint();
  function answer(picked) {
    clearInterval(quizClock);
    const win = picked === q.answer;
    streaks[who] = win ? streaks[who] + 1 : 0;
    game.best = Math.max(game.best, streaks[who]);
    // 100 points, jusqu'à 100 de plus pour la rapidité, le tout doublé ou triplé par les séries
    const gained = win ? (100 + Math.max(0, Math.round(100 * (1 - (Date.now() - began) / 20000)))) * multiplier(streaks[who]) : 0;
    scores[who] += gained;
    hits[who] += win ? 1 : 0;
    if (!win && game.lives != null) game.lives--;
    found.push({q, who, win});
    paint();
    joker.hidden = true;
    combo.textContent = "";
    count.textContent = (game.lives == null ? `Question ${n + 1} sur ${list.length}` : `Survie, question ${n + 1}`) + hearts();
    answers.forEach((b, i) => {
      b.disabled = true;
      if (i === q.answer) b.classList.add("right"); else if (i === picked) b.classList.add("wrong");
    });
    clock.hidden = true;
    media.reveal();
    if (win) {
      const hot = multiplier(streaks[who]);
      FX.play(hot > 1 ? "combo" : "good");
      FX.confetti(30 * hot);
      FX.burst(hot > 1 ? `🔥 ×${hot}` : `+${gained}`, "good");
    } else {
      FX.play("bad");
      FX.burst(picked < 0 ? "⏰" : game.lives === 0 ? "💀" : "❌", "bad");
    }
    const last = n + 1 >= list.length || game.lives === 0;
    result.replaceChildren(
      el("div", {className: "quizAnswer " + (win ? "win" : "lose")}, q.poster ? picture(q.poster, "", "") : "",
        el("div", {}, el("p", {className: "verdict", textContent: win ? streaks[who] > 2 ? `${streaks[who]} d'affilée !` : "Bien joué !"
            : picked < 0 ? "Temps écoulé." : "Raté."}),
          el("b", {textContent: q.title}), q.detail ? el("p", {className: "mut small", textContent: q.detail}) : "",
          win ? el("p", {className: "quizGain", textContent: `+${gained} points`}) : "")),
      el("div", {className: "quizFoot"}, button(last ? "Voir le résultat" : "Question suivante", "wide pri",
        () => last ? quizEnd(game) : (game.n++, quizAsk(game)))));
    $("#sheet").scrollTo({top: $("#sheet").scrollHeight, behavior: "smooth"});
  }
  quizSheet(el("div", {className: "quizTop"}, count,
      el("progress", {max: list.length, value: n + 1})),
    el("div", {className: "quizRow"}, chips, levelBadge(q.level)),
    el("div", {className: "quizTools2"}, combo, joker),
    el("h3", {className: "quizPrompt", textContent: q.prompt}),
    media.node, clock, answerGrid(answers), result);
  media.start();
  clearInterval(quizClock);
  if (quiz.timer) {
    const limit = LEVELS[q.level].chrono + (q.videos ? 10 : 0), [bar, label] = clock.children;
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
      if (left <= 0) answer(-1); else if (left <= 5) FX.play("tick");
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
  quizSheet(el("h2", {className: "showHead", textContent: lives === 0 ? "Partie terminée" : "Résultat"}),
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
  if (alone) FX.climb(big, scores[0], scores[0] > 1 ? " points" : " point"); else big.textContent = winners.length > 1 ? "Égalité !" : `Le joueur ${winners[0]} gagne !`;
  if (record || up || !alone) {
    FX.play("win");
    FX.confetti(120);
    if (up) FX.burst("⭐ " + RANKS[rankOf(total)][1]);
  }
}

/* apparence : choix propre à cet appareil, « auto » suit le téléphone */
function setLook(value) {
  const root = document.documentElement;
  if (value === "light" || value === "dark") root.dataset.look = value; else delete root.dataset.look;
  document.querySelectorAll('meta[name="theme-color"]').forEach(m => {
    const own = m.media.includes("light") ? "#f3f5f9" : "#0e1624";
    m.content = value === "light" ? "#f3f5f9" : value === "dark" ? "#0e1624" : own;
  });
}
let look = "auto";
try { look = localStorage.getItem("pn_look") || "auto"; } catch (e) { /* facultatif */ }
setLook(look);
$("#look").value = ["light", "dark"].includes(look) ? look : "auto";
$("#look").onchange = e => {
  setLook(e.target.value);
  try { localStorage.setItem("pn_look", e.target.value); } catch (err) { /* facultatif */ }
};
