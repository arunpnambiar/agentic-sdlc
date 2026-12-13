// Usage: node audit-a11y.mjs <url>   (needs Node; downloads the scanners with npx on first run)
import { spawnSync } from "node:child_process";
const url = process.argv[2] ?? "";
if (!/^https?:\/\/[\w.\-:]+(\/[\w.\-~/%?=&#]*)?$/.test(url)) {
  console.error("usage: node audit-a11y.mjs http(s)://host/path");
  process.exit(2);
}
const win = process.platform === "win32";
let failed = false;
for (const args of [["--yes", "@axe-core/cli", url, "--exit"], ["--yes", "pa11y", url]]) {
  const quoted = win ? args.map((a) => `"${a}"`) : args;
  if (spawnSync("npx", quoted, { stdio: "inherit", shell: win }).status !== 0) failed = true;
}
process.exitCode = failed ? 1 : 0;
