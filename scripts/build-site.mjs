#!/usr/bin/env node
// Builds a static, searchable catalog of skills, commands and agents into site/ (not committed).

import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { parse } from "yaml";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const OUT = path.join(ROOT, "site");
const read = (file) => fs.readFileSync(path.join(ROOT, file), "utf8").replace(/\r\n/g, "\n");
const escape = (text) => String(text).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);

const pkg = JSON.parse(read("package.json"));
const repo = pkg.repository.url.replace(/^git\+/, "").replace(/\.git$/, "");
const install = `npx -y --allow-git=root github:${repo.split("github.com/")[1]}`;
const skills = fs.readdirSync(path.join(ROOT, "skills"))
  .filter((id) => !id.startsWith("_"))
  .sort()
  .map((id) => ({ id, ...parse(read(`skills/${id}/skill.yaml`)) }));
const config = parse(read("skills/_orchestrator/plugin.yaml"));

const card = (title, text, href) =>
  `<li class="card"><a href="${escape(href)}"><h3>${escape(title)}</h3></a><p>${escape(text)}</p></li>`;
const section = (id, title, cards) => `<section id="${id}"><h2>${title} (${cards.length})</h2><ul>${cards.join("")}</ul></section>`;
const description = `${skills.length} software delivery skills for AI coding agents, each with checks a machine can run.`;

const html = `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>SDLC Factory: agent skills with proof</title>
<meta name="description" content="${escape(description)}">
<meta property="og:title" content="SDLC Factory: agent skills with proof">
<meta property="og:description" content="${escape(description)}">
<meta property="og:type" content="website">
<meta property="og:url" content="${escape(pkg.homepage)}">
<meta property="og:image" content="${escape(pkg.homepage)}social-preview.png">
<meta name="twitter:card" content="summary_large_image">
<style>
:root{color-scheme:light dark;--line:#8884}
body{font:16px/1.55 system-ui,sans-serif;max-width:68rem;margin:0 auto;padding:2rem 1rem}
h1{font-size:2.2rem;margin:0 0 .3rem}
code{display:block;padding:.8rem;border:1px solid var(--line);border-radius:8px;overflow-x:auto}
input{width:100%;box-sizing:border-box;padding:.7rem;font:inherit;margin:1.5rem 0}
ul{list-style:none;padding:0;display:grid;grid-template-columns:repeat(auto-fill,minmax(17rem,1fr));gap:.8rem}
.card{border:1px solid var(--line);border-radius:10px;padding:.9rem}
.card h3{margin:0 0 .3rem;font-size:1rem}
.card p{margin:0;font-size:.9rem;opacity:.85}
</style>
</head>
<body>
<h1>SDLC Factory</h1>
<p>${escape(description)}</p>
<code>${escape(install)}</code>
<p><a href="${escape(repo)}">Source and documentation on GitHub</a></p>
<input type="search" id="q" placeholder="Search skills, commands and agents" aria-label="Search">
${section("skills", "Skills", skills.map((s) => card(`sdlc-${s.id}`, s.description, `${repo}/blob/main/skills/${s.id}/SKILL.md`)))}
${section("commands", "Commands", Object.entries(config.commands).map(([n, c]) => card(`/sdlc-${n}`, c.title, `${repo}/blob/main/plugins/sdlc-factory/skills/sdlc-${n}/SKILL.md`)))}
${section("agents", "Agents", Object.entries(config.agents).map(([n, a]) => card(n, a.description, `${repo}/blob/main/plugins/sdlc-factory/agents/${n}.agent.md`)))}
<script>
document.getElementById("q").addEventListener("input", (e) => {
  const q = e.target.value.toLowerCase();
  for (const card of document.querySelectorAll(".card")) card.hidden = !card.textContent.toLowerCase().includes(q);
});
</script>
</body>
</html>
`;

fs.mkdirSync(OUT, { recursive: true });
fs.writeFileSync(path.join(OUT, "index.html"), html);
fs.writeFileSync(path.join(OUT, "robots.txt"), `User-agent: *\nAllow: /\nSitemap: ${pkg.homepage}sitemap.xml\n`);
fs.writeFileSync(path.join(OUT, "sitemap.xml"),
  `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>${pkg.homepage}</loc></url></urlset>\n`);
fs.writeFileSync(path.join(OUT, "llms.txt"), [`# SDLC Factory`, "", `> ${description}`, "", `Install: \`${install}\``, "",
  "## Skills", ...skills.map((s) => `- [${s.id}](${repo}/blob/main/skills/${s.id}/SKILL.md): ${s.description}`), ""].join("\n"));
const image = path.join(ROOT, "docs", "social-preview.png");
if (fs.existsSync(image)) fs.copyFileSync(image, path.join(OUT, "social-preview.png"));
console.log(`site: ${skills.length} skills`);
