import { catalogGroups } from "./analysis.js";
import { clone, obfLine, paragraph } from "./dom.js";

const LOCKED_NOTES = { listed: "Já está na lista", removed: "Removida por você" };

const dialog = document.querySelector("#catalog-dialog");
const search = document.querySelector("#catalog-search");
const options = document.querySelector("#catalog-options");
const count = document.querySelector("#catalog-count");
const confirm = document.querySelector("#catalog-confirm");

function note(group) {
  if (group.status !== "available") return LOCKED_NOTES[group.status];
  const parts = [];
  if (group.codes.length > 1) parts.push("Par");
  if (group.suggested) parts.push(parts.length ? "sugestão a conferir" : "Sugestão a conferir");
  return parts.join(" · ");
}

function option(group, chosen) {
  const element = clone("catalog-option-template");
  const locked = group.status !== "available";
  element.dataset.code = group.codes[0];
  element.setAttribute("aria-disabled", String(locked));
  element.setAttribute("aria-pressed", String(!locked && chosen.has(group.codes[0])));
  element
    .querySelector(".obf-entry-lines")
    .append(...group.items.map(({ code, description }) => obfLine({ code, description })));
  element.querySelector(".catalog-note").textContent = note(group);
  return element;
}

function countLabel(amount) {
  if (amount === 0) return "Nenhuma OBF selecionada";
  return amount === 1 ? "1 OBF selecionada" : `${amount} OBFs selecionadas`;
}

function render(analysis, chosen) {
  const groups = catalogGroups(analysis, search.value);
  const found = groups.map((group) => option(group, chosen));
  options.replaceChildren(
    ...(found.length ? found : [paragraph("Nenhuma OBF encontrada.", "catalog-empty")]),
  );
  const chosenCodes = catalogGroups(analysis, "")
    .filter((group) => chosen.has(group.codes[0]))
    .flatMap((group) => group.codes);
  count.textContent = countLabel(chosenCodes.length);
  confirm.setAttribute("aria-disabled", String(chosenCodes.length === 0));
}

function toggle(chosen, code) {
  if (chosen.has(code)) chosen.delete(code);
  else chosen.add(code);
}

export function chooseFromCatalog(analysis) {
  const chosen = new Set();
  const session = new AbortController();
  const listen = { signal: session.signal };
  search.value = "";
  render(analysis, chosen);
  search.addEventListener("input", () => render(analysis, chosen), listen);
  options.addEventListener(
    "click",
    (event) => {
      const picked = event.target.closest(".catalog-option");
      if (!picked || picked.getAttribute("aria-disabled") === "true") return;
      toggle(chosen, picked.dataset.code);
      render(analysis, chosen);
      options.querySelector(`[data-code="${picked.dataset.code}"]`).focus();
    },
    listen,
  );
  dialog.addEventListener(
    "click",
    (event) => {
      if (event.target.closest("[data-close]")) dialog.close("cancelled");
    },
    listen,
  );
  confirm.addEventListener(
    "click",
    () => {
      if (chosen.size > 0) dialog.close("confirmed");
    },
    listen,
  );
  dialog.returnValue = "cancelled";
  return new Promise((resolve) => {
    dialog.addEventListener(
      "close",
      () => {
        session.abort();
        resolve(dialog.returnValue === "confirmed" ? [...chosen] : []);
      },
      { once: true },
    );
    dialog.showModal();
    search.focus();
  });
}
