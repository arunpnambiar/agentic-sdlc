// Usage: node report-gate.mjs <semgrep|axe> <report.json>
// Exit 0: nothing blocking. 1: blocking findings. 2: the report is missing or incomplete (never a pass).
import { readFileSync } from "node:fs";

const [tool, file] = process.argv.slice(2);
const fail = (message) => {
  console.error(`report-gate: ${message}`);
  process.exit(2);
};
let report;
try {
  report = JSON.parse(readFileSync(file, "utf8"));
} catch {
  fail("cannot read the report");
}
let levels;
if (tool === "semgrep") {
  if (!report?.results || report.errors?.length || !report.paths?.scanned?.length) fail("the scan is incomplete");
  levels = report.results.map((r) => String(r.extra?.severity).toUpperCase());
} else if (tool === "axe") {
  if (!Array.isArray(report) || !report.length || report.some((p) => !/^https?:/.test(p.url ?? "") || !p.violations)) {
    fail("the scan is incomplete");
  }
  levels = report.flatMap((p) => p.violations.map((v) => String(v.impact).toUpperCase()));
} else {
  fail("usage: node report-gate.mjs <semgrep|axe> <report.json>");
}
const blocking = levels.filter((l) => ["ERROR", "HIGH", "CRITICAL", "SERIOUS"].includes(l)).length;
console.log(`${tool}: ${levels.length} findings, ${blocking} blocking`);
process.exitCode = blocking ? 1 : 0;
