import { waitStage } from "./wait_stage.js";

const PHRASES = [
  "Ajustando o capacete…",
  "Passando a lupa em cada linha…",
  "Traduzindo o juridiquês…",
  "Procurando casos parecidos na gaveta…",
  "Conferindo os códigos duas vezes…",
  "Ligando os pontos…",
];
const PHRASE_MS = 2400;
const STAGE_CHECK_MS = 250;
const TITLES = {
  normal: "Analisando o dispositivo",
  long: "Está demorando mais que o normal",
};
const REDUCED_MOTION = window.matchMedia("(prefers-reduced-motion: reduce)");

const screen = document.querySelector("#waiting");
const title = document.querySelector("#waiting-title");

function showPhrase(position) {
  const phrase = document.createElement("p");
  phrase.id = "waiting-phrase";
  phrase.textContent = PHRASES[position % PHRASES.length];
  document.querySelector("#waiting-phrase").replaceWith(phrase);
}

function showStage(stage) {
  if (screen.dataset.stage === stage) return;
  screen.dataset.stage = stage;
  title.textContent = TITLES[stage];
}

export function startWaiting(onGiveUp) {
  const startedAt = performance.now();
  let position = 0;
  showStage("normal");
  showPhrase(position);
  const phrases = REDUCED_MOTION.matches
    ? null
    : setInterval(() => showPhrase((position += 1)), PHRASE_MS);
  const stages = setInterval(() => {
    const stage = waitStage(performance.now() - startedAt);
    if (stage === "gave_up") onGiveUp();
    else showStage(stage);
  }, STAGE_CHECK_MS);
  return () => {
    clearInterval(phrases);
    clearInterval(stages);
  };
}
