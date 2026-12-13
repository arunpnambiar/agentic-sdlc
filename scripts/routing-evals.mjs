#!/usr/bin/env node
// Deterministic routing check, no model calls: does each example request score its skill highly
// against the descriptions a coding tool sees? It measures vocabulary, not model behaviour.
//
//   node scripts/routing-evals.mjs [--min-rank1 0.8] [--verbose]

import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { parse } from "yaml";

import { sections } from "./build-plugin.mjs";
import { skillIds } from "./lint-skills.mjs";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const TOP_K = 3;
const COLLISION = 0.75;
const STOP = new Set(("a an and any are as at be before by for from in into is it its my need of on or our so that the " +
  "them then this to use want we when with you your help me i how what not no do does").split(" "));

export function tokens(text) {
  return text.toLowerCase().split(/[^a-z0-9]+/)
    .filter((w) => w.length > 1 && !STOP.has(w))
    .map((w) => w.replace(/(ing|ed|es|s)$/, "").replace(/(.{4,})e$/, "$1"));
}

export function index(documents) {
  const bags = new Map([...documents].map(([id, text]) => [id, tokens(text)]));
  const df = new Map();
  for (const bag of bags.values()) for (const w of new Set(bag)) df.set(w, (df.get(w) ?? 0) + 1);
  const idf = (w) => Math.log((bags.size + 1) / ((df.get(w) ?? 0) + 1)) + 1;
  const vector = (bag) => {
    const v = new Map();
    for (const w of bag) v.set(w, (v.get(w) ?? 0) + idf(w));
    const norm = Math.hypot(...v.values()) || 1;
    return new Map([...v].map(([w, x]) => [w, x / norm]));
  };
  const vectors = new Map([...bags].map(([id, bag]) => [id, vector(bag)]));
  const dot = (a, b) => [...a].reduce((sum, [w, x]) => sum + x * (b.get(w) ?? 0), 0);
  return {
    rank: (query) => {
      const q = vector(tokens(query));
      return [...vectors].map(([id, v]) => [id, dot(q, v)]).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
    },
    similarity: (a, b) => dot(vectors.get(a), vectors.get(b)),
  };
}

export function run() {
  const read = (file) => fs.readFileSync(path.join(ROOT, file), "utf8").replace(/\r\n/g, "\n");
  const ids = skillIds();
  const search = index(ids.map((id) => {
    const manifest = parse(read(`skills/${id}/skill.yaml`));
    const when = sections(read(`skills/${id}/SKILL.md`))["When to use this"];
    return [id, `${id.replaceAll("-", " ")} ${manifest.name} ${manifest.description} ${when}`];
  }));
  const failures = [];
  let positives = 0;
  let first = 0;
  for (const id of ids) {
    const cases = JSON.parse(read(`evals/cases/${id}.json`));
    if (cases.positive.length < 3 || cases.negative.length < 2) failures.push(`${id}: needs 3 positive, 2 negative`);
    for (const prompt of cases.positive) {
      const ranked = search.rank(prompt);
      const at = ranked.findIndex(([other]) => other === id);
      positives++;
      if (at === 0) first++;
      if (at >= TOP_K || ranked[at][1] === 0) {
        failures.push(`${id}: "${prompt}" ranked ${at + 1}, behind ${ranked.slice(0, 3).map((r) => r[0]).join(", ")}`);
      }
    }
    for (const prompt of cases.negative) {
      if (search.rank(prompt)[0][0] === id) failures.push(`${id}: wrongly first for "${prompt}"`);
    }
  }
  for (const [i, a] of ids.entries()) {
    for (const b of ids.slice(i + 1)) {
      if (search.similarity(a, b) > COLLISION) failures.push(`${a} and ${b}: descriptions are near duplicates`);
    }
  }
  return { failures, positives, rank1: positives ? first / positives : 0, skills: ids.length };
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const at = process.argv.indexOf("--min-rank1");
  const floor = at > 0 ? Number(process.argv[at + 1]) : 0;
  const result = run();
  for (const failure of result.failures) console.error(failure);
  console.log(`${result.skills} skills, ${result.positives} prompts, rank-1 ${(result.rank1 * 100).toFixed(1)}%, ` +
    `${result.failures.length} failure(s)`);
  process.exitCode = result.failures.length || result.rank1 < floor ? 1 : 0;
}
