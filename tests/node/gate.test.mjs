import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { test } from "node:test";

import { jobTemplate, main } from "../../install/gate.mjs";

const PACKAGE = { name: "shop", type: "module", scripts: { test: "node --test" } };
const SOURCE = "export const total = (items) => items.reduce((sum, i) => sum + i, 0);\n";
const TEST = [
  'import assert from "node:assert/strict";',
  'import { test } from "node:test";',
  'import { total } from "../src/total.js";',
  'test("adds every item", () => assert.equal(total([1, 2]), 3));',
  "",
].join("\n");

function write(dir, rel, content) {
  const file = path.join(dir, rel);
  fs.mkdirSync(path.dirname(file), { recursive: true });
  fs.writeFileSync(file, typeof content === "string" ? content : `${JSON.stringify(content, null, 2)}\n`);
}

const git = (dir, ...args) =>
  execFileSync("git", ["-C", dir, "-c", "user.name=t", "-c", "user.email=t@t", ...args], { stdio: "pipe" });

const job = (extra = {}) => ({
  ...jobTemplate("totals"),
  title: "Add up a basket",
  criteria: [{ id: "AC-1", text: "Every item is added", tests: [{ file: "test/total.test.js", name: "adds every item" }] }],
  review: { mode: "separate-context", reviewers: ["sdlc-reviewer"] },
  ...extra,
});

// A repository on a work branch that passes the gate; each test then breaks one thing.
function project(t, base = {}) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "gate-"));
  t.after(() => fs.rmSync(dir, { recursive: true, force: true }));
  git(dir, "init", "-q", "-b", "main");
  write(dir, "package.json", PACKAGE);
  for (const [rel, content] of Object.entries(base)) write(dir, rel, content);
  git(dir, "add", "-A");
  git(dir, "commit", "-q", "-m", "base");
  git(dir, "checkout", "-q", "-b", "work");
  write(dir, "src/total.js", SOURCE);
  write(dir, "test/total.test.js", TEST);
  write(dir, "tasks/plan.md", "Status: approved\n\nAdd src/total.js and test/total.test.js.\n");
  write(dir, "tasks/jobs/totals.json", job());
  return dir;
}

function gate(dir, ...argv) {
  const lines = [];
  const code = main(argv, { cwd: dir, log: (line) => lines.push(line) });
  return { code, output: lines.join("\n") };
}

const fails = (dir, pattern) => {
  const { code, output } = gate(dir, "check");
  assert.equal(code, 1, output);
  assert.match(output, pattern);
};

const passes = (dir) => {
  const { code, output } = gate(dir, "check");
  assert.equal(code, 0, output);
  return output;
};

test("a planned, tested, reviewed change passes and writes a review pack", (t) => {
  const dir = project(t);
  passes(dir);
  const pack = fs.readFileSync(path.join(dir, "tasks/jobs/totals.review.md"), "utf8");
  assert.match(pack, /Gate: passed/);
  assert.match(pack, /AC-1 \| Every item is added \| test\/total\.test\.js: adds every item/);
  assert.match(pack, /PASS test: `npm test`/);
});

test("committed work is checked against the base branch", (t) => {
  const dir = project(t);
  git(dir, "add", "-A");
  git(dir, "commit", "-q", "-m", "work");
  passes(dir);
});

test("the plan must be approved and written for this change", (t) => {
  const dir = project(t);
  write(dir, "tasks/plan.md", "Status: draft\n");
  fails(dir, /does not say "Status: approved"/);
  write(dir, "tasks/plan.md", "Status: draft\n\nStatus: approved is set by the reviewer.\n");
  fails(dir, /does not say "Status: approved"/);
  const old = project(t, { "tasks/plan.md": "Status: approved\n" });
  write(old, "tasks/plan.md", "Status: approved\n");
  fails(old, /was not written or updated/);
});

test("a criterion needs a test that exists", (t) => {
  const dir = project(t);
  write(dir, "tasks/jobs/totals.json", job({ criteria: [{ id: "AC-1", text: "x", tests: [{ file: "test/total.test.js", name: "rejects negatives" }] }] }));
  fails(dir, /no test named 'rejects negatives'/);
});

test("a failing test or no test command fails the gate", (t) => {
  const dir = project(t);
  write(dir, "src/total.js", "export const total = () => 0;\n");
  fails(dir, /FAIL build-and-test\s+test: npm test/);
  const bare = project(t);
  write(bare, "package.json", { name: "shop", type: "module" });
  fails(bare, /no test script/);
});

