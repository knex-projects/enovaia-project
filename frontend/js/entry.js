const form = document.querySelector("#entry-form");
const ruling = document.querySelector("#ruling");
const lawsuit = document.querySelector("#lawsuit");
const lawsuitField = document.querySelector("#lawsuit-field");
const openLawsuit = document.querySelector("#open-lawsuit");
const paste = document.querySelector("#paste");
const message = document.querySelector("#entry-message");

function showLawsuitField() {
  openLawsuit.hidden = true;
  lawsuitField.hidden = false;
  lawsuit.focus();
}

function refuse(text, field) {
  message.textContent = text;
  field.focus();
}

async function pasteFromClipboard() {
  try {
    ruling.value = await navigator.clipboard.readText();
    message.textContent = "";
    ruling.focus();
  } catch {
    refuse("Não consegui ler a área de transferência. Cole com Ctrl+V.", ruling);
  }
}

export function setUpEntry(onSubmit) {
  paste.hidden = !navigator.clipboard?.readText;
  paste.addEventListener("click", pasteFromClipboard);
  openLawsuit.addEventListener("click", showLawsuitField);
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    if (!ruling.value.trim()) return refuse("Cole o texto do dispositivo.", ruling);
    if (!lawsuit.value.trim()) {
      showLawsuitField();
      return refuse("Informe o número do processo.", lawsuit);
    }
    message.textContent = "";
    return onSubmit({ ruling: ruling.value, lawsuit: lawsuit.value.trim() });
  });
}

export function clearEntry() {
  form.reset();
  message.textContent = "";
  openLawsuit.hidden = false;
  lawsuitField.hidden = true;
}

export function focusEntry() {
  ruling.focus();
}
