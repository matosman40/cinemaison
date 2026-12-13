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
    let sound = loud;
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
    const audio = el("audio", {src: media.audio, controls: true, preload: "auto", autoplay: loud});
    audio.setAttribute("controlslist", "nodownload noplaybackrate");
    node.append(audio);
  }
  return node;
}
