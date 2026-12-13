#!/usr/bin/env node
// Structure rules for skills/ plus relative links in the documentation. Exit 1 on any problem.

import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { parse } from "yaml";

import { sections } from "./build-plugin.mjs";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const SECTIONS = ["Purpose", "When to use this", "Inputs", "Steps", "Decisions", "Definition of done", "Edge cases",
  "Excuses to refuse", "Red flags"];
const MAX_LINES = 200;
const MAX_DESCRIPTION = 1024;

const read = (file) => fs.readFileSync(path.join(ROOT, file), "utf8").replace(/\r\n/g, "\n");
export const skillIds = () =>
  fs.readdirSync(path.join(ROOT, "skills")).filter((n) => !n.startsWith("_")).sort();

export function lintSkill(id, text, manifest, known) {
  const problems = [];
  const found = sections(text);
  for (const name of SECTIONS) if (!found[name]) problems.push(`missing section "## ${name}"`);
  if (!/^[a-z0-9]+(-[a-z0-9]+)*$/.test(id)) problems.push("folder name must be lower-case-with-hyphens");
  if (manifest.id !== id) problems.push("skill.yaml id must equal the folder name");
  if (!manifest.description || manifest.description.length > MAX_DESCRIPTION) {
    problems.push(`description must be 1-${MAX_DESCRIPTION} characters`);
  }
  if (text.split("\n").length > MAX_LINES) problems.push(`SKILL.md is over ${MAX_LINES} lines; move detail into files/`);
  for (const { to } of manifest.handoffs ?? []) if (!known.has(to)) problems.push(`hands off to unknown skill "${to}"`);
  return problems;
}

export function brokenLinks(file) {
  const text = read(file).replace(/```[\s\S]*?```/g, "");
  return [...text.matchAll(/\]\((?!https?:|mailto:|#)([^)\s#]+)/g)]
    .map((m) => m[1])
    .filter((target) => !fs.existsSync(path.join(ROOT, path.dirname(file), target)));
}

export function lint() {
  const ids = skillIds();
  const known = new Set(ids);
  const problems = [];
  for (const id of ids) {
    const manifest = parse(read(`skills/${id}/skill.yaml`));
    for (const p of lintSkill(id, read(`skills/${id}/SKILL.md`), manifest, known)) problems.push(`skills/${id}: ${p}`);
    if (!fs.existsSync(path.join(ROOT, `evals/cases/${id}.json`))) problems.push(`skills/${id}: no routing eval case`);
  }
  const docs = fs.readdirSync(path.join(ROOT, "docs")).filter((n) => n.endsWith(".md")).map((n) => `docs/${n}`);
  for (const file of ["README.md", "CONTRIBUTING.md", ...docs]) {
    for (const target of brokenLinks(file)) problems.push(`${file}: broken link ${target}`);
  }
  return problems;
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const problems = lint();
  for (const problem of problems) console.error(problem);
  console.log(`${skillIds().length} skills checked, ${problems.length} problem(s)`);
  process.exitCode = problems.length ? 1 : 0;
}
