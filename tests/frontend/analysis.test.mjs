import assert from "node:assert/strict";
import { test } from "node:test";

import {
  addFromCatalog,
  addSuggestion,
  addedGroups,
  catalogGroups,
  createAnalysis,
  finalCodes,
  indicatedBands,
  pendingSuggestions,
  removeAdded,
  removeIndicated,
  restoreIndicated,
  reviewSummary,
} from "../../frontend/js/analysis.js";

const CATALOG = [
  { code: "208", description: "Religar a unidade", partner: "209" },
  { code: "209", description: "Comprovar a religação", partner: "208" },
  { code: "617", description: "Suspender a cobrança", partner: "618" },
  { code: "618", description: "Informar a suspensão", partner: "617" },
  { code: "619", description: "Refaturar a conta", partner: "679" },
  { code: "679", description: "Enviar a fatura corrigida", partner: "619" },
  { code: "692", description: "Retirar o nome do cadastro", partner: null },
  { code: "701", description: "Trocar o medidor", partner: null },
];

function describe(code) {
  return CATALOG.find((entry) => entry.code === code).description;
}

function indication(code, band, votes) {
  return {
    code,
    description: describe(code),
    justification: `Justificativa da ${code}`,
    band,
    votes,
    excerpt: null,
    completed_pair: false,
  };
}

function toCheck(code, votes) {
  return { code, description: describe(code), votes };
}

function response(indications, suggestionsToCheck = []) {
  return {
    suggestion_id: 41,
    indications,
    suggestions_to_check: suggestionsToCheck,
    abstained: false,
    abstention_reason: null,
    base_version_id: 7,
    model: "modelo-inventado",
  };
}

function analysisOf(indications, suggestionsToCheck = []) {
  return createAnalysis(response(indications, suggestionsToCheck), CATALOG);
}

function codesByBand(analysis) {
  return indicatedBands(analysis).map(({ band, groups }) => [
    band,
    groups.map((group) => group.codes),
  ]);
}

test("lists the indicated OBFs by band, from low to high, skipping empty bands", () => {
  const analysis = analysisOf([
    indication("701", "high", 5),
    indication("692", "low", 1),
  ]);

  assert.deepEqual(codesByBand(analysis), [
    ["low", [["692"]]],
    ["high", [["701"]]],
  ]);
});

test("keeps the two codes of a pair together, in the lower band when they differ", () => {
  const analysis = analysisOf([
    indication("618", "medium", 2),
    indication("692", "medium", 3),
    indication("617", "high", 5),
  ]);

  assert.deepEqual(codesByBand(analysis), [["medium", [["617", "618"], ["692"]]]]);
});

function removedGroups(analysis) {
  return indicatedBands(analysis)
    .flatMap(({ groups }) => groups)
    .filter((group) => group.removed)
    .map((group) => group.codes);
}

test("removing one code of a pair strikes both and takes them out of the final list", () => {
  const indicated = analysisOf([
    indication("619", "low", 1),
    indication("679", "low", 0),
    indication("692", "medium", 3),
  ]);

  const analysis = removeIndicated(indicated, "679");

  assert.deepEqual(removedGroups(analysis), [["619", "679"]]);
  assert.deepEqual(finalCodes(analysis), ["692"]);
  assert.deepEqual(finalCodes(indicated), ["619", "679", "692"]);
});

test("undoing a removal brings the whole pair back", () => {
  const removed = removeIndicated(
    analysisOf([indication("619", "low", 1), indication("679", "low", 0)]),
    "619",
  );

  const analysis = restoreIndicated(removed, "679");

  assert.deepEqual(removedGroups(analysis), []);
  assert.deepEqual(finalCodes(analysis), ["619", "679"]);
});

test("offers each suggestion to check with its pair partner, even when the partner has no votes", () => {
  const analysis = analysisOf([], [toCheck("209", 4), toCheck("692", 3)]);

  assert.deepEqual(pendingSuggestions(analysis), [
    {
      codes: ["208", "209"],
      items: [
        { code: "208", description: "Religar a unidade", votes: null },
        { code: "209", description: "Comprovar a religação", votes: 4 },
      ],
    },
    {
      codes: ["692"],
      items: [{ code: "692", description: "Retirar o nome do cadastro", votes: 3 }],
    },
  ]);
});

