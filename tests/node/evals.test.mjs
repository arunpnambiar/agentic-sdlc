import assert from "node:assert/strict";
import fs from "node:fs";
import { test } from "node:test";

import { grade, loadCases, prepare } from "../../scripts/behavior-evals.mjs";
import { lint } from "../../scripts/lint-skills.mjs";
import { run } from "../../scripts/routing-evals.mjs";

test("every skill passes the structure rules and no documentation link is broken", () => {
  assert.deepEqual(lint(), []);
});

test("routing: every example request finds its skill", () => {
  const result = run();
  assert.deepEqual(result.failures, []);
  assert.ok(result.rank1 >= 0.85, `rank-1 ${result.rank1}`);
});

// Without an agent, the untouched fixtures must fail at least one check, or the case proves nothing.
// "Keep behaviour" cases are the exception: they guard against damage, so the start state passes.
test("behaviour cases install their skill and can tell broken from fixed", (t) => {
  const guards = new Set(["simplify-keeps-behaviour", "protected-block"]);
  for (const testCase of loadCases()) {
    const dir = prepare(testCase);
    t.after(() => fs.rmSync(dir, { recursive: true, force: true }));
    const passed = grade(testCase, dir).every((r) => r.passed);
    assert.equal(passed, guards.has(testCase.name), testCase.name);
  }
});
