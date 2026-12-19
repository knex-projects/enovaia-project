import {
  addFromCatalog,
  addSuggestion,
  createAnalysis,
  finalCodes,
  indicatedBands,
  removeAdded,
  removeIndicated,
  restoreIndicated,
  reviewSummary,
} from "./analysis.js";
import { saveReview } from "./api.js";
import { chooseFromCatalog } from "./catalog_dialog.js";
import { confirmWith } from "./confirm_dialog.js";
import { paragraph } from "./dom.js";
import { locateExcerpt } from "./excerpt.js";
import { renderObfList } from "./obf_list.js";
import { renderRuling, showLawsuit } from "./ruling_panel.js";
import {
  rememberReviewer,
  resetSaveBar,
  setSaving,
  setUpSaveBar,
  showSaveFailure,
  showSaved,
} from "./save_bar.js";

const SAVED_OUTCOMES = {
  accepted: "Registrada como aceite: a indicação da IA foi mantida.",
  corrected: "Registrada como correção.",
};
const SAVE_FAILURES = {
  already_reviewed: "Esta análise já foi salva antes e não pode ser alterada.",
  failed: "Não foi possível salvar a análise. Tente de novo.",
};
const CHANGES = {
  remove: removeIndicated,
  restore: restoreIndicated,
  "remove-added": removeAdded,
  "add-suggestion": addSuggestion,
};
const FOCUS_AFTER = { remove: "restore", restore: "pick" };

const screen = document.querySelector("#result");
const list = document.querySelector("#obf-list");
const rulingText = document.querySelector("#ruling-text");
const openCatalog = document.querySelector("#open-catalog");

function fact(name, value) {
  const row = document.createElement("div");
  row.className = "fact";
  const label = document.createElement("span");
  label.className = "fact-name";
  label.textContent = name;
  const content = document.createElement("span");
  content.className = "fact-value";
  content.textContent = value;
  row.append(label, content);
  return row;
}

function saveSummary(analysis, lawsuit, reviewer) {
  const summary = reviewSummary(analysis);
  const groups = [
    ["Mantidas da IA", summary.kept],
    ["Removidas", summary.removed],
    ["Acrescentadas por você", summary.added],
  ].filter(([, codes]) => codes.length > 0);
  const facts = groups.map(([name, codes]) => fact(`${name} (${codes.length})`, codes.join(", ")));
  if (finalCodes(analysis).length === 0) {
    facts.push(paragraph("A análise será salva sem nenhuma OBF."));
  }
  return [
    fact("Processo", lawsuit),
    fact("Seu nome", reviewer),
    ...facts,
    paragraph("Depois de salvar, não dá para alterar.", "warning"),
  ];
}

function conflictSummary(cases) {
  return [
    paragraph("A base já tem este mesmo dispositivo com outras OBFs:"),
    ...cases.map((conflict) =>
      fact(`Processo ${conflict.lawsuit}`, conflict.obfs.join(", ") || "sem OBFs"),
    ),
    paragraph("Se continuar, o caso da base é substituído pelo desta análise.", "warning"),
  ];
}

function locatedMarks(ruling, indications) {
  return indications.flatMap((item) => {
    const range = locateExcerpt(ruling, item.excerpt);
    return range ? [{ code: item.code, ...range }] : [];
  });
}

function codesOf(element) {
  return element.dataset.codes.split(" ");
}

export function createResultScreen() {
  let opened = null;

  function bandOf() {
    const bands = {};
    for (const { band, groups } of indicatedBands(opened.analysis)) {
      for (const code of groups.flatMap((group) => group.codes)) bands[code] = band;
    }
    return bands;
  }

  function render(focus) {
    const { analysis, ruling, marks, selectedCode } = opened;
    const shown = marks.filter((mark) => !analysis.removed.includes(mark.code));
    renderRuling(ruling, shown, bandOf(), selectedCode);
    renderObfList(analysis, { selectedCode, locatedCodes: marks.map((mark) => mark.code) });
    if (!focus) return;
    const target = list.querySelector(`[data-action="${focus.action}"][data-code="${focus.code}"]`);
    if (!target) return;
    target.scrollIntoView({ block: "nearest" });
    target.focus();
  }

  function pick(code, toggling) {
    opened.selectedCode = toggling && opened.selectedCode === code ? null : code;
    render({ action: "pick", code });
  }

  function change(action, code) {
    opened.analysis = CHANGES[action](opened.analysis, code);
    if (opened.analysis.removed.includes(opened.selectedCode)) opened.selectedCode = null;
    render({ action: FOCUS_AFTER[action] ?? action, code });
  }

  function highlight(codes) {
    for (const element of screen.querySelectorAll(".obf-row, .excerpt")) {
      element.classList.toggle(
        "hot",
        codesOf(element).some((code) => codes.includes(code)),
      );
    }
  }

  async function send(reviewer, supersedesCaseId) {
    setSaving(true);
    const result = await saveReview({
      suggestionId: opened.analysis.suggestionId,
      obfs: finalCodes(opened.analysis),
      reviewer,
      supersedesCaseId,
    });
    setSaving(false);
    if (result.status === "saved") {
      opened.saved = true;
      screen.classList.add("saved");
      rememberReviewer(reviewer);
      showSaved(`Análise salva por ${reviewer}. ${SAVED_OUTCOMES[result.outcome]}`);
      return;
    }
    if (result.status !== "conflict") {
      showSaveFailure(SAVE_FAILURES[result.status]);
      return;
    }
    const replacing = await confirmWith({
      heading: "Este dispositivo já está na base",
      content: conflictSummary(result.cases),
      acceptLabel: "Substituir e salvar",
      cancelLabel: "Voltar",
    });
    if (replacing) await send(reviewer, result.cases[0].case_id);
  }

  async function save(reviewer) {
    const confirmed = await confirmWith({
      heading: "Salvar a análise?",
      content: saveSummary(opened.analysis, opened.lawsuit, reviewer),
      acceptLabel: "Salvar análise",
      cancelLabel: "Voltar",
    });
    if (confirmed) await send(reviewer, null);
  }

  list.addEventListener("click", (event) => {
    const button = event.target.closest("[data-action]");
    if (!button) return;
    if (button.dataset.action === "pick") pick(button.dataset.code, true);
    else change(button.dataset.action, button.dataset.code);
  });
  rulingText.addEventListener("click", (event) => {
    const link = event.target.closest("a");
    if (!link) return;
    event.preventDefault();
    pick(codesOf(link)[0], link.classList.contains("code-chip"));
  });
  screen.addEventListener("pointerover", (event) => {
    const source = event.target.closest(".obf-row, .excerpt, .code-chip");
    highlight(source ? codesOf(source) : []);
  });
  screen.addEventListener("pointerleave", () => highlight([]));
  openCatalog.addEventListener("click", async () => {
    const codes = await chooseFromCatalog(opened.analysis);
    opened.analysis = addFromCatalog(opened.analysis, codes);
    render(null);
    openCatalog.focus();
  });
  setUpSaveBar(save);

  return {
    open({ ruling, lawsuit, response, catalog }) {
      opened = {
        ruling,
        lawsuit,
        analysis: createAnalysis(response, catalog),
        marks: locatedMarks(ruling, response.indications),
        selectedCode: null,
        saved: false,
      };
      screen.classList.remove("saved");
      showLawsuit(lawsuit);
      resetSaveBar();
      render(null);
    },
    hasUnsavedAnalysis() {
      return opened !== null && !opened.saved;
    },
    close() {
      opened = null;
    },
    baseVersion() {
      return opened.analysis.baseVersionId;
    },
  };
}
