const PRECEDENTS = 5;

export function clone(templateId) {
  return document.querySelector(`#${templateId}`).content.firstElementChild.cloneNode(true);
}

export function paragraph(text, className = "") {
  const element = document.createElement("p");
  element.textContent = text;
  element.className = className;
  return element;
}

export function namedObfs(codes) {
  return codes.length > 1 ? `o par ${codes.join(" e ")}` : `a OBF ${codes[0]}`;
}

function fillVotes(element, votes) {
  const dots = element.querySelector(".vote-dots");
  dots.setAttribute("aria-label", `${votes} de ${PRECEDENTS} casos parecidos`);
  for (let position = 0; position < PRECEDENTS; position += 1) {
    const dot = document.createElement("span");
    dot.classList.toggle("cast", position < votes);
    dots.append(dot);
  }
  element.querySelector(".vote-count").textContent = `${votes} de ${PRECEDENTS}`;
  element.title =
    votes === 0
      ? `Não apareceu em nenhum dos ${PRECEDENTS} casos parecidos`
      : `Apareceu em ${votes} dos ${PRECEDENTS} casos parecidos`;
}

export function fillObf(element, { code, description, votes }) {
  element.querySelector(".code").textContent = code;
  element.querySelector(".description").textContent = description;
  if (Number.isInteger(votes)) fillVotes(element.querySelector(".votes"), votes);
  else element.querySelector(".votes").remove();
}

export function obfLine(item, partnerNote = "") {
  const line = clone("obf-line-template");
  fillObf(line, item);
  if (partnerNote) line.querySelector(".partner-note").textContent = partnerNote;
  else line.querySelector(".partner-note").remove();
  return line;
}
