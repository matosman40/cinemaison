"use strict";
// effets du quiz, partagés par l'écran principal et les téléphones : sons de synthèse, confettis, compte à rebours
const FX = (() => {
  let audio = null;
  const calm = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
  const muted = () => { try { return localStorage.getItem("pn_fx") === "off"; } catch (e) { return false; } };
  const setMuted = off => { try { localStorage.setItem("pn_fx", off ? "off" : "on"); } catch (e) { /* non mémorisé */ } };
  // les navigateurs n'autorisent le son qu'après un toucher : à appeler depuis un bouton
  function unlock() {
    // iPhone : sans cela, le bouton « silencieux » coupe aussi les effets
    try { if (navigator.audioSession) navigator.audioSession.type = "playback"; } catch (e) { /* non pris en charge */ }
    try { audio ||= new (window.AudioContext || window.webkitAudioContext)(); audio.resume(); } catch (e) { audio = null; }
    prime(speaker);
  }
  // un lecteur unique : Safari ne laisse rejouer tout seul qu'un lecteur déjà lancé par un toucher
  const speaker = new Audio();
  const primed = new WeakSet();
  const SILENCE = "data:audio/wav;base64,UklGRiYAAABXQVZFZm10IBAAAAABAAEAQB8AAIA+AAACABAAZGF0YQIAAAAAAA==";
  function prime(player) {
    if (primed.has(player) || player.getAttribute("src")) return;
    primed.add(player);
    player.src = SILENCE;
    player.play().then(() => { if (player.getAttribute("src") === SILENCE) { player.pause(); player.removeAttribute("src"); } })
      .catch(() => { primed.delete(player); player.removeAttribute("src"); });
  }
  // [fréquence, départ, durée, forme]
  const SOUNDS = {
    tap: [[520, 0, .05]], count: [[440, 0, .12]], go: [[660, 0, .1], [990, .08, .28]],
    good: [[660, 0, .12], [880, .08, .12], [1320, .16, .26]],
    combo: [[660, 0, .08], [830, .07, .08], [990, .14, .08], [1320, .21, .32]],
    bad: [[220, 0, .2, "sawtooth"], [146, .16, .32, "sawtooth"]],
    tick: [[1200, 0, .04, "square"]], joker: [[900, 0, .07], [600, .07, .12]],
    win: [[523, 0, .14], [659, .14, .14], [784, .28, .14], [1047, .42, .45], [784, .62, .12], [1047, .74, .5]]};
  function play(name) {
    if (!audio || muted()) return;
    if (audio.state !== "running") audio.resume().catch(() => {});      // après un appel ou un écran éteint
    for (const [freq, at, length, type = "triangle"] of SOUNDS[name] || []) {
      const osc = audio.createOscillator(), gain = audio.createGain(), start = audio.currentTime + at;
      osc.type = type;
      osc.frequency.value = freq;
      gain.gain.setValueAtTime(type === "triangle" ? .16 : .06, start);
      gain.gain.exponentialRampToValueAtTime(.001, start + length);
      osc.connect(gain).connect(audio.destination);
      osc.start(start);
      osc.stop(start + length);
    }
  }
  const layer = () => document.querySelector("dialog[open]") || document.body;
  function confetti(count = 60) {
    if (calm()) return;
    const box = document.createElement("div");
    box.className = "confetti";
    for (let i = 0; i < count; i++) {
      const bit = document.createElement("i");
      bit.style.left = Math.random() * 100 + "%";
      bit.style.background = ["#ffb547", "#5fd3a2", "#4cc3ff", "#c08bff", "#ff8fc7", "#ff6b6b"][i % 6];
      bit.style.animationDelay = Math.random() * .35 + "s";
      bit.style.setProperty("--drift", (Math.random() * 160 - 80) + "px");
      bit.style.setProperty("--turn", (Math.random() * 900 - 450) + "deg");
      box.append(bit);
    }
    layer().append(box);
    setTimeout(() => box.remove(), 2600);
  }
  // un gros message qui jaillit au milieu de l'écran
  function burst(text, kind = "") {
    const box = document.createElement("div");
    box.className = "burst " + kind;
    box.textContent = text;
    box.setAttribute("aria-hidden", "true");
    layer().append(box);
    setTimeout(() => box.remove(), 1100);
  }
  async function countdown() {
    if (calm()) return;
    for (const step of ["3", "2", "1", "Partez !"]) {
      burst(step, "count");
      play(step === "Partez !" ? "go" : "count");
      await new Promise(done => setTimeout(done, 650));
    }
  }
  function climb(node, to, suffix = "") {
    if (calm()) { node.textContent = to + suffix; return; }
    const start = performance.now();
    const step = now => {
      const part = Math.min(1, (now - start) / 900);
      node.textContent = Math.round(to * (1 - (1 - part) ** 3)) + suffix;
      if (part < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  }
  // ---------- ambiance : musique d'attente, roulement de tambour, voix de l'animateur ----------
  let loop = 0, beat = 0;
  const TUNE = [262, 330, 392, 523, 392, 330, 294, 370, 440, 587, 440, 370, 220, 262, 330, 440, 330, 262, 196, 247, 294, 392, 294, 247];
  function note(freq, at, length, volume, type = "triangle") {
    const osc = audio.createOscillator(), gain = audio.createGain();
    osc.type = type;
    osc.frequency.value = freq;
    gain.gain.setValueAtTime(volume, at);
    gain.gain.exponentialRampToValueAtTime(.001, at + length);
    osc.connect(gain).connect(audio.destination);
    osc.start(at);
    osc.stop(at + length);
  }
  // musique d'attente en boucle, fabriquée sur place (aucun fichier à télécharger)
  function music(on) {
    if (!on) { clearInterval(loop); loop = 0; return; }
    if (loop) return;
    loop = setInterval(() => {
      if (!audio || muted() || audio.state !== "running" || document.hidden) return;
      const at = audio.currentTime + .02;
      note(TUNE[beat % TUNE.length], at, .28, .05);
      if (beat % 6 === 0) note(TUNE[beat % TUNE.length] / 2, at, 1.4, .06, "sine");
      beat++;
    }, 260);
  }
  function drum(seconds = 1.2) {
    if (!audio || muted()) return;
    const hits = Math.floor(seconds * 22);
    for (let i = 0; i < hits; i++) note(70 + Math.random() * 40, audio.currentTime + i / 22, .06, .03 + .09 * i / hits, "square");
    note(880, audio.currentTime + seconds, .5, .09);
    note(110, audio.currentTime + seconds, .6, .12, "sawtooth");
  }
  // la voix de l'animateur : celle du navigateur, en français
  const voiceOn = () => { try { return localStorage.getItem("pn_voice") === "on"; } catch (e) { return false; } };
  const setVoice = on => { try { localStorage.setItem("pn_voice", on ? "on" : "off"); } catch (e) { /* non mémorisé */ } };
  function say(text, force = false) {
    if (!window.speechSynthesis || muted() || !(force || voiceOn())) return;
    speechSynthesis.cancel();
    const words = new SpeechSynthesisUtterance(String(text).replace(/[\p{Extended_Pictographic}\uFE0F\u200D«»]/gu, " "));
    words.lang = "fr-FR";
    words.voice = speechSynthesis.getVoices().find(v => v.lang.startsWith("fr")) || null;
    words.rate = .98;
    speechSynthesis.speak(words);
  }
  const hush = () => window.speechSynthesis?.cancel();
  return {unlock, play, confetti, burst, countdown, climb, muted, setMuted, speaker, prime, music, drum, say, hush, voiceOn, setVoice, calm};
})();
