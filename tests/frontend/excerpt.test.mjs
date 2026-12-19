import assert from "node:assert/strict";
import { test } from "node:test";

import { locateExcerpt, markedSegments } from "../../frontend/js/excerpt.js";

const RULING = "Ante o exposto, DETERMINO que a ré religue a energia\nda unidade em 24 horas, sob pena de multa.";

test("locates an excerpt written exactly as in the ruling", () => {
  const range = locateExcerpt(RULING, "religue a energia");

  assert.equal(RULING.slice(range.start, range.end), "religue a energia");
});

test("ignores letter case and spacing when locating an excerpt", () => {
  const range = locateExcerpt(RULING, "determino que a ré  religue a energia da unidade");

  assert.equal(
    RULING.slice(range.start, range.end),
    "DETERMINO que a ré religue a energia\nda unidade",
  );
});

test("finds nothing when the excerpt is absent, empty or missing", () => {
  assert.equal(locateExcerpt(RULING, "troque o medidor"), null);
  assert.equal(locateExcerpt(RULING, "   "), null);
  assert.equal(locateExcerpt(RULING, null), null);
});

test("splits the ruling into plain and marked segments, naming the code that ends in each", () => {
  const segments = markedSegments("Religue a energia hoje.", [{ code: "208", start: 0, end: 17 }]);

  assert.deepEqual(segments, [
    { text: "Religue a energia", codes: ["208"], closing: ["208"] },
    { text: " hoje.", codes: [], closing: [] },
  ]);
});

test("keeps the ruling as one plain segment when nothing is marked", () => {
  assert.deepEqual(markedSegments("Intime-se.", []), [
    { text: "Intime-se.", codes: [], closing: [] },
  ]);
});

test("marks a shared excerpt once, with both codes", () => {
  const marks = [
    { code: "617", start: 0, end: 7 },
    { code: "618", start: 0, end: 7 },
  ];

  assert.deepEqual(markedSegments("Religue", marks), [
    { text: "Religue", codes: ["617", "618"], closing: ["617", "618"] },
  ]);
});

test("cuts overlapping excerpts where one of them starts or ends", () => {
  const marks = [
    { code: "208", start: 0, end: 10 },
    { code: "692", start: 6, end: 14 },
  ];

  assert.deepEqual(markedSegments("abcdefghijklmnop", marks), [
    { text: "abcdef", codes: ["208"], closing: [] },
    { text: "ghij", codes: ["208", "692"], closing: ["208"] },
    { text: "klmn", codes: ["692"], closing: ["692"] },
    { text: "op", codes: [], closing: [] },
  ]);
});
