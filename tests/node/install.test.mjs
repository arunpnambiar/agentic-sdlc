import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { parse } from "yaml";

import { DEFAULT_TOOLS, TOOLS, loadPlugin, main } from "../../install/install.mjs";
import { parseTemplates, stale } from "../../scripts/build-plugin.mjs";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");

function sandbox(t) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "sdlc-"));
  t.after(() => fs.rmSync(dir, { recursive: true, force: true }));
  return dir;
}

function install(argv, cwd, home = cwd) {
  const lines = [];
  const code = main(argv, { cwd, home, env: {}, log: (line) => lines.push(line) });
  return { code, output: lines.join("\n") };
}

function files(dir) {
  return fs.readdirSync(dir, { recursive: true, withFileTypes: true })
    .filter((entry) => entry.isFile())
    .map((entry) => path.relative(dir, path.join(entry.parentPath ?? entry.path, entry.name)).replaceAll("\\", "/"));
}

const frontmatter = (text) => parse(text.split(/^---$/m)[1]);

test("the committed plugin matches skills/", () => {
  assert.deepEqual(stale(), []);
});

test("workflow templates are read from the planner", () => {
  const source = 'TEMPLATES: dict[str, list[StepSpec]] = {\n  "a": [("x", "s", "Goal (with parens)", []),  # note\n  ],\n}\n';
  assert.deepEqual(parseTemplates(source), { a: [["x", "s", "Goal (with parens)", []]] });
});

