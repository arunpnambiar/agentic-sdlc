#!/usr/bin/env node
// Opt-in: runs a real coding agent with a skill installed, then checks the files it left behind.
// It spends model tokens, so it never runs in CI. Needs the `claude` command on your PATH.
//
//   node scripts/behavior-evals.mjs [name ...] [--dry-run]

import { spawnSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

import { main as install } from "../install/install.mjs";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const CASES = path.join(ROOT, "evals", "behavior");
const TIMEOUT_MS = 10 * 60 * 1000;

export function loadCases(names = []) {
  return fs.readdirSync(CASES)
    .filter((f) => f.endsWith(".json"))
    .map((f) => ({ name: f.slice(0, -5), ...JSON.parse(fs.readFileSync(path.join(CASES, f), "utf8")) }))
    .filter((c) => !names.length || names.includes(c.name));
}

export function prepare(testCase) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "sdlc-eval-"));
  for (const [rel, text] of Object.entries(testCase.files)) {
    fs.mkdirSync(path.dirname(path.join(dir, rel)), { recursive: true });
    fs.writeFileSync(path.join(dir, rel), text);
  }
  const code = install(["claude", "--only", testCase.skill, "--dir", dir], { log: () => {} });
  if (code !== 0) throw new Error(`${testCase.name}: could not install ${testCase.skill}`);
  return dir;
}

export function grade(testCase, dir) {
  return testCase.checks.map((check) => {
    const [command, ...args] = check.command ?? [process.execPath, "-e", check.script];
    const run = spawnSync(command, args, { cwd: dir, timeout: 60_000 });
    return { name: check.name, passed: run.status === 0 };
  });
}

function main() {
  const args = process.argv.slice(2);
  const dryRun = args.includes("--dry-run");
  const cases = loadCases(args.filter((a) => !a.startsWith("--")));
  let failed = 0;
  for (const testCase of cases) {
    const prompt = `/sdlc-${testCase.skill} ${testCase.prompt}`;
    if (dryRun) {
      console.log(`${testCase.name}: ${prompt}`);
      continue;
    }
    const dir = prepare(testCase);
    // Fixed argument list and no shell: the prompt comes from a file in this repository.
    const run = spawnSync("claude", ["-p", prompt, "--permission-mode", "acceptEdits"], {
      cwd: dir, timeout: TIMEOUT_MS, stdio: "inherit",
    });
    if (run.error) {
      console.error(`cannot run claude: ${run.error.message}`);
      process.exit(2);
    }
    for (const result of grade(testCase, dir)) {
      console.log(`${result.passed ? "PASS" : "FAIL"} ${testCase.name}: ${result.name}`);
      failed += result.passed ? 0 : 1;
    }
    fs.rmSync(dir, { recursive: true, force: true });
  }
  if (!cases.length) console.error("no matching cases");
  process.exitCode = failed || !cases.length ? 1 : 0;
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) main();
