export const BANDS = ["low", "medium", "high"];

export function createAnalysis(response, catalog) {
  return {
    suggestionId: response.suggestion_id,
    baseVersionId: response.base_version_id,
    abstained: response.abstained,
    abstentionReason: response.abstention_reason,
    catalog,
    indications: response.indications,
    suggestions: response.suggestions_to_check,
    removed: [],
    added: [],
  };
}

function pairOf(analysis, code) {
  return analysis.catalog
    .filter((entry) => entry.code === code || entry.partner === code)
    .map((entry) => entry.code);
}

function firstOfEachPair(analysis, items) {
  return items.filter(
    (item, position) =>
      !items
        .slice(0, position)
        .some((earlier) => pairOf(analysis, item.code).includes(earlier.code)),
  );
}

function described(analysis, codes) {
  return codes.map((code) => ({
    code,
    description: analysis.catalog.find((entry) => entry.code === code).description,
  }));
}

function lowestBand(items) {
  return BANDS.find((band) => items.some((item) => item.band === band));
}

function indicatedGroups(analysis) {
  return firstOfEachPair(analysis, analysis.indications).map((first) => {
    const items = pairOf(analysis, first.code)
      .map((code) => analysis.indications.find((item) => item.code === code))
      .filter(Boolean);
    const codes = items.map((item) => item.code);
    return {
      codes,
      band: lowestBand(items),
      removed: analysis.removed.includes(codes[0]),
      items,
    };
  });
}

export function indicatedBands(analysis) {
  const groups = indicatedGroups(analysis);
  return BANDS.map((band) => ({
    band,
    groups: groups.filter((group) => group.band === band),
  })).filter(({ groups: inBand }) => inBand.length > 0);
}

function isAdded(analysis, code) {
  return analysis.added.some((entry) => entry.code === code);
}

function isListed(analysis, code) {
  return isAdded(analysis, code) || analysis.indications.some((item) => item.code === code);
}

function votesToCheck(analysis, code) {
  const suggestion = analysis.suggestions.find((item) => item.code === code);
  return suggestion ? suggestion.votes : null;
}

export function pendingSuggestions(analysis) {
  const pending = analysis.suggestions.filter((item) => !isAdded(analysis, item.code));
  return firstOfEachPair(analysis, pending).map((first) => {
    const codes = pairOf(analysis, first.code);
    return {
      codes,
      items: described(analysis, codes).map((item) => ({
        ...item,
        votes: votesToCheck(analysis, item.code),
      })),
    };
  });
}

export function addedGroups(analysis) {
  return firstOfEachPair(analysis, analysis.added).map((first) => {
    const codes = pairOf(analysis, first.code);
    return { codes, origin: first.origin, items: described(analysis, codes) };
  });
}

function catalogStatus(analysis, code) {
  if (analysis.removed.includes(code)) return "removed";
  return isListed(analysis, code) ? "listed" : "available";
}

function searchable(text) {
  return text
    .normalize("NFD")
    .replace(/\p{Diacritic}/gu, "")
    .toLowerCase()
    .trim();
}

function matches(group, query) {
  const wanted = searchable(query);
  return group.items.some((item) =>
    searchable(`${item.code} ${item.description}`).includes(wanted),
  );
}

export function catalogGroups(analysis, query) {
  const pending = pendingSuggestions(analysis).flatMap((group) => group.codes);
  const groups = firstOfEachPair(analysis, analysis.catalog).map((first) => {
    const codes = pairOf(analysis, first.code);
    return {
      codes,
      status: catalogStatus(analysis, first.code),
      suggested: pending.includes(first.code),
      items: described(analysis, codes),
    };
  });
  return groups.filter((group) => matches(group, query));
}

export function reviewSummary(analysis) {
  const indicated = analysis.indications.map((item) => item.code).sort();
  return {
    kept: indicated.filter((code) => !analysis.removed.includes(code)),
    removed: indicated.filter((code) => analysis.removed.includes(code)),
    added: analysis.added.map((entry) => entry.code).sort(),
  };
}

export function finalCodes(analysis) {
  const { kept, added } = reviewSummary(analysis);
  return [...kept, ...added].sort();
}

export function removeIndicated(analysis, code) {
  return { ...analysis, removed: [...analysis.removed, ...pairOf(analysis, code)] };
}

export function restoreIndicated(analysis, code) {
  const restored = pairOf(analysis, code);
  return { ...analysis, removed: analysis.removed.filter((kept) => !restored.includes(kept)) };
}

function add(analysis, codes, origin) {
  const entering = analysis.catalog
    .map((entry) => entry.code)
    .filter((code) => codes.some((chosen) => pairOf(analysis, chosen).includes(code)))
    .filter((code) => !isListed(analysis, code));
  return {
    ...analysis,
    added: [...analysis.added, ...entering.map((code) => ({ code, origin }))],
  };
}

export function addSuggestion(analysis, code) {
  return add(analysis, [code], "suggestion");
}

export function addFromCatalog(analysis, codes) {
  return add(analysis, codes, "catalog");
}

export function removeAdded(analysis, code) {
  const leaving = pairOf(analysis, code);
  return { ...analysis, added: analysis.added.filter((entry) => !leaving.includes(entry.code)) };
}
