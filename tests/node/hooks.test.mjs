import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { test } from "node:test";

import { handle } from "../../hooks/doc-cache.mjs";
import { verdict } from "../../hooks/guard.mjs";

const bash = (command) => verdict({ tool_name: "Bash", tool_input: { command } });

test("the guard blocks history-destroying commands and allows ordinary ones", () => {
  for (const bad of ["git push --force", "git push -f origin main", "git commit -m x --no-verify", "rm -rf /", "rm -rf ~"]) {
    assert.ok(bash(bad), bad);
  }
  for (const fine of ["git push", "git push --force-with-lease", "rm -rf node_modules", "rm -rf /tmp/build"]) {
    assert.equal(bash(fine), null, fine);
  }
});

test("the guard blocks secrets and changes to protected blocks", () => {
  const file = "a\n// sdlc:protect-start\nkeep me\n// sdlc:protect-end\nb\n";
  const edit = (old_string, new_string) =>
    verdict({ tool_name: "Edit", tool_input: { file_path: "f", old_string, new_string } }, () => file);
  assert.equal(edit("b\n", "c\n"), null);
  assert.match(edit("keep me", "changed"), /sdlc:protect/);
  assert.match(verdict({ tool_name: "Write", tool_input: { file_path: "f", content: "x" } }, () => file), /protect/);
  const key = `AKIA${"A".repeat(16)}`;
  assert.match(verdict({ tool_name: "Write", tool_input: { file_path: "n", content: key } }, () => ""), /secret/);
});

test("a cached page is reused only when the server says it is unchanged", async (t) => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "sdlc-"));
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  let status = 200;
  const fetchImpl = async () => ({ status, ok: status === 200, headers: new Headers({ etag: '"v1"' }) });
  const event = { tool_name: "WebFetch", tool_input: { url: "https://example.com/doc" }, tool_response: "page text" };
  const run = (hook_event_name) => handle({ ...event, hook_event_name }, { root, fetchImpl });

  assert.equal(await run("PreToolUse"), null);
  await run("PostToolUse");
  status = 304;
  assert.match(await run("PreToolUse"), /page text/);
  status = 200;
  assert.equal(await run("PreToolUse"), null);
});
