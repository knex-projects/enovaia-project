import { markedSegments } from "./excerpt.js";

const BAND_NAMES = { low: "baixa", medium: "média", high: "alta" };

const text = document.querySelector("#ruling-text");
const lawsuitLabel = document.querySelector("#result-lawsuit");
const hint = document.querySelector("#ruling-hint");

function link(className, code, label) {
  const anchor = document.createElement("a");
  anchor.className = className;
  anchor.href = `#obf-${code}`;
  anchor.textContent = label;
  return anchor;
}

function excerpt(segment, selectedCode) {
  const anchor = link("excerpt", segment.codes[0], segment.text);
  anchor.dataset.codes = segment.codes.join(" ");
  anchor.classList.toggle("selected", segment.codes.includes(selectedCode));
  return anchor;
}

function chip(code, band, selectedCode) {
  const anchor = link("code-chip", code, code);
  anchor.dataset.codes = code;
  anchor.setAttribute("aria-label", `OBF ${code}, ${BAND_NAMES[band]} confiança`);
  anchor.classList.toggle("selected", code === selectedCode);
  return anchor;
}

export function showLawsuit(lawsuit) {
  lawsuitLabel.textContent = lawsuit;
}

export function renderRuling(ruling, marks, bandOf, selectedCode) {
  const nodes = markedSegments(ruling, marks).flatMap((segment) => {
    if (segment.codes.length === 0) return [segment.text];
    const chips = document.createElement("span");
    chips.className = "code-chips";
    chips.append(...segment.closing.map((code) => chip(code, bandOf[code], selectedCode)));
    return [excerpt(segment, selectedCode), chips];
  });
  text.replaceChildren(...nodes);
  hint.hidden = marks.length === 0;
}