test("adding a suggestion moves its whole pair to the OBFs added by the analyst", () => {
  const suggested = analysisOf([indication("692", "medium", 3)], [toCheck("209", 4)]);

  const analysis = addSuggestion(suggested, "209");

  assert.deepEqual(addedGroups(analysis), [
    {
      codes: ["208", "209"],
      origin: "suggestion",
      items: [
        { code: "208", description: "Religar a unidade" },
        { code: "209", description: "Comprovar a religação" },
      ],
    },
  ]);
  assert.deepEqual(pendingSuggestions(analysis), []);
  assert.deepEqual(finalCodes(analysis), ["208", "209", "692"]);
});

test("adding from the catalog brings the pair whole and skips what is already listed", () => {
  const indicated = analysisOf([indication("692", "medium", 3)], [toCheck("209", 4)]);

  const analysis = addFromCatalog(indicated, ["617", "692", "701"]);

  assert.deepEqual(
    addedGroups(analysis).map((group) => [group.codes, group.origin]),
    [
      [["617", "618"], "catalog"],
      [["701"], "catalog"],
    ],
  );
  assert.deepEqual(finalCodes(analysis), ["617", "618", "692", "701"]);
});

test("removing an added pair drops both codes and offers the suggestion again", () => {
  const added = addSuggestion(analysisOf([], [toCheck("209", 4)]), "209");

  const analysis = removeAdded(added, "208");

  assert.deepEqual(addedGroups(analysis), []);
  assert.deepEqual(finalCodes(analysis), []);
  assert.deepEqual(
    pendingSuggestions(analysis).map((group) => group.codes),
    [["208", "209"]],
  );
});

test("shows the catalog by pair, locking what is listed or removed and flagging suggestions", () => {
  const indicated = analysisOf(
    [indication("619", "low", 1), indication("679", "low", 0), indication("692", "medium", 3)],
    [toCheck("209", 4)],
  );
  const analysis = addFromCatalog(removeIndicated(indicated, "619"), ["701"]);

  assert.deepEqual(
    catalogGroups(analysis, "").map((group) => [group.codes, group.status, group.suggested]),
    [
      [["208", "209"], "available", true],
      [["617", "618"], "available", false],
      [["619", "679"], "removed", false],
      [["692"], "listed", false],
      [["701"], "listed", false],
    ],
  );
});

test("searches the catalog by code or description, ignoring case and accents", () => {
  const analysis = analysisOf([]);
  const found = (query) => catalogGroups(analysis, query).map((group) => group.codes);

  assert.deepEqual(found("70"), [["701"]]);
  assert.deepEqual(found("  RELIGACAO "), [["208", "209"]]);
  assert.deepEqual(found("medidor de água"), []);
});

test("summarizes the review as kept, removed and added codes", () => {
  const indicated = analysisOf(
    [indication("619", "low", 1), indication("679", "low", 0), indication("692", "medium", 3)],
    [toCheck("209", 4)],
  );

  const analysis = addSuggestion(removeIndicated(indicated, "619"), "209");

  assert.deepEqual(reviewSummary(analysis), {
    kept: ["692"],
    removed: ["619", "679"],
    added: ["208", "209"],
  });
});

test("an abstention carries its reason and starts with nothing to send", () => {
  const abstention = {
    ...response([]),
    abstained: true,
    abstention_reason: "O texto não traz determinação à ré.",
  };

  const analysis = createAnalysis(abstention, CATALOG);

  assert.equal(analysis.abstained, true);
  assert.equal(analysis.abstentionReason, "O texto não traz determinação à ré.");
  assert.equal(analysis.suggestionId, 41);
  assert.equal(analysis.baseVersionId, 7);
  assert.deepEqual(indicatedBands(analysis), []);
  assert.deepEqual(finalCodes(analysis), []);
});