test("skipped, deleted and weakened tests fail unless a person waived them", (t) => {
  const dir = project(t);
  write(dir, "test/total.test.js", `${TEST}fit("adds one item", () => {});\n`);
  fails(dir, /test skipped or narrowed/);
  write(dir, "test/total.test.js", `${TEST}test.skip("adds every item twice", () => {});\n`);
  fails(dir, /test skipped or narrowed/);
  write(dir, "tasks/jobs/totals.json", job({ waivers: [{ check: "test-integrity", file: "test/total.test.js", reason: "flaky", by: "lead" }] }));
  passes(dir);

  const deleted = project(t, { "test/old.test.js": TEST.replace("../src/total.js", "node:path") });
  fs.rmSync(path.join(deleted, "test/old.test.js"));
  fails(deleted, /test file deleted: test\/old\.test\.js/);

  const weakened = project(t);
  write(weakened, "package.json", { ...PACKAGE, scripts: { test: "exit 0" } });
  fails(weakened, /'test' now always passes/);
});

test("suppressions and secrets are refused", (t) => {
  const dir = project(t);
  write(dir, "src/total.js", `// eslint-disable-next-line\n${SOURCE}`);
  fails(dir, /FAIL suppressions/);
  const leaked = project(t);
  write(leaked, "src/key.js", `export const key = "${["AKIA", "ABCDEFGHIJKLMNOP"].join("")}";\n`);
  fails(leaked, /secret-shaped text in src\/key\.js/);
  const dotenv = project(t);
  write(dotenv, ".env", "TOKEN=1\n");
  fails(dotenv, /\.env is added/);
});

test("serious findings block until fixed or accepted by a named person", (t) => {
  const dir = project(t);
  const finding = { id: "F-1", severity: "high", title: "negative prices are accepted", status: "open" };
  write(dir, "tasks/jobs/totals.json", job({ findings: [finding] }));
  fails(dir, /F-1 high open/);
  write(dir, "tasks/jobs/totals.json", job({ findings: [{ ...finding, status: "disputed" }] }));
  fails(dir, /a senior has to decide/);
  write(dir, "tasks/jobs/totals.json", job({ findings: [{ ...finding, status: "accepted-risk" }] }));
  fails(dir, /accepted-risk needs "by"/);
  write(dir, "tasks/jobs/totals.json", job({ findings: [{ ...finding, status: "accepted-risk", by: "Sam" }] }));
  assert.match(passes(dir), /accepted by Sam/);
});

test("payment changes need the security reviewer", (t) => {
  const dir = project(t);
  write(dir, "src/payment/charge.js", "export const charge = () => true;\n");
  fails(dir, /payment changed, so sdlc-security-auditor has to review it/);
  write(dir, "tasks/jobs/totals.json", job({ review: { mode: "separate-context", reviewers: ["sdlc-reviewer", "sdlc-security-auditor"] } }));
  passes(dir);
});

test("a change cannot replace its own check commands", (t) => {
  const always = { commands: [{ name: "test", cmd: ["node", "-e", "0"] }] };
  const strict = { commands: [{ name: "test", cmd: ["node", "-e", "process.exit(3)"] }] };
  const dir = project(t, { "tasks/gates.json": strict });
  write(dir, "tasks/gates.json", always);
  fails(dir, /test: node -e process\.exit\(3\)/);

  // Detection would fail a project with no test script, so passing shows the base list was used.
  const own = project(t, { "tasks/gates.json": always, "package.json": { name: "shop", type: "module" } });
  passes(own);
});

test("a job file from an earlier change cannot be reused", (t) => {
  const dir = project(t, { "tasks/jobs/totals.json": job() });
  write(dir, "tasks/jobs/totals.json", job());
  fails(dir, /no job file/);
});

test("names that only look risky or skipped do not trip the gate", (t) => {
  const dir = project(t);
  write(dir, "src/authors/list.js", "export const authors = [];\n");
  write(dir, "test/model.test.js", 'import { test } from "node:test";\ntest("fits", () => ({ fit() {} }).fit());\n');
  passes(dir);
});

test("broken job files fail without crashing", (t) => {
  const dir = project(t);
  write(dir, "tasks/jobs/totals.json", job({ criteria: [null], findings: [null], waivers: [null] }));
  fails(dir, /every criterion needs an id and text/);
  write(dir, "tasks/jobs/totals.json", "{ not json");
  fails(dir, /is not valid JSON/);
});

test("outcomes are recorded and summarised", (t) => {
  const dir = project(t);
  assert.equal(gate(dir, "outcome", "accepted", "--minutes", "12").code, 0);
  const { output } = gate(dir, "stats");
  assert.match(output, /100% of 1/);
  assert.match(output, /12 minutes/);
  assert.match(output, /too few to quote/);
});

test("init creates a job once, and odd names are refused", (t) => {
  const dir = project(t);
  assert.equal(gate(dir, "init", "refunds").code, 0);
  assert.equal(gate(dir, "init", "refunds").code, 1);
  assert.equal(gate(dir, "init", "../escape").code, 1);
});