test("every skill and agent is loadable by a coding tool", () => {
  const { skills, agents } = loadPlugin();
  const names = new Set(skills.map((s) => s.name));
  const folders = fs.readdirSync(path.join(ROOT, "skills")).filter((n) => !n.startsWith("_"));
  for (const id of folders) assert.ok(names.has(`sdlc-${id}`), `missing skill ${id}`);
  for (const skill of skills) {
    const text = skill.files.find((f) => f.rel === "SKILL.md").text;
    const meta = frontmatter(text);
    assert.equal(meta.name, skill.name);
    assert.match(meta.name, /^[a-z0-9-]{1,64}$/);
    assert.ok(meta.description.length > 0 && meta.description.length <= 1024, skill.name);
    for (const [, link] of text.matchAll(/\]\((?!https?:)([^)#]+)\)/g)) {
      assert.ok(skill.files.some((f) => f.rel.replaceAll("\\", "/") === link), `${skill.name}: broken link ${link}`);
    }
  }
  const roles = new Set(agents.map((a) => a.name));
  for (const agent of agents) {
    assert.equal(frontmatter(agent.text).name, agent.name);
    for (const [, ref] of agent.body.matchAll(/`(sdlc-[a-z0-9-]+)`/g)) assert.ok(names.has(ref) || roles.has(ref), ref);
  }
  // The lead's example names specialists in plain text; each one must exist.
  const lead = agents.find((a) => a.name === "sdlc-lead").body;
  for (const [, ref] of lead.matchAll(/^\d\. (sdlc-[a-z0-9-]+)/gm)) assert.ok(roles.has(ref), ref);
});

test("the team protocol is installed with the gate command filled in", () => {
  const { skills, commands } = loadPlugin();
  const job = skills.find((s) => s.name === "sdlc-job").files[0].text;
  assert.match(job, /npx -y --allow-git=root github:arunpnambiar\/agentic-sdlc gate check/);
  assert.doesNotMatch(job, /\{\{/);
  assert.ok(commands.some((c) => c.file === "sdlc-job.toml"));
});

test("the example gate workflow is valid and fails closed until pinned", () => {
  const workflow = parse(fs.readFileSync(path.join(ROOT, "examples/gate-workflow.yml"), "utf8"));
  assert.deepEqual(workflow.permissions, { contents: "read" });
  assert.ok("pull_request" in workflow.on && !("pull_request_target" in workflow.on));
  const run = workflow.jobs.gate.steps.find((step) => step.name === "gate check").run;
  assert.match(run, /#COMMIT_SHA" gate check --base/);
});

test("one command installs every tool and can be re-run", (t) => {
  const dir = sandbox(t);
  assert.equal(install([], dir).code, 0);
  const first = files(dir);
  assert.equal(install([...DEFAULT_TOOLS], dir).code, 0);
  assert.deepEqual(files(dir), first);
  for (const expected of [
    ".github/skills/sdlc-feature-workflow/SKILL.md",
    ".github/agents/sdlc-lead.agent.md",
    ".claude/skills/sdlc-code-generation/SKILL.md",
    ".claude/agents/sdlc-lead.md",
    ".agents/skills/sdlc-code-generation/output.schema.json",
    ".agents/agents/sdlc-lead.md",
    ".codex/agents/sdlc-lead.toml",
  ]) {
    assert.ok(first.includes(expected), expected);
  }
  const toml = fs.readFileSync(path.join(dir, ".codex/agents/sdlc-lead.toml"), "utf8");
  for (const key of ["name", "description", "developer_instructions"]) {
    assert.match(toml, new RegExp(`^${key} = ".+"$`, "m"));
  }
});

test("naming one tool writes only its folders", (t) => {
  const dir = sandbox(t);
  assert.equal(install(["copilot"], dir).code, 0);
  assert.deepEqual(fs.readdirSync(dir), [".github"]);
});

test("--global installs under the home folder, not the project", (t) => {
  const dir = sandbox(t);
  const home = sandbox(t);
  assert.equal(install([...Object.keys(TOOLS), "--global"], dir, home).code, 0);
  assert.deepEqual(files(dir), []);
  for (const expected of [".copilot/agents/sdlc-lead.agent.md", ".gemini/config/agents/sdlc-lead.md"]) {
    assert.ok(fs.existsSync(path.join(home, expected)), expected);
  }
});

test("a file the user wrote stops the whole install", (t) => {
  const dir = sandbox(t);
  const mine = path.join(dir, ".github/agents/sdlc-lead.agent.md");
  fs.mkdirSync(path.dirname(mine), { recursive: true });
  fs.writeFileSync(mine, "mine");
  const { code, output } = install(["copilot"], dir);
  assert.equal(code, 1);
  assert.match(output, /Nothing was installed/);
  assert.deepEqual(files(dir), [".github/agents/sdlc-lead.agent.md"]);
  assert.equal(fs.readFileSync(mine, "utf8"), "mine");
});

test("re-installing keeps corrections the user added", (t) => {
  const dir = sandbox(t);
  install(["claude"], dir);
  const notes = path.join(dir, ".claude/skills/sdlc-code-generation/notes.md");
  fs.appendFileSync(notes, "\n## 2026-01-01 [process]\n- Wrong: x\n");
  const before = fs.readFileSync(notes, "utf8");
  assert.match(install(["claude"], dir).output, /Kept your corrections/);
  assert.equal(fs.readFileSync(notes, "utf8"), before);
});

test("--dry-run and bad arguments write nothing", (t) => {
  const dir = sandbox(t);
  assert.equal(install(["--dry-run"], dir).code, 0);
  assert.equal(install(["emacs"], dir).code, 2);
  assert.equal(install(["--nope"], dir).code, 2);
  assert.equal(install(["--global", "--dir", "."], dir).code, 2);
  assert.deepEqual(files(dir), []);
});

test("\"all\" reaches every tool, and tools without agents get skills only", (t) => {
  const dir = sandbox(t);
  assert.equal(install(["all"], dir).code, 0);
  const all = files(dir);
  for (const expected of [
    ".cursor/agents/sdlc-lead.md",
    ".gemini/skills/sdlc-debugging/SKILL.md",
    ".gemini/commands/sdlc-ship.toml",
    ".opencode/skills/sdlc-debugging/SKILL.md",
    ".windsurf/skills/sdlc-debugging/SKILL.md",
    ".kiro/skills/sdlc-debugging/SKILL.md",
    ".commandcode/skills/sdlc-debugging/SKILL.md",
  ]) {
    assert.ok(all.includes(expected), expected);
  }
  assert.ok(!all.some((f) => f.startsWith(".windsurf/agents")));
  assert.equal(install(["all"], dir).code, 0);
});

test("--only installs just the named skills, --list writes nothing", (t) => {
  const dir = sandbox(t);
  assert.match(install(["--list"], dir).output, /sdlc-code-review/);
  assert.deepEqual(files(dir), []);
  assert.equal(install(["claude", "--only", "debugging,sdlc-code-review"], dir).code, 0);
  const hinted = install(["claude", "--only", "debugging"], sandbox(t));
  assert.doesNotMatch(hinted.output, /discovery workflow/);
  assert.deepEqual(fs.readdirSync(path.join(dir, ".claude/skills")).sort(), ["sdlc-code-review", "sdlc-debugging"]);
  assert.equal(install(["claude", "--only", "nope"], dir).code, 2);
});

test("--hooks writes settings once and never edits existing ones", (t) => {
  const dir = sandbox(t);
  assert.equal(install(["claude", "--hooks"], dir).code, 0);
  const settings = path.join(dir, ".claude/settings.json");
  assert.match(fs.readFileSync(settings, "utf8"), /guard\.mjs/);
  fs.writeFileSync(settings, "{}\n");
  const again = install(["claude", "--hooks"], dir);
  assert.equal(again.code, 0);
  assert.match(again.output, /left as it is/);
  assert.equal(fs.readFileSync(settings, "utf8"), "{}\n");
});
