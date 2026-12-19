const WHITESPACE = /\s/;

function compact(text) {
  const positions = [];
  let letters = "";
  for (let index = 0; index < text.length; index += 1) {
    if (WHITESPACE.test(text[index])) continue;
    const lowered = text[index].toLowerCase();
    letters += lowered;
    for (let unit = 0; unit < lowered.length; unit += 1) positions.push(index);
  }
  return { letters, positions };
}

export function locateExcerpt(ruling, excerpt) {
  const text = compact(ruling);
  const wanted = compact(excerpt ?? "").letters;
  const found = wanted ? text.letters.indexOf(wanted) : -1;
  if (found < 0) return null;
  return {
    start: text.positions[found],
    end: text.positions[found + wanted.length - 1] + 1,
  };
}

export function markedSegments(ruling, marks) {
  const edges = new Set([0, ruling.length]);
  for (const mark of marks) edges.add(mark.start).add(mark.end);
  const cuts = [...edges].sort((left, right) => left - right);
  const segments = [];
  for (let index = 0; index < cuts.length - 1; index += 1) {
    const [start, end] = [cuts[index], cuts[index + 1]];
    const covering = marks.filter((mark) => mark.start <= start && end <= mark.end);
    segments.push({
      text: ruling.slice(start, end),
      codes: covering.map((mark) => mark.code),
      closing: covering.filter((mark) => mark.end === end).map((mark) => mark.code),
    });
  }
  return segments;
}
