// The delivery gate: checks a change outside the model, on a developer's machine or in CI.
// No dependencies: this runs straight from `npx github:...`, so a change cannot edit its own checker.
// Fails closed: anything it cannot establish is a failure, never a silent pass.

import { spawnSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { parseArgs } from "node:util";

export const USAGE = `Usage: sdlc-factory-install gate <command> [options]

Commands:
  init <job>                         create tasks/jobs/<job>.json
  check                              run every check and write tasks/jobs/<job>.review.md
  outcome <accepted|reworked|rejected>   record what the reviewer decided
  stats                              share of jobs accepted without a person editing code

Options:
  --job NAME     the job (default: the job files this change touches)
  --base REF     what to compare with (default: origin's main branch, else main or master)
  --dir PATH     the project (default: current folder)
  --minutes N    with outcome: how long the review took`;

const JOBS = "tasks/jobs";
const PLAN = "tasks/plan.md";
const OVERRIDE = "tasks/gates.json";
const SECURITY_AGENT = "sdlc-security-auditor";
const TIMEOUT_MS = 30 * 60 * 1000;
const SEVERITIES = ["critical", "high", "medium", "low", "info"];
const BLOCKING = ["critical", "high"];
const FINDING_STATUS = ["open", "fixed", "disputed", "accepted-risk"];
const WAIVABLE = ["test-integrity", "suppressions"];

const DOCUMENT = /\.(md|rst|adoc)$/i;
const SOURCE = /\.(py|js|jsx|ts|tsx|mjs|cjs|java|kt|go|rs|cs|rb|php|c|cc|cpp|h|hpp|swift|scala|vue|svelte|dart)$/;
const GENERATED = /(\.g\.dart|\.freezed\.dart|\.d\.ts|firebase_options\.dart)$/;
const NEEDS_NO_TEST = /\.config\.(js|ts|mjs|cjs)$/;
const TEST_FILE = /(^|\/)(tests?|__tests__|e2e|specs?|integration_test)\/|(^|\/)test_[^/]*$|(_test|\.test|\.spec)\.[^/]+$|(Test|Tests|IT)\.(java|kt|cs)$/;
const BUILD_CONFIG = /(^|\/)(package\.json|pom\.xml|build\.gradle(\.kts)?|pyproject\.toml|pytest\.ini|setup\.cfg|tox\.ini|pubspec\.yaml|dart_test\.yaml)$/;

const SKIPS = [
  /\b(it|test|describe)\.(skip|only|todo)\s*\(/,
  /(?<![.\w])(xit|xdescribe|fit|fdescribe)\s*\(\s*['"`]/,
  /pytest\.mark\.(skip|xfail)|pytest\.skip\s*\(|unittest\.skip|\.skipTest\s*\(/,
  /@(Disabled|Ignore)\b/,
  /\bskip:\s*(true|['"])/,
  /\bt\.Skip(f|Now)?\s*\(/,
  /#\[ignore\b/,
  /<skipTests>\s*true|maven\.test\.skip|skipTests\s*=\s*true|--deselect\b/,
];
const SUPPRESSIONS = /eslint-disable|@ts-ignore|@ts-nocheck|#\s*noqa|#\s*type:\s*ignore|\/\/\s*ignore(_for_file)?:|@SuppressWarnings|#!?\[allow\(|\/\/\s*nolint/;
const SECRETS = /AKIA[0-9A-Z]{16}|sk-[A-Za-z0-9_-]{20,}|(sk|rk)_live_[A-Za-z0-9]{16,}|gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|xox[baprs]-[A-Za-z0-9-]{10,}|-----BEGIN [A-Z ]*PRIVATE KEY-----/;
const SECRET_FILE = /(^|\/)\.env(\.(?!example|sample|template)[^/]*)?$/;
const TRIVIAL_SCRIPT = /^\s*(true|:|exit 0|echo\b[^&|;]*)\s*$/;

// Order matters only for display. `sensitive` areas need the security reviewer.
const RISKS = [
  { area: "sign-in", sensitive: true, match: /auth(?!or(?!i[sz]))|login|session|jwt|password/i },
  { area: "payment", sensitive: true, match: /payment|billing|checkout|invoice|razorpay|stripe/i },
  { area: "data migration", sensitive: true, match: /(^|\/)(migrations?|alembic\/versions)\/|\.sql$|schema\.prisma$/i },
  { area: "security rules", sensitive: true, match: /\.rules$|security/i },
  { area: "secrets and configuration", match: /(^|\/)\.env|(^|\/)config\/|secret|application(-\w+)?\.(yml|yaml|properties)$/i },
  { area: "CI and checks", match: /^\.github\/|\.gitlab-ci|Jenkinsfile|^tasks\/gates\.json$/ },
  { area: "dependencies", match: /(^|\/)(package(-lock)?\.json|pnpm-lock\.yaml|yarn\.lock|pom\.xml|build\.gradle(\.kts)?|pubspec\.(yaml|lock)|requirements[^/]*\.txt|pyproject\.toml|uv\.lock|go\.(mod|sum)|Cargo\.(toml|lock))$/ },
  { area: "infrastructure", match: /(^|\/)Dockerfile|docker-compose|(^|\/)(k8s|deploy|terraform)\/|\.tf$/i },
];

class GateError extends Error {}

// ---- git -------------------------------------------------------------------------------------------

function git(root, args, { optional = false } = {}) {
  const result = spawnSync("git", ["-C", root, "-c", "core.quotepath=false", ...args], {
    encoding: "utf8",
    maxBuffer: 256 * 1024 * 1024,
  });
  if (result.status === 0) return result.stdout;
  if (optional) return null;
  throw new GateError(`git ${args[0]} failed: ${(result.stderr || result.error?.message || "").trim()}`);
}

function repository(dir) {
  const top = git(dir, ["rev-parse", "--show-toplevel"], { optional: true });
  if (!top) throw new GateError(`${dir} is not a git repository`);
  return path.resolve(top.trim());
}

function baseCommit(root, wanted) {
  const head = git(root, ["symbolic-ref", "-q", "refs/remotes/origin/HEAD"], { optional: true })?.trim();
  const candidates = wanted ? [wanted] : [head, "origin/main", "origin/master", "main", "master"].filter(Boolean);
  for (const ref of candidates) {
    const found = git(root, ["merge-base", ref, "HEAD"], { optional: true })?.trim();
    if (found) return { ref, commit: found };
  }
  throw new GateError(`cannot find the base to compare with (tried ${candidates.join(", ")}); pass --base`);
}

const exists = (root, rel) => fs.existsSync(path.join(root, rel));
const readText = (root, rel) => fs.readFileSync(path.join(root, rel), "utf8").replace(/\r\n/g, "\n");
const atBase = (root, base, rel) => git(root, ["show", `${base}:${rel}`], { optional: true });

// Everything that differs from the base: committed, staged, unstaged and untracked.
function changes(root, base) {
  const files = new Map(); // path -> "A" | "M" | "D"
  const status = git(root, ["diff", "--name-status", "--no-renames", "-z", base]).split("\0");
  for (let i = 0; i + 1 < status.length; i += 2) files.set(status[i + 1], status[i][0]);
  const untracked = git(root, ["ls-files", "--others", "--exclude-standard", "-z"]).split("\0").filter(Boolean);
  for (const rel of untracked) files.set(rel, "A");

  const added = new Map(); // path -> added lines
  let current = null;
  let header = true;
  // --text: a change must not hide its own lines from the scan by marking a file binary.
  const diff = git(root, ["diff", "-U0", "--text", "--no-color", "--no-ext-diff", "--no-textconv", "--no-renames", base]);
  for (const line of diff.split("\n")) {
    if (line.startsWith("diff --git ")) [current, header] = [null, true];
    else if (header && line.startsWith("+++ ")) current = line.slice(4).replace(/\t$/, "").replace(/^b\//, "");
    else if (line.startsWith("@@")) header = false;
    else if (!header && current && line.startsWith("+")) {
      if (!added.has(current)) added.set(current, []);
      added.get(current).push(line.slice(1));
    }
  }
  for (const rel of untracked) {
    const full = path.join(root, rel);
    if (fs.statSync(full).size <= 2 * 1024 * 1024) added.set(rel, readText(root, rel).split("\n"));
  }
  return { files, added };
}

// ---- job -------------------------------------------------------------------------------------------

const JOB_NAME = /^[a-z0-9][a-z0-9-]{0,60}$/;
const jobPath = (name) => `${JOBS}/${name}.json`;

function readJob(root, name) {
  if (!JOB_NAME.test(name)) throw new GateError(`job name '${name}': use lower case letters, digits and dashes`);
  if (!exists(root, jobPath(name))) throw new GateError(`${jobPath(name)} does not exist`);
  try {
    return JSON.parse(readText(root, jobPath(name)));
  } catch (error) {
    throw new GateError(`${jobPath(name)} is not valid JSON: ${error.message}`);
  }
}

export function jobTemplate(name) {
  return {
    job: name,
    title: "",
    criteria: [{ id: "AC-1", text: "", tests: [{ file: "", name: "" }] }],
    contract: "",
    handoffs: [],
    review: { mode: "separate-context", reviewers: [] },
    findings: [],
    waivers: [],
    notChecked: [],
  };
}

const text = (value) => typeof value === "string" && value.trim() !== "";
const array = (value) => (Array.isArray(value) ? value : []);
// Checks read only well-formed entries; invalidJob reports the rest, so dropping them cannot pass anything.
const entries = (value) => array(value).filter((item) => item !== null && typeof item === "object");

function invalidJob(job) {
  const problems = [];
  if (job === null || typeof job !== "object") return ["the file must hold a JSON object"];
  if (!text(job.title)) problems.push("title is empty");
  if (!array(job.criteria).length) problems.push("no acceptance criteria");
  const ids = new Set();
  for (const item of array(job.criteria)) {
    if (!text(item?.id) || !text(item?.text)) problems.push("every criterion needs an id and text");
    else if (ids.has(item.id)) problems.push(`criterion ${item.id} appears twice`);
    else ids.add(item.id);
  }
  if (!["separate-context", "same-context"].includes(job.review?.mode)) {
    problems.push('review.mode must be "separate-context" or "same-context"');
  }
  for (const finding of array(job.findings)) {
    const name = finding?.id ?? "(no id)";
    if (!SEVERITIES.includes(finding?.severity)) problems.push(`finding ${name}: severity must be ${SEVERITIES.join(", ")}`);
    if (!FINDING_STATUS.includes(finding?.status)) problems.push(`finding ${name}: status must be ${FINDING_STATUS.join(", ")}`);
    if (finding?.status === "accepted-risk" && !text(finding.by)) problems.push(`finding ${name}: accepted-risk needs "by"`);
    if (!text(finding?.title)) problems.push(`finding ${name}: no title`);
  }
  for (const waiver of array(job.waivers)) {
    if (!WAIVABLE.includes(waiver?.check) || !text(waiver.file) || !text(waiver.reason) || !text(waiver.by)) {
      problems.push(`a waiver needs check (${WAIVABLE.join(" or ")}), file, reason and by`);
    }
  }
  return problems;
}

// ---- checks ----------------------------------------------------------------------------------------

const check = (id, problems, warnings = []) => ({
  id,
  status: problems.length ? "fail" : warnings.length ? "warn" : "pass",
  details: [...problems, ...warnings],
});

function planCheck(root, files) {
  if (!exists(root, PLAN)) return check("plan", [`${PLAN} does not exist`]);
  // Only the first status line counts: the text below it may quote the word "approved".
  const status = readText(root, PLAN).split("\n").find((line) => /^\W{0,4}Status:/i.test(line));
  if (!/Status:\W{0,4}approved\b/i.test(status ?? "")) {
    return check("plan", [`${PLAN} does not say "Status: approved"`]);
  }
  return check("plan", files.has(PLAN) ? [] : [`${PLAN} was not written or updated for this change`]);
}

const isCode = (rel) => SOURCE.test(rel) && !GENERATED.test(rel);

function criteriaCheck(root, job, files) {
  const problems = [];
  const manual = [];
  let automated = 0;
  for (const item of entries(job.criteria)) {
    if (text(item.manual)) {
      manual.push(`${item.id} is checked by hand: ${item.manual}`);
      continue;
    }
    if (!array(item.tests).length) problems.push(`${item.id} names no test`);
    for (const ref of array(item.tests)) {
      const file = String(ref?.file ?? "").replaceAll("\\", "/");
      const name = String(ref?.name ?? "").trim();
      if (!file || path.isAbsolute(file) || file.split("/").includes("..") || !exists(root, file)) {
        problems.push(`${item.id}: test file '${file}' does not exist`);
      } else if (!TEST_FILE.test(file)) problems.push(`${item.id}: '${file}' is not a test file`);
      else if (name.length < 4 || !readText(root, file).includes(name)) {
        problems.push(`${item.id}: no test named '${name}' in ${file}`);
      } else automated += 1;
    }
  }
  const code = [...files.keys()].filter((rel) => isCode(rel) && !TEST_FILE.test(rel) && !NEEDS_NO_TEST.test(rel));
  if (code.length && !automated) problems.push("code changed but no criterion has an automated test");
  if (code.length && ![...files].some(([rel, status]) => status !== "D" && TEST_FILE.test(rel))) {
    problems.push(`code changed but no test did: ${code.slice(0, 10).join(", ")}`);
  }
  return check("criteria", problems, manual);
}

function waived(job, id, rel) {
  return entries(job.waivers).some((w) => w.check === id && w.file === rel);
}

function scriptsOf(source) {
  try {
    return JSON.parse(source).scripts ?? {};
  } catch {
    return null;
  }
}

function integrityCheck(root, base, job, { files, added }) {
  const problems = [];
  const warnings = [];
  const report = (rel, message) => (waived(job, "test-integrity", rel) ? warnings : problems).push(message);
  for (const [rel, status] of files) {
    if (status === "D" && TEST_FILE.test(rel) && SOURCE.test(rel)) report(rel, `test file deleted: ${rel}`);
    if (path.posix.basename(rel) !== "package.json" || status === "A") continue;
    const before = scriptsOf(atBase(root, base, rel) ?? "{}") ?? {};
    const after = status === "D" ? {} : (scriptsOf(readText(root, rel)) ?? {});
    for (const script of ["test", "lint", "typecheck", "build"]) {
      if (before[script] === undefined || before[script] === after[script]) continue;
      if (after[script] === undefined) report(rel, `${rel}: the '${script}' script was removed`);
      else if (TRIVIAL_SCRIPT.test(after[script])) report(rel, `${rel}: '${script}' now always passes`);
      else warnings.push(`${rel}: the '${script}' script changed to: ${after[script]}`);
    }
  }
  for (const [rel, lines] of added) {
    if (!TEST_FILE.test(rel) && !BUILD_CONFIG.test(rel)) continue;
    const hit = lines.find((line) => SKIPS.some((pattern) => pattern.test(line)));
    if (hit) report(rel, `test skipped or narrowed in ${rel}: ${hit.trim().slice(0, 100)}`);
  }
  return check("test-integrity", problems, warnings);
}

function suppressionCheck(job, { added }) {
  const problems = [];
  const warnings = [];
  for (const [rel, lines] of added) {
    if (!isCode(rel)) continue;
    const hit = lines.find((line) => SUPPRESSIONS.test(line));
    if (!hit) continue;
    (waived(job, "suppressions", rel) ? warnings : problems).push(`${rel}: ${hit.trim().slice(0, 100)}`);
  }
  return check("suppressions", problems, warnings);
}

// Never waivable.
function secretCheck({ files, added }) {
  const problems = [...files].filter(([rel, s]) => s === "A" && SECRET_FILE.test(rel)).map(([rel]) => `${rel} is added`);
  for (const [rel, lines] of added) {
    if (lines.some((line) => SECRETS.test(line))) problems.push(`secret-shaped text in ${rel}`);
  }
  return check("secrets", problems);
}

function findingsCheck(job) {
  const problems = [];
  const warnings = [];
  for (const finding of entries(job.findings)) {
    const line = `${finding.id} ${finding.severity} ${finding.status}: ${finding.title}`;
    if (finding.status === "accepted-risk") warnings.push(`${line} (accepted by ${finding.by})`);
    else if (finding.status !== "fixed" && BLOCKING.includes(finding.severity)) {
      problems.push(finding.status === "disputed" ? `${line} - a senior has to decide` : line);
    } else if (finding.status !== "fixed") warnings.push(line);
  }
  return check("findings", problems, warnings);
}

const riskAreas = (rel) => RISKS.filter((r) => r.match.test(rel));

function reviewCheck(job, files) {
  const code = [...files.keys()].filter((rel) => !DOCUMENT.test(rel) && !rel.startsWith("tasks/"));
  if (!code.length) return check("review", []);
  const reviewers = array(job.review?.reviewers);
  const problems = reviewers.length ? [] : ["no reviewer is recorded"];
  const sensitive = [...new Set(code.flatMap((rel) => riskAreas(rel).filter((r) => r.sensitive).map((r) => r.area)))];
  if (sensitive.length && !reviewers.includes(SECURITY_AGENT)) {
    problems.push(`${sensitive.join(" and ")} changed, so ${SECURITY_AGENT} has to review it`);
  }
  const warnings =
    job.review?.mode === "same-context" ? ["the reviewer shared the author's context: review more closely"] : [];
  return check("review", problems, warnings);
}

// ---- build and test commands -----------------------------------------------------------------------

const WINDOWS = process.platform === "win32";
const MANIFESTS = [
  "package.json", "pubspec.yaml", "pom.xml", "build.gradle", "build.gradle.kts",
  "pyproject.toml", "setup.py", "requirements.txt", "go.mod", "Cargo.toml",
];

const parents = (rel) => {
  const list = [];
  for (let dir = path.posix.dirname(rel); dir !== "."; dir = path.posix.dirname(dir)) list.push(dir);
  return [...list, ""];
};
const join = (dir, name) => (dir ? `${dir}/${name}` : name);
const hasManifest = (root, dir) =>
  MANIFESTS.some((name) => exists(root, join(dir, name))) ||
  (exists(root, dir || ".") && fs.readdirSync(path.join(root, dir)).some((n) => /\.(sln|csproj)$/.test(n)));

// The project that owns a file. A Maven or Gradle wrapper higher up owns the modules below it.
function projectOf(root, rel) {
  const wrapper = parents(rel).findLast((d) => exists(root, join(d, "mvnw")) || exists(root, join(d, "gradlew")));
  if (wrapper !== undefined && /\.(java|kt|kts|xml|gradle|properties|ya?ml)$/.test(rel)) return wrapper;
  return parents(rel).find((d) => hasManifest(root, d));
}

function nodeCommands(root, dir) {
  const scripts = scriptsOf(readText(root, join(dir, "package.json"))) ?? {};
  const chain = parents(join(dir, "package.json"));
  const pm = chain.some((d) => exists(root, join(d, "pnpm-lock.yaml")))
    ? "pnpm"
    : chain.some((d) => exists(root, join(d, "yarn.lock"))) ? "yarn" : "npm";
  const commands = [];
  const run = (name) => commands.push({ name, cmd: [pm, "run", name] });
  const typecheck = ["typecheck", "type-check"].find((name) => scripts[name]);
  if (typecheck) run(typecheck);
  else if (exists(root, join(dir, "tsconfig.json"))) commands.push({ name: "typecheck", cmd: ["npx", "--no-install", "tsc", "--noEmit"] });
  if (scripts.lint) run("lint");
  if (scripts.test) commands.push({ name: "test", cmd: [pm, "test"] });
  else commands.push({ name: "test", missing: "package.json has no test script" });
  if (scripts.build) run("build");
  return commands;
}

function pythonCommands(root, dir, changed) {
  const config = exists(root, join(dir, "pyproject.toml")) ? readText(root, join(dir, "pyproject.toml")) : "";
  const venv = WINDOWS ? ".venv/Scripts/python.exe" : ".venv/bin/python";
  const python = exists(root, join(dir, "uv.lock"))
    ? ["uv", "run", "python"]
    : [exists(root, join(dir, venv)) ? path.join(root, dir, venv) : WINDOWS ? "python" : "python3"];
  const commands = [];
  if (config.includes("[tool.ruff") || ["ruff.toml", ".ruff.toml"].some((n) => exists(root, join(dir, n)))) {
    commands.push({ name: "lint", cmd: [...python, "-m", "ruff", "check", "."] });
    const files = changed.filter((rel) => rel.endsWith(".py"));
    if (files.length) commands.push({ name: "format", cmd: [...python, "-m", "ruff", "format", "--check", ...files] });
  }
  const mypy = /\[tool\.mypy\]\n([\s\S]*?)(\n\[|$)/.exec(config)?.[1];
  if (mypy !== undefined || exists(root, join(dir, "mypy.ini"))) {
    const scoped = /^\s*(files|packages)\s*=/m.test(mypy ?? "") || exists(root, join(dir, "mypy.ini"));
    commands.push({ name: "typecheck", cmd: [...python, "-m", "mypy", ...(scoped ? [] : ["."])] });
  }
  commands.push({ name: "test", cmd: [...python, "-m", "pytest", "-q"] });
  return commands;
}

function dartCommands(root, dir, changed) {
  const flutter = /sdk:\s*flutter/.test(readText(root, join(dir, "pubspec.yaml")));
  const files = changed.filter((rel) => rel.endsWith(".dart") && !GENERATED.test(rel));
  const format = { name: "format", cmd: ["dart", "format", "--output=none", "--set-exit-if-changed", ...files] };
  return [
    ...(files.length ? [format] : []),
    { name: "analyze", cmd: flutter ? ["flutter", "analyze", "--no-fatal-infos"] : ["dart", "analyze"] },
    { name: "test", cmd: [flutter ? "flutter" : "dart", "test"] },
  ];
}

function jvmCommands(root, dir) {
  const wrapper = (name, windows) => (WINDOWS ? [`.\\${windows}`] : ["sh", `./${name}`]);
  if (exists(root, join(dir, "mvnw"))) return [{ name: "test", cmd: [...wrapper("mvnw", "mvnw.cmd"), "-B", "-ntp", "verify"] }];
  if (exists(root, join(dir, "gradlew"))) return [{ name: "test", cmd: [...wrapper("gradlew", "gradlew.bat"), "--no-daemon", "build"] }];
  if (exists(root, join(dir, "pom.xml"))) return [{ name: "test", cmd: ["mvn", "-B", "-ntp", "verify"] }];
  return [{ name: "test", cmd: ["gradle", "--no-daemon", "build"] }];
}

function commandsIn(root, dir, changed) {
  const has = (...names) => names.some((name) => exists(root, join(dir, name)));
  // Paths handed to a tool are relative to the folder it runs in.
  const inside = changed.filter((rel) => exists(root, rel) && (!dir || rel.startsWith(`${dir}/`))).map((rel) => (dir ? rel.slice(dir.length + 1) : rel));
  const commands = [];
  if (has("package.json")) commands.push(...nodeCommands(root, dir));
  if (has("pubspec.yaml")) commands.push(...dartCommands(root, dir, inside));
  if (has("mvnw", "gradlew", "pom.xml", "build.gradle", "build.gradle.kts")) commands.push(...jvmCommands(root, dir));
  if (has("pyproject.toml", "setup.py", "requirements.txt")) commands.push(...pythonCommands(root, dir, inside));
  if (has("go.mod")) commands.push({ name: "vet", cmd: ["go", "vet", "./..."] }, { name: "test", cmd: ["go", "test", "./..."] });
  if (has("Cargo.toml")) commands.push({ name: "test", cmd: ["cargo", "test"] });
  if (!commands.length) commands.push({ name: "test", cmd: ["dotnet", "test"] });
  return commands.map((command) => ({ ...command, dir }));
}

// The project's own list wins, but only as merged into the base: a change cannot weaken its own checks.
function overrideCommands(root, base) {
  const source = atBase(root, base, OVERRIDE);
  if (source === null) return null;
  let commands;
  try {
    commands = JSON.parse(source).commands;
  } catch (error) {
    throw new GateError(`${OVERRIDE} on the base branch is not valid JSON: ${error.message}`);
  }
  const valid = (c) => text(c?.name) && array(c.cmd).length && c.cmd.every((part) => typeof part === "string");
  if (!array(commands).every(valid) || !array(commands).some((c) => c.name === "test")) {
    throw new GateError(`${OVERRIDE} needs "commands": [{ "name", "cmd": [...] }] including one named "test"`);
  }
  return commands.map((c) => ({ name: c.name, cmd: c.cmd, dir: c.dir ?? "" }));
}

function selectCommands(root, base, files) {
  const relevant = [...files.keys()].filter((rel) => !DOCUMENT.test(rel) && !rel.startsWith("tasks/"));
  if (!relevant.length) return { commands: [], problems: [] };
  const override = overrideCommands(root, base);
  if (override) return { commands: override, problems: [] };
  const dirs = new Set();
  const orphans = [];
  for (const rel of relevant) {
    const dir = projectOf(root, rel);
    if (dir !== undefined) dirs.add(dir);
    else if (isCode(rel)) orphans.push(rel);
  }
  const problems = orphans.length ? [`no build or test setup found for: ${orphans.slice(0, 10).join(", ")}`] : [];
  return { commands: [...dirs].sort().flatMap((dir) => commandsIn(root, dir, relevant)), problems };
}

function execute(root, command) {
  const cwd = path.join(root, command.dir);
  const env = { ...process.env, CI: "1", NO_COLOR: "1" };
  delete env.NODE_TEST_CONTEXT; // otherwise a nested `node --test` reports to us and always exits 0
  const options = { cwd, env, encoding: "utf8", timeout: TIMEOUT_MS, maxBuffer: 64 * 1024 * 1024 };
  let result;
  if (WINDOWS) {
    // npm, flutter, mvn and friends are batch files, which need a shell; so refuse what a shell would expand.
    if (command.cmd.some((part) => /["%!^&|<>\r\n]/.test(part))) {
      return { ok: false, output: "a file name or argument has characters a Windows shell would interpret" };
    }
    const line = command.cmd.map((part) => (/[\s()[\];,=]/.test(part) ? `"${part}"` : part)).join(" ");
    result = spawnSync(line, { ...options, shell: true });
  } else {
    result = spawnSync(command.cmd[0], command.cmd.slice(1), options);
  }
  if (result.error) return { ok: false, output: `could not run ${command.cmd[0]}: ${result.error.message}` };
  return { ok: result.status === 0, output: `${result.stdout}${result.stderr}` };
}

function runCommands(root, { commands, problems }) {
  const results = commands.map((command) => {
    const label = `${command.name}${command.dir ? ` in ${command.dir}` : ""}`;
    if (command.missing) return { label, ok: false, line: command.missing, output: "" };
    const { ok, output } = execute(root, command);
    return { label, ok, line: command.cmd.join(" "), output };
  });
  const failed = results.filter((r) => !r.ok).map((r) => `${r.label}: ${r.line}`);
  return { check: check("build-and-test", [...problems, ...failed]), results };
}

// ---- review pack -----------------------------------------------------------------------------------

const redact = (value) => value.replace(new RegExp(SECRETS.source, "g"), "[redacted]");
const cell = (value) => String(value ?? "").replace(/\s+/g, " ").replaceAll("|", "\\|");

export function reviewPack({ name, job, base, checks, results, files, plan }) {
  const failed = checks.filter((c) => c.status === "fail");
  const lines = [
    `# Review: ${job.title || name}`,
    "",
    failed.length ? `**Gate: FAILED** (${failed.map((c) => c.id).join(", ")})` : "**Gate: passed**",
    `Compared with \`${base.ref}\` at \`${base.commit.slice(0, 10)}\`.`,
    "",
    "## Needs your attention",
  ];
  const attention = checks.filter((c) => c.status !== "pass").flatMap((c) => c.details.map((d) => `- **${c.id}**: ${d}`));
  lines.push(...(attention.length ? attention : ["- Nothing flagged by the gate."]));

  lines.push("", "## Acceptance criteria", "", "| ID | Criterion | Proven by |", "| --- | --- | --- |");
  for (const item of entries(job.criteria)) {
    const proof = item.manual ? `by hand: ${item.manual}` : entries(item.tests).map((t) => `${t.file}: ${t.name}`).join("; ");
    lines.push(`| ${cell(item.id)} | ${cell(item.text)} | ${cell(proof)} |`);
  }

  const ranked = [...files.keys()]
    .map((rel) => ({ rel, areas: riskAreas(rel).map((r) => r.area) }))
    .sort((a, b) => b.areas.length - a.areas.length || a.rel.localeCompare(b.rel));
  lines.push("", "## Where to look first", "");
  const risky = ranked.filter((f) => f.areas.length);
  lines.push(...(risky.length ? risky.map((f) => `- \`${f.rel}\` (${f.areas.join(", ")})`) : ["- No high-risk areas touched."]));
  const outside = ranked.filter((f) => isCode(f.rel) && !plan.includes(f.rel) && !plan.includes(path.posix.basename(f.rel)));
  if (outside.length) lines.push("", "Changed but not named in the plan:", ...outside.map((f) => `- \`${f.rel}\``));

  lines.push("", "## Reviewer findings", "");
  lines.push(`Reviewed by ${array(job.review?.reviewers).join(", ") || "nobody"} (${job.review?.mode ?? "unknown"}).`);
  for (const f of entries(job.findings)) {
    lines.push(`- ${f.id} **${f.severity}** ${f.status}: ${cell(f.title)}${f.location ? ` (\`${f.location}\`)` : ""}`);
    if (f.reply) lines.push(`  - Author: ${cell(f.reply)}`);
  }

  lines.push("", "## Commands the gate ran", "");
  for (const r of results) {
    lines.push(`- ${r.ok ? "PASS" : "FAIL"} ${r.label}: \`${r.line}\``);
    if (!r.ok && r.output) lines.push("", "```text", redact(r.output.slice(-2000)).replaceAll("```", "'''").trimEnd(), "```", "");
  }
  if (!results.length) lines.push("- None: no code changed.");

  lines.push(
    "",
    "## Not checked",
    "",
    "- Whether a person approved the plan, or a waiver: the model writes those lines.",
    "- Whether the tests are meaningful: the gate only knows they exist and pass.",
    "- Whether the review really ran in a separate context: the model records that.",
    ...array(job.notChecked).map((item) => `- ${cell(item)}`),
  );
  return `${lines.join("\n")}\n`;
}

// ---- commands --------------------------------------------------------------------------------------

function touchedJobs(files) {
  const names = [...files]
    .filter(([rel, status]) => status !== "D" && rel.startsWith(`${JOBS}/`) && rel.endsWith(".json"))
    .map(([rel]) => path.posix.basename(rel, ".json"));
  return [...new Set(names)].sort();
}

export function runCheck(root, { job: wanted, base: wantedBase } = {}) {
  const base = baseCommit(root, wantedBase);
  const change = changes(root, base.commit);
  for (const rel of change.files.keys()) {
    if (rel.startsWith(`${JOBS}/`) && rel.endsWith(".review.md")) change.files.delete(rel); // our own output
  }
  for (const rel of change.added.keys()) {
    if (rel.startsWith(`${JOBS}/`) && rel.endsWith(".review.md")) change.added.delete(rel);
  }
  if (!change.files.size) throw new GateError(`nothing differs from ${base.ref}: there is nothing to check`);
  const touched = touchedJobs(change.files);
  if (wanted && !touched.includes(wanted)) throw new GateError(`${jobPath(wanted)} is not part of this change`);
  const names = wanted ? [wanted] : touched;
  if (!names.length) throw new GateError(`this change has no job file in ${JOBS}/ (create one with: gate init <job>)`);

  const jobs = names.map((name) => ({ name, job: readJob(root, name) }));
  const commands = runCommands(root, selectCommands(root, base.commit, change.files));
  const plan = exists(root, PLAN) ? readText(root, PLAN) : "";
  return jobs.map(({ name, job }) => {
    const invalid = invalidJob(job);
    const sound = job !== null && typeof job === "object" ? job : {};
    const checks = [
      planCheck(root, change.files),
      check("job-file", invalid),
      criteriaCheck(root, sound, change.files),
      integrityCheck(root, base.commit, sound, change),
      suppressionCheck(sound, change),
      secretCheck(change),
      findingsCheck(sound),
      reviewCheck(sound, change.files),
      commands.check,
    ];
    const pack = `${JOBS}/${name}.review.md`;
    const report = reviewPack({ name, job: sound, base, checks, results: commands.results, files: change.files, plan });
    fs.writeFileSync(path.join(root, pack), report);
    return { name, checks, pack, passed: checks.every((c) => c.status !== "fail") };
  });
}

function stats(root, log) {
  const dir = path.join(root, JOBS);
  const names = fs.existsSync(dir) ? fs.readdirSync(dir).filter((n) => n.endsWith(".json")) : [];
  const outcomes = names.map((n) => readJob(root, n.slice(0, -5)).outcome).filter(Boolean);
  const count = (result) => outcomes.filter((o) => o.result === result).length;
  log(`${names.length} jobs, ${outcomes.length} with a recorded outcome.`);
  if (!outcomes.length) return;
  for (const result of ["accepted", "reworked", "rejected"]) log(`  ${result}: ${count(result)}`);
  log(`Accepted without a person editing code: ${Math.round((100 * count("accepted")) / outcomes.length)}% of ${outcomes.length}.`);
  const minutes = outcomes.map((o) => o.minutes).filter((m) => typeof m === "number");
  if (minutes.length) log(`Average review time: ${Math.round(minutes.reduce((a, b) => a + b, 0) / minutes.length)} minutes.`);
  if (outcomes.length < 20) log("Fewer than 20 outcomes: too few to quote as a rate.");
}

export function main(argv, { cwd = process.cwd(), log = console.log } = {}) {
  let args;
  try {
    args = parseArgs({
      args: argv,
      allowPositionals: true,
      options: {
        job: { type: "string" },
        base: { type: "string" },
        dir: { type: "string" },
        minutes: { type: "string" },
        help: { type: "boolean", default: false },
      },
    });
  } catch (error) {
    log(`${error.message}\n\n${USAGE}`);
    return 2;
  }
  const { values, positionals } = args;
  const [command, argument] = positionals;
  if (values.help || !command) {
    log(USAGE);
    return values.help ? 0 : 2;
  }
  try {
    const root = repository(path.resolve(cwd, values.dir ?? "."));
    if (command === "init") {
      if (!argument || !JOB_NAME.test(argument)) throw new GateError("usage: gate init <job>, in lower case with dashes");
      if (exists(root, jobPath(argument))) throw new GateError(`${jobPath(argument)} already exists`);
      fs.mkdirSync(path.join(root, JOBS), { recursive: true });
      fs.writeFileSync(path.join(root, jobPath(argument)), `${JSON.stringify(jobTemplate(argument), null, 2)}\n`);
      log(`Created ${jobPath(argument)}`);
      return 0;
    }
    if (command === "check") {
      const reports = runCheck(root, values);
      for (const report of reports) {
        log(`Job ${report.name}`);
        for (const item of report.checks) {
          log(`  ${item.status.toUpperCase()} ${item.id}`);
          for (const detail of item.details) log(`      ${detail}`);
        }
        log(`  Review pack: ${report.pack}`);
      }
      const passed = reports.every((r) => r.passed);
      log(passed ? "Gate passed. A person still reviews it." : "Gate failed.");
      return passed ? 0 : 1;
    }
    if (command === "outcome") {
      if (!["accepted", "reworked", "rejected"].includes(argument)) throw new GateError("outcome is accepted, reworked or rejected");
      const minutes = values.minutes === undefined ? undefined : Number(values.minutes);
      if (minutes !== undefined && !(minutes >= 0)) throw new GateError("--minutes must be a number");
      const dir = path.join(root, JOBS);
      const all = fs.existsSync(dir) ? fs.readdirSync(dir).filter((n) => n.endsWith(".json")).map((n) => n.slice(0, -5)) : [];
      const name = values.job ?? (all.length === 1 ? all[0] : undefined);
      if (!name) throw new GateError("name the job with --job");
      const job = readJob(root, name);
      job.outcome = { result: argument, ...(minutes === undefined ? {} : { minutes }), date: new Date().toISOString().slice(0, 10) };
      fs.writeFileSync(path.join(root, jobPath(name)), `${JSON.stringify(job, null, 2)}\n`);
      log(`Recorded ${argument} for ${name}`);
      return 0;
    }
    if (command === "stats") {
      stats(root, log);
      return 0;
    }
    log(`Unknown command: ${command}\n\n${USAGE}`);
    return 2;
  } catch (error) {
    if (!(error instanceof GateError)) throw error;
    log(`Gate failed: ${error.message}`);
    return 1;
  }
}
