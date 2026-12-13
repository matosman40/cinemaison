"use strict";
// images, extraits et musiques d'une question : page des joueurs à distance et écran du Studio
const BLUR = {easy: 5, normal: 9, hard: 16}, CLIP = {easy: 25, normal: 19, hard: 8};
const EMBED = "https://www.youtube-nocookie.com";
function mediaNode(media, level, revealed, loud = false) {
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
    } else if (media.sharp) {
      box.classList.add("whole");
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
    let n = 0, sound = loud, frame = null;
    const stage = el("div", {className: "quizStage"});
    const start = () => {
      const v = media.videos[n];
      frame = el("iframe", {title: "Extrait à deviner", allow: "autoplay; encrypted-media",
        referrerPolicy: "strict-origin-when-cross-origin",
        src: `${EMBED}/embed/${encodeURIComponent(v.key)}?autoplay=1&mute=${sound ? 0 : 1}&playsinline=1&controls=0` +
          `&disablekb=1&fs=0&rel=0&iv_load_policy=3&enablejsapi=1&hl=fr&start=${v.start}&end=${v.start + CLIP[level]}`});
      listenTube(frame, () => { if (n + 1 < media.videos.length) { n++; start(); } });
      stage.replaceChildren(el("div", {className: "quizFrame"}, frame));
    };
    const tools = el("div", {className: "quizTools"}, ...[["🔊 Avec le son", true], ["Revoir", false]].map(([label, on]) => {
      const b = el("button", {type: "button", textContent: label});
      b.onclick = () => { sound = sound || on; start(); };
      return b;
    }));
    if (media.videos.length > 1) {
      const other = el("button", {type: "button", textContent: "Autre extrait"});
      other.onclick = () => { n = (n + 1) % media.videos.length; start(); };
      tools.append(other);
    }
    start();
    node.append(stage, tools, el("p", {className: "listNote", textContent: "Pas d'image ou pas de son ? Touchez ▶ dans la vidéo."}));
  }
  if (media.audio && !revealed) {
    // sur l'écran qui doit jouer seul, on réutilise le lecteur déjà débloqué par un toucher
    const audio = loud ? FX.speaker : el("audio", {preload: "auto"});
    audio.src = media.audio;
    audio.controls = true;
    audio.setAttribute("controlslist", "nodownload noplaybackrate");
    node.append(audio);
    if (loud) {
      const tap = el("button", {type: "button", className: "wide pri", textContent: "🔊 Toucher pour écouter", hidden: true});
      tap.onclick = () => audio.play().then(() => { tap.hidden = true; }).catch(() => {});
      audio.onplaying = () => { tap.hidden = true; };
      node.append(tap);
      audio.play().catch(e => { if (e.name === "NotAllowedError") tap.hidden = false; });
    }
  }
  return node;
}

// une vidéo YouTube peut refuser d'être lue ici : on le sait par ses messages, et on passe à la suivante
const tubes = new Map();
function listenTube(frame, failed) {
  tubes.clear();
  tubes.set(frame, failed);
  frame.onload = () => frame.contentWindow?.postMessage(JSON.stringify({event: "listening", id: 1}), EMBED);
}
addEventListener("message", e => {
  if (e.origin !== EMBED) return;
  for (const [frame, failed] of tubes) {
    if (e.source !== frame.contentWindow) continue;
    let data;
    try { data = JSON.parse(e.data); } catch (x) { return; }
    if (data.event === "onError" || data.info?.errorCode) { tubes.delete(frame); failed(); }
  }
});
