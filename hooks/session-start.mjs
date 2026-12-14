#!/usr/bin/env node
// Claude Code SessionStart hook: tells a new session how to pick an SDLC Factory skill.

const context = [
  "SDLC Factory skills are installed. Before starting work, pick the matching skill:",
  "vague idea -> sdlc-idea-refinement; unclear ask -> sdlc-requirements-interview; new work -> sdlc-specification",
  "then sdlc-task-planning; building -> sdlc-incremental-delivery; failure -> sdlc-debugging;",
  "before merge -> sdlc-code-review; before release -> sdlc-shipping-launch. When unsure -> sdlc-skill-routing.",
  "A whole ticket -> sdlc-job (team, independent review, delivery gate).",
  "No docs/baseline/ yet -> sdlc-baseline-docs first. Change code only under a plan the user approved (tasks/plan.md).",
].join("\n");

process.stdout.write(`${JSON.stringify({ hookSpecificOutput: { hookEventName: "SessionStart", additionalContext: context } })}\n`);
