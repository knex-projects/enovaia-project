import assert from "node:assert/strict";
import { test } from "node:test";

import { waitStage } from "../../frontend/js/wait_stage.js";

test("the wait is normal up to 15 seconds", () => {
  assert.equal(waitStage(0), "normal");
  assert.equal(waitStage(14_999), "normal");
});

test("from 15 to 60 seconds the wait is long", () => {
  assert.equal(waitStage(15_000), "long");
  assert.equal(waitStage(59_999), "long");
});

test("at 60 seconds the screen gives up", () => {
  assert.equal(waitStage(60_000), "gave_up");
});
