import { loadCatalog, requestIndication } from "./api.js";
import { confirmWith } from "./confirm_dialog.js";
import { paragraph } from "./dom.js";
import { clearEntry, focusEntry, setUpEntry } from "./entry.js";
import { createResultScreen } from "./result.js";
import { startWaiting } from "./waiting.js";
import { freezeWattWhenMotionIsReduced } from "./watt.js";

const SCREENS = ["entry", "waiting", "unavailable", "result"];
const HEADINGS = {
  waiting: "#waiting-title",
  unavailable: "#unavailable-title",
  result: "#result-title",
};

const newAnalysis = document.querySelector("#new-analysis");
const baseVersion = document.querySelector("#base-version");
const result = createResultScreen();
let lastSubmission = null;

function show(screen) {
  document.body.dataset.screen = screen;
  for (const name of SCREENS) document.querySelector(`#${name}`).hidden = name !== screen;
  newAnalysis.hidden = screen !== "result";
  baseVersion.textContent = screen === "result" ? `Base v${result.baseVersion()}` : "";
  if (screen === "entry") focusEntry();
  else document.querySelector(HEADINGS[screen]).focus();
}

async function answerTo(submission, signal) {
  const [response, catalog] = await Promise.all([
    requestIndication(submission.ruling, submission.lawsuit, signal),
    loadCatalog(signal),
  ]);
  return { ...submission, response, catalog };
}

async function analyze(submission) {
  lastSubmission = submission;
  const patience = new AbortController();
  show("waiting");
  const stopWaiting = startWaiting(() => patience.abort());
  const answer = await answerTo(submission, patience.signal).catch(() => null);
  stopWaiting();
  if (answer === null) {
    show("unavailable");
    return;
  }
  result.open(answer);
  show("result");
}

async function startOver() {
  if (result.hasUnsavedAnalysis()) {
    const discarding = await confirmWith({
      heading: "Descartar esta análise?",
      content: [paragraph("A análise aberta ainda não foi salva. Se sair agora, ela se perde.")],
      acceptLabel: "Descartar",
      cancelLabel: "Continuar na análise",
    });
    if (!discarding) return;
  }
  result.close();
  clearEntry();
  show("entry");
}

setUpEntry(analyze);
newAnalysis.addEventListener("click", startOver);
document.querySelector("#saved-new-analysis").addEventListener("click", startOver);
document.querySelector("#retry").addEventListener("click", () => analyze(lastSubmission));
document.querySelector("#back-to-text").addEventListener("click", () => show("entry"));
freezeWattWhenMotionIsReduced();
