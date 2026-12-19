import { addedGroups, indicatedBands, pendingSuggestions, reviewSummary } from "./analysis.js";
import { clone, fillObf, namedObfs, obfLine } from "./dom.js";

const ORIGIN_NAMES = { suggestion: "veio das sugestões", catalog: "do catálogo" };

const count = document.querySelector("#result-count");
const extra = document.querySelector("#result-extra");
const notice = document.querySelector("#no-indication");
const noticeReason = document.querySelector("#no-indication-reason");
const added = document.querySelector("#added");
const toCheck = document.querySelector("#to-check");
const toCheckGroups = document.querySelector("#to-check-groups");

function plural(amount, one, many) {
  return amount === 1 ? `1 ${one}` : `${amount} ${many}`;
}

function heading(analysis) {
  if (analysis.abstained) return "A IA se absteve";
  if (analysis.indications.length === 0) return "Nenhuma OBF indicada";
  return plural(analysis.indications.length, "OBF indicada", "OBFs indicadas");
}

function changes(analysis) {
  const summary = reviewSummary(analysis);
  const parts = [];
  if (summary.removed.length) {
    parts.push(plural(summary.removed.length, "removida", "removidas"));
  }
  if (summary.added.length) {
    parts.push(`+ ${plural(summary.added.length, "acrescentada", "acrescentadas")}`);
  }
  return parts.join(" · ");
}

function capitalized(text) {
  return text[0].toUpperCase() + text.slice(1);
}

function divided(elements) {
  return elements.flatMap((element, position) => {
    if (position === 0) return [element];
    const divider = document.createElement("div");
    divider.className = "divider";
    return [divider, element];
  });
}

function act(button, action, code, label) {
  button.dataset.action = action;
  button.dataset.code = code;
  button.setAttribute("aria-label", label);
  if (button.classList.contains("icon-button")) button.title = label;
}

function obfRow(item, group, view) {
  const row = clone("obf-row-template");
  const open = view.selectedCode === item.code;
  const summary = row.querySelector(".obf-summary");
  row.id = `obf-${item.code}`;
  row.dataset.codes = item.code;
  row.classList.toggle("open", open);
  fillObf(row, item);
  summary.dataset.action = "pick";
  summary.dataset.code = item.code;
  summary.setAttribute("aria-expanded", String(open));
  row.querySelector(".obf-detail").hidden = !open;
  row.querySelector(".justification-source").textContent = item.completed_pair
    ? "Acrescentada pela conferência:"
    : "Justificativa da IA:";
  row.querySelector(".justification-text").textContent = item.justification;
  const partner = group.codes.find((code) => code !== item.code);
  if (partner) row.querySelector(".pair-note").textContent = `Forma par com a ${partner}.`;
  else row.querySelector(".pair-note").remove();
  if (view.locatedCodes.includes(item.code)) row.querySelector(".excerpt-note").remove();
  act(row.querySelector(".remove"), "remove", item.code, `Remover ${namedObfs(group.codes)}`);
  return row;
}

function entry(group, note) {
  const element = clone("obf-entry-template");
  element.querySelector(".obf-entry-lines").append(
    ...group.items.map(({ code, description }) => obfLine({ code, description })),
  );
  element.querySelector(".obf-entry-note").textContent = note;
  return element;
}

function removedEntry(group) {
  const element = entry(group, "Removida por você");
  element.classList.add("removed");
  element.querySelector(".remove").remove();
  act(
    element.querySelector(".undo"),
    "restore",
    group.codes[0],
    `Desfazer a remoção d${namedObfs(group.codes)}`,
  );
  return element;
}

function addedEntry(group) {
  const origin = ORIGIN_NAMES[group.origin];
  const note = group.codes.length > 1 ? `Par · ${origin}` : capitalized(origin);
  const element = entry(group, note);
  element.querySelector(".undo").remove();
  act(
    element.querySelector(".remove"),
    "remove-added",
    group.codes[0],
    `Remover ${namedObfs(group.codes)}`,
  );
  return element;
}

function indicatedElements(group, view) {
  if (group.removed) return [removedEntry(group)];
  return group.items.map((item) => obfRow(item, group, view));
}

function renderBands(analysis, view) {
  const bands = indicatedBands(analysis);
  for (const section of document.querySelectorAll(".band[data-band]")) {
    const found = bands.find(({ band }) => band === section.dataset.band);
    const groups = found ? found.groups : [];
    section.hidden = groups.length === 0;
    section
      .querySelector(".band-card")
      .replaceChildren(...divided(groups.flatMap((group) => indicatedElements(group, view))));
  }
}

function suggestionGroup(group) {
  const element = clone("to-check-template");
  const partnerNote = (item) =>
    Number.isInteger(item.votes)
      ? ""
      : `par da ${group.codes.find((code) => code !== item.code)}`;
  element
    .querySelector(".to-check-lines")
    .append(...group.items.map((item) => obfLine(item, partnerNote(item))));
  const button = element.querySelector(".add");
  button.dataset.action = "add-suggestion";
  button.dataset.code = group.codes[0];
  button.querySelector(".add-label").textContent =
    group.codes.length > 1 ? "Acrescentar par" : "Acrescentar";
  button.setAttribute("aria-label", `Acrescentar ${namedObfs(group.codes)}`);
  return element;
}

export function renderObfList(analysis, view) {
  count.textContent = heading(analysis);
  extra.textContent = changes(analysis);
  notice.hidden = analysis.indications.length > 0;
  noticeReason.textContent = analysis.abstained ? (analysis.abstentionReason ?? "") : "";
  renderBands(analysis, view);
  const addedByAnalyst = addedGroups(analysis);
  added.hidden = addedByAnalyst.length === 0;
  added.querySelector(".band-card").replaceChildren(...divided(addedByAnalyst.map(addedEntry)));
  const suggestions = pendingSuggestions(analysis);
  toCheck.hidden = suggestions.length === 0;
  toCheckGroups.replaceChildren(...suggestions.map(suggestionGroup));
}
