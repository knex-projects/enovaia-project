const STORAGE_KEY = "enova-reviewer";
const FINAL_WARNING = "Depois de salvar, não dá para alterar.";

const bar = document.querySelector("#save-bar");
const reviewer = document.querySelector("#reviewer");
const message = document.querySelector("#save-message");
const button = bar.querySelector(".save");
const savedBar = document.querySelector("#saved-bar");
const savedMessage = document.querySelector("#saved-message");

function lastReviewer() {
  try {
    return window.localStorage.getItem(STORAGE_KEY) ?? "";
  } catch {
    return "";
  }
}

export function rememberReviewer(name) {
  try {
    window.localStorage.setItem(STORAGE_KEY, name);
  } catch {}
}

function showMessage(text, failed) {
  message.textContent = text;
  message.classList.toggle("failed", failed);
}

export function showSaveFailure(text) {
  showMessage(text, true);
}

export function setSaving(saving) {
  button.setAttribute("aria-disabled", String(saving));
  button.textContent = saving ? "Salvando…" : "Salvar análise";
}

export function resetSaveBar() {
  bar.hidden = false;
  savedBar.hidden = true;
  reviewer.value = lastReviewer();
  setSaving(false);
  showMessage(FINAL_WARNING, false);
}

export function showSaved(text) {
  bar.hidden = true;
  savedBar.hidden = false;
  savedMessage.textContent = text;
  savedMessage.focus();
}

export function setUpSaveBar(onSave) {
  bar.addEventListener("submit", (event) => {
    event.preventDefault();
    if (button.getAttribute("aria-disabled") === "true") return;
    const name = reviewer.value.trim();
    if (!name) {
      showSaveFailure("Digite seu nome para salvar.");
      reviewer.focus();
      return;
    }
    showMessage(FINAL_WARNING, false);
    onSave(name);
  });
}
