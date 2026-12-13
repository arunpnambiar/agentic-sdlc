# Supported tools

`npx -y --allow-git=root github:arunpnambiar/agentic-sdlc <tool>` (add `--global` for your user account).

| Tool | Name | Project folders | Skills | Agents | Commands |
| --- | --- | --- | --- | --- | --- |
| GitHub Copilot | `copilot` | `.github/` | yes | yes | as skills |
| Claude Code | `claude` | `.claude/` | yes | yes | as skills |
| OpenAI Codex | `codex` | `.agents/`, `.codex/` | yes | yes | as skills |
| Google Antigravity | `antigravity` | `.agents/` | yes | yes | as skills |
| Cursor | `cursor` | `.cursor/` | yes | yes | as skills |
| Gemini CLI (enterprise or paid API key) | `gemini` | `.gemini/` | yes | no | TOML |
| OpenCode | `opencode` | `.opencode/` | yes | no | as skills |
| Devin Desktop (formerly Windsurf) | `windsurf` | `.windsurf/` | yes | no | as skills |
| Kiro | `kiro` | `.kiro/` | yes | no | as skills |
| Command Code | `commandcode` | `.commandcode/` | yes | no | as skills |

With no tool named, the first four are installed. `all` installs every row.

**What has been checked:** the installer's file layout is covered by automated tests. Loading inside the
tools has only been checked for GitHub Copilot CLI (at v0.1, with a stand-in model). Every other row follows
the tool's documented folders and **has not been tried**. Please report what you find.

Useful options: `--list`, `--only debugging,code-review`, `--dry-run`, `--hooks`.

Any other agent that reads Markdown can use the files in `plugins/sdlc-factory/skills/` directly.
