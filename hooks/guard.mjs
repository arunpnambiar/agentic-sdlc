#!/usr/bin/env node
// Claude Code PreToolUse hook (matcher: Bash|Edit|Write). Exit 2 blocks the call and shows stderr to the model.
// Blocks: secrets written into files, history-destroying git commands, and edits to protected blocks
// (the lines between "sdlc:protect-start" and "sdlc:protect-end").
// It is a safety net for mistakes, not a sandbox: a determined command can get around pattern matching.

import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const SECRETS =
  /AKIA[0-9A-Z]{16}|sk-[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|xox[baprs]-[A-Za-z0-9-]{10,}|-----BEGIN [A-Z ]*PRIVATE KEY-----/;
const COMMANDS = [
  [/\bgit\b[^\n;&|]*\bpush\b[^\n;&|]*(\s--force(?!-with-lease)\b|\s-f\b)/, "force push rewrites shared history"],
  [/\bgit\b[^\n;&|]*\bcommit\b[^\n;&|]*\s--no-verify\b/, "--no-verify skips the commit checks"],
  [/\brm\s+-[a-zA-Z]*(rf|fr)[a-zA-Z]*\s+(\/|~|\$HOME)\/?(\*)?(\s|$)/, "this deletes a whole home or root folder"],
];

export function protectedBlocks(text) {
  return [...text.matchAll(/sdlc:protect-start[^\n]*\n([\s\S]*?)sdlc:protect-end/g)].map((m) => m[1]);
}

// Returns the reason to block, or null to allow.
export function verdict({ tool_name: tool, tool_input: input = {} }, readFile = (p) => fs.readFileSync(p, "utf8")) {
  if (tool === "Bash") {
    const hit = COMMANDS.find(([pattern]) => pattern.test(input.command ?? ""));
    return hit ? hit[1] : null;
  }
  const added = input.content ?? input.new_string ?? "";
  if (SECRETS.test(added)) return "the new content looks like a secret; load it from the environment instead";
  let before;
  try {
    before = readFile(input.file_path);
  } catch {
    return null; // a new file has nothing to protect
  }
  const blocks = protectedBlocks(before);
  if (!blocks.length) return null;
  let after;
  if (tool === "Write") {
    after = input.content ?? "";
  } else {
    const old = input.old_string ?? "";
    after = input.replace_all ? before.split(old).join(added) : before.replace(old, () => added);
  }
  const kept = protectedBlocks(after);
  return blocks.every((block) => kept.includes(block))
    ? null
    : "this changes a block marked sdlc:protect; leave it as it is or ask the user to remove the markers";
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  let event = null;
  try {
    event = JSON.parse(fs.readFileSync(0, "utf8"));
  } catch {
    process.exit(0); // never break a session over unreadable hook input
  }
  const reason = verdict(event);
  if (reason) {
    console.error(`Blocked by sdlc-factory guard: ${reason}.`);
    process.exit(2);
  }
}
