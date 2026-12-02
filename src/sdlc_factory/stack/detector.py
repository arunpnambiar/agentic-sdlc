"""Dynamic tech-stack detection (zero hardcoding of the target stack).

Pipeline (deterministic, offline, < 1s on typical repos; no LLM involved):

  1. Inventory     - bounded walk, language share by file extension (vendored/build dirs skipped)
  2. Manifests     - locate build manifests -> one *component* per manifest directory
  3. Parse         - per-ecosystem parsers extract deps, versions, build tool, package manager
  4. Toolchain pins- .nvmrc/.python-version/.tool-versions/.sdkmanrc/global.json/rust-toolchain...
  5. Frameworks    - dependency -> framework catalog (web/ui/orm/messaging/test)
  6. Infra & CI    - Dockerfile, compose, k8s/helm, terraform, serverless, workflows
  7. Architecture  - monorepo/workspaces, hexagonal/clean layering, event-driven, serverless
  8. Confidence    - evidence-weighted score; < threshold -> orchestrator asks a human

The result (``StackProfile``) is the only thing downstream skills know about the stack; they load
conventions for it (see ``conventions.py``) and live docs via Context7 for exact versions.
"""

from __future__ import annotations

import json
import os
import re
import tomllib
import xml.etree.ElementTree as ET
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field

from sdlc_factory.core.errors import StackDetectionError

SKIP_DIRS = {
    ".git",
    "node_modules",
    "target",
    "build",
    "dist",
    ".venv",
    "venv",
    "__pycache__",
    ".gradle",
    ".idea",
    ".next",
    "vendor",
    ".terraform",
    "coverage",
    ".mypy_cache",
    ".pytest_cache",
    "out",
    "bin",
    "obj",
    ".dart_tool",
    "Pods",
}
EXT_LANG = {
    ".java": "java",
    ".kt": "kotlin",
    ".kts": "kotlin",
    ".scala": "scala",
    ".groovy": "groovy",
    ".py": "python",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".js": "javascript",
    ".jsx": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".go": "go",
    ".rs": "rust",
    ".cs": "csharp",
    ".php": "php",
    ".rb": "ruby",
    ".swift": "swift",
    ".dart": "dart",
    ".ex": "elixir",
    ".exs": "elixir",
    ".vue": "vue",
    ".svelte": "svelte",
    ".sql": "sql",
}
MANIFESTS = {
    "pom.xml": "maven",
    "build.gradle": "gradle",
    "build.gradle.kts": "gradle",
    "package.json": "npm",
    "pyproject.toml": "python",
    "requirements.txt": "python",
    "go.mod": "go",
    "Cargo.toml": "cargo",
    "composer.json": "composer",
    "Gemfile": "bundler",
    "pubspec.yaml": "pub",
    "mix.exs": "mix",
}
# dependency token -> (framework, category). Matched against normalized dependency names.
FRAMEWORKS: dict[str, tuple[str, str]] = {
    "spring-boot": ("spring-boot", "web"),
    "spring-boot-starter-webflux": ("spring-webflux", "web"),
    "spring-cloud": ("spring-cloud", "platform"),
    "quarkus": ("quarkus", "web"),
    "micronaut": ("micronaut", "web"),
    "spring-kafka": ("kafka", "messaging"),
    "kafka-clients": ("kafka", "messaging"),
    "spring-boot-starter-amqp": ("rabbitmq", "messaging"),
    "hibernate-core": ("hibernate", "orm"),
    "spring-boot-starter-data-jpa": ("jpa", "orm"),
    "junit-jupiter": ("junit5", "test"),
    "spring-boot-starter-test": ("junit5", "test"),
    "testcontainers": ("testcontainers", "test"),
    "resilience4j": ("resilience4j", "resilience"),
    "spring-ai": ("spring-ai", "ai"),
    "next": ("nextjs", "web"),
    "react": ("react", "ui"),
    "vue": ("vue", "ui"),
    "@angular/core": ("angular", "ui"),
    "svelte": ("svelte", "ui"),
    "@sveltejs/kit": ("sveltekit", "web"),
    "nuxt": ("nuxt", "web"),
    "@nestjs/core": ("nestjs", "web"),
    "express": ("express", "web"),
    "fastify": ("fastify", "web"),
    "hono": ("hono", "web"),
    "prisma": ("prisma", "orm"),
    "@prisma/client": ("prisma", "orm"),
    "drizzle-orm": ("drizzle", "orm"),
    "typeorm": ("typeorm", "orm"),
    "kafkajs": ("kafka", "messaging"),
    "jest": ("jest", "test"),
    "vitest": ("vitest", "test"),
    "@playwright/test": ("playwright", "test"),
    "cypress": ("cypress", "test"),
    "tailwindcss": ("tailwind", "ui"),
    "fastapi": ("fastapi", "web"),
    "django": ("django", "web"),
    "flask": ("flask", "web"),
    "litestar": ("litestar", "web"),
    "sqlalchemy": ("sqlalchemy", "orm"),
    "pydantic": ("pydantic", "lib"),
    "celery": ("celery", "messaging"),
    "pytest": ("pytest", "test"),
    "langgraph": ("langgraph", "ai"),
    "github.com/gin-gonic/gin": ("gin", "web"),
    "github.com/labstack/echo": ("echo", "web"),
    "github.com/gofiber/fiber": ("fiber", "web"),
    "google.golang.org/grpc": ("grpc", "rpc"),
    "axum": ("axum", "web"),
    "actix-web": ("actix-web", "web"),
    "tokio": ("tokio", "runtime"),
    "laravel/framework": ("laravel", "web"),
    "symfony/framework-bundle": ("symfony", "web"),
    "rails": ("rails", "web"),
    "flutter": ("flutter", "ui"),
    "microsoft.aspnetcore": ("aspnetcore", "web"),
    "microsoft.entityframeworkcore": ("efcore", "orm"),
}


# tokens whose artifacts come as families (resilience4j-spring-boot3, spring-cloud-starter-gateway, ...)
PREFIX_FAMILIES = {
    "resilience4j",
    "spring-cloud",
    "spring-ai",
    "quarkus",
    "micronaut",
    "testcontainers",
    "junit-jupiter",
    "hibernate",
    "spring-kafka",
    "opentelemetry",
}


class Evidence(BaseModel):
    path: str
    signal: str
    weight: float = 1.0


class Framework(BaseModel):
    name: str
    category: str
    version: str | None = None


class Component(BaseModel):
    path: str
    ecosystem: str
    language: str
    language_version: str | None = None
    build_tool: str | None = None
    package_manager: str | None = None
    frameworks: list[Framework] = Field(default_factory=list)
    dependencies: dict[str, str | None] = Field(default_factory=dict)

    def has(self, framework: str) -> bool:
        return any(f.name == framework for f in self.frameworks)

    @property
    def test_frameworks(self) -> list[str]:
        return [f.name for f in self.frameworks if f.category == "test"]


class StackProfile(BaseModel):
    root: str
    primary_language: str | None
    languages: dict[str, float]
    components: list[Component]
    infra: list[str] = Field(default_factory=list)
    ci: list[str] = Field(default_factory=list)
    architecture_hints: list[str] = Field(default_factory=list)
    monorepo: bool = False
    toolchain_pins: dict[str, str] = Field(default_factory=dict)
    confidence: float
    evidence: list[Evidence] = Field(default_factory=list)

    def summary(self) -> str:
        def fw(c: Component) -> str:
            return ", ".join(f.name + (" " + f.version if f.version else "") for f in c.frameworks)

        comps = "; ".join(
            f"{c.path or '.'}: {c.language}{' ' + c.language_version if c.language_version else ''}"
            f" [{c.build_tool or c.ecosystem}] {fw(c)}"
            for c in self.components
        )
        return (
            f"primary={self.primary_language} monorepo={self.monorepo} confidence={self.confidence:.2f} | "
            f"{comps} | infra={','.join(self.infra)} ci={','.join(self.ci)} arch={','.join(self.architecture_hints)}"
        )


class StackDetector:
    def __init__(self, *, max_files: int = 60_000, max_depth: int = 8) -> None:
        self.max_files = max_files
        self.max_depth = max_depth
        self._root = Path("/")

    def detect(self, root: str | Path) -> StackProfile:
        root = Path(root).resolve()
        self._root = root
        if not root.is_dir():
            raise StackDetectionError(f"not a directory: {root}")
        files = self._inventory(root)
        evidence: list[Evidence] = []
        lang_counts = Counter(EXT_LANG[p.suffix] for p in files if p.suffix in EXT_LANG and p.suffix != ".sql")
        total = sum(lang_counts.values()) or 1
        languages = {k: round(v / total, 3) for k, v in lang_counts.most_common()}

        components = self._components(root, files, evidence)
        pins = self._toolchain_pins(root, evidence)
        for c in components:
            self._apply_pins(c, pins)
        infra, ci = self._infra(root, files, evidence)
        arch = self._architecture(root, files, components)
        monorepo = len({c.path for c in components}) > 1 or "workspaces" in arch

        primary = None
        if components:
            weights: dict[str, float] = {}
            for c in components:
                weights[c.language] = weights.get(c.language, 0.0) + 1 + languages.get(c.language, 0) * 5
            primary = max(weights, key=lambda k: weights[k])
        elif languages:
            primary = next(iter(languages))

        confidence = self._confidence(components, languages, evidence)
        return StackProfile(
            root=str(root),
            primary_language=primary,
            languages=languages,
            components=components,
            infra=infra,
            ci=ci,
            architecture_hints=arch,
            monorepo=monorepo,
            toolchain_pins=pins,
            confidence=confidence,
            evidence=evidence,
        )

    # 1 ------------------------------------------------------------------------------------------
    def _inventory(self, root: Path) -> list[Path]:
        out: list[Path] = []
        root_depth = len(root.parts)
        for dirpath, dirnames, filenames in os.walk(root):
            depth = len(Path(dirpath).parts) - root_depth
            dirnames[:] = [d for d in dirnames if (d not in SKIP_DIRS and not d.startswith(".")) or d in {".github"}]
            if depth >= self.max_depth:
                dirnames[:] = []
            for f in filenames:
                out.append(Path(dirpath, f))
                if len(out) >= self.max_files:
                    return out
        return out

    # 2+3+5 --------------------------------------------------------------------------------------
    def _components(self, root: Path, files: list[Path], ev: list[Evidence]) -> list[Component]:
        by_dir: dict[Path, list[Path]] = {}
        for f in files:
            if f.name in MANIFESTS or f.suffix == ".csproj":
                by_dir.setdefault(f.parent, []).append(f)
        comps: list[Component] = []
        for d, manifests in sorted(by_dir.items()):
            names = {m.name for m in manifests}
            rel = str(d.relative_to(root)) if d != root else ""
            # Gradle sub-project without its own build file content of interest is still a component.
            for m in sorted(manifests, key=lambda p: p.name):
                if m.name == "requirements.txt" and "pyproject.toml" in names:
                    continue
                if m.name == "build.gradle" and "build.gradle.kts" in names:
                    continue
                if m.name == "package.json" and self._is_tooling_only_package(m, names):
                    continue
                try:
                    comp = self._parse(m, rel, d)
                except (ValueError, OSError, ET.ParseError, tomllib.TOMLDecodeError, json.JSONDecodeError) as e:
                    ev.append(Evidence(path=str(m.relative_to(root)), signal=f"unparseable manifest: {e}", weight=-0.5))
                    continue
                if comp:
                    ev.append(Evidence(path=str(m.relative_to(root)), signal=f"manifest:{comp.ecosystem}", weight=2))
                    comps.append(comp)
        return comps

    @staticmethod
    def _is_tooling_only_package(m: Path, siblings: set[str]) -> bool:
        """A package.json with no runtime deps that is a workspace root, or sits next to another ecosystem's
        manifest (lint/husky tooling), is not a deployable component."""
        data = json.loads(m.read_text(encoding="utf-8"))
        if data.get("dependencies"):
            return False
        workspace_root = "workspaces" in data or (m.parent / "pnpm-workspace.yaml").exists()
        beside_other = bool(
            siblings & {"pom.xml", "build.gradle", "build.gradle.kts", "pyproject.toml", "go.mod", "Cargo.toml"}
        )
        return workspace_root or beside_other

    def _parse(self, m: Path, rel: str, d: Path) -> Component | None:
        parsers: dict[str, Callable[[Path, str, Path], Component | None]] = {
            "pom.xml": self._maven,
            "build.gradle": self._gradle,
            "build.gradle.kts": self._gradle,
            "package.json": self._npm,
            "pyproject.toml": self._pyproject,
            "requirements.txt": self._requirements,
            "go.mod": self._gomod,
            "Cargo.toml": self._cargo,
            "composer.json": self._composer,
            "Gemfile": self._gemfile,
            "pubspec.yaml": self._pubspec,
        }
        parser = parsers.get(m.name)
        if m.suffix == ".csproj":
            parser = self._csproj
        return parser(m, rel, d) if parser else None

    @staticmethod
    def _frameworks(deps: dict[str, str | None]) -> list[Framework]:
        found: dict[str, Framework] = {}
        for dep, ver in deps.items():
            key = dep.lower()
            for needle, (fw, cat) in FRAMEWORKS.items():
                hit = (
                    key == needle
                    or key.endswith(":" + needle)
                    or key.startswith(needle + "-starter")
                    or (needle in PREFIX_FAMILIES and key.startswith(needle + "-"))
                    or (needle.startswith("github.com/") and key.startswith(needle))
                    or (needle.startswith("microsoft.") and key.startswith(needle))
                )
                if needle == "spring-boot" and "spring-boot" in key and "test" not in key:
                    hit = True
                if not hit:
                    continue
                v = _clean_version(ver)
                if fw not in found or (found[fw].version is None and v):  # prefer a versioned hit
                    found[fw] = Framework(name=fw, category=cat, version=v)
        return sorted(found.values(), key=lambda f: (f.category, f.name))

    def _maven(self, m: Path, rel: str, d: Path) -> Component:
        tree = ET.parse(m)  # noqa: S314
        ns = {"m": tree.getroot().tag.split("}")[0].strip("{")} if "}" in tree.getroot().tag else {}

        def q(path: str) -> str:
            return "m:" + path.replace("/", "/m:") if ns else path

        r = tree.getroot()
        props = {el.tag.split("}")[-1]: (el.text or "").strip() for el in r.findall(q("properties") + "/*", ns)}
        deps: dict[str, str | None] = {}
        parent_a = r.findtext(q("parent/artifactId"), default="", namespaces=ns)
        parent_v = r.findtext(q("parent/version"), default="", namespaces=ns)
        if parent_a:
            deps[parent_a] = parent_v
        for dep in r.findall(q("dependencies/dependency"), ns) + r.findall(
            q("dependencyManagement/dependencies/dependency"), ns
        ):
            a = dep.findtext(q("artifactId"), default="", namespaces=ns)
            v = dep.findtext(q("version"), default=None, namespaces=ns)
            deps[a] = _resolve_prop(v, props)
        if parent_a == "spring-boot-starter-parent":
            deps["spring-boot"] = parent_v
        java = props.get("java.version") or props.get("maven.compiler.release") or props.get("maven.compiler.source")
        lang = "kotlin" if any("kotlin" in k for k in deps) else "java"
        wrapper = (d / "mvnw").exists()
        return Component(
            path=rel,
            ecosystem="jvm",
            language=lang,
            language_version=java,
            build_tool="maven-wrapper" if wrapper else "maven",
            dependencies=deps,
            frameworks=self._frameworks(deps),
        )

    def _gradle(self, m: Path, rel: str, d: Path) -> Component:
        text = m.read_text(encoding="utf-8")
        deps: dict[str, str | None] = {}
        for _g, a, v in re.findall(r"""['"]([\w.\-]+):([\w.\-]+)(?::([\w.\-]+))?['"]""", text):
            deps[a] = v or None
        for pid, ver in re.findall(
            r"""id\s*\(?\s*['"]([\w.\-]+)['"]\s*\)?\s*version\s*\(?\s*['"]([\w.\-]+)['"]""", text
        ):
            if pid == "org.springframework.boot":
                deps["spring-boot"] = ver
        tool = re.search(r"JavaLanguageVersion\.of\((\d+)\)", text) or re.search(
            r"(?:sourceCompatibility|jvmTarget)\s*=\s*['\"]?(?:JavaVersion\.VERSION_)?(\d+)", text
        )
        lang = "kotlin" if m.name.endswith(".kts") and "kotlin(" in text else "java"
        wrapper = (d / "gradlew").exists() or (d.parent / "gradlew").exists()
        return Component(
            path=rel,
            ecosystem="jvm",
            language=lang,
            language_version=tool.group(1) if tool else None,
            build_tool="gradle-wrapper" if wrapper else "gradle",
            dependencies=deps,
            frameworks=self._frameworks(deps),
        )

    def _npm(self, m: Path, rel: str, d: Path) -> Component:
        data = json.loads(m.read_text(encoding="utf-8"))
        deps: dict[str, str | None] = {**(data.get("devDependencies") or {}), **(data.get("dependencies") or {})}
        pm = (data.get("packageManager") or "").split("@")[0] or None
        for anc in [d, *d.parents]:  # monorepo: lockfile / packageManager live at the workspace root
            if pm is None and anc != d and (anc / "package.json").is_file():
                root_pm = json.loads((anc / "package.json").read_text(encoding="utf-8")).get("packageManager")
                pm = (root_pm or "").split("@")[0] or None
            for lock, name in (
                ("pnpm-lock.yaml", "pnpm"),
                ("pnpm-workspace.yaml", "pnpm"),
                ("yarn.lock", "yarn"),
                ("bun.lock", "bun"),
                ("bun.lockb", "bun"),
                ("package-lock.json", "npm"),
            ):
                if pm is None and (anc / lock).exists():
                    pm = name
            if pm is not None or anc == self._root:
                break
        lang = "typescript" if "typescript" in deps or (d / "tsconfig.json").exists() else "javascript"
        engines = (data.get("engines") or {}).get("node")
        return Component(
            path=rel,
            ecosystem="node",
            language=lang,
            language_version=_clean_version(engines),
            build_tool=pm or "npm",
            package_manager=pm or "npm",
            dependencies=deps,
            frameworks=self._frameworks(deps),
        )

    def _pyproject(self, m: Path, rel: str, d: Path) -> Component:
        data = tomllib.loads(m.read_text(encoding="utf-8"))
        proj = data.get("project", {})
        deps: dict[str, str | None] = {}
        for spec in (
            proj.get("dependencies", [])
            + [x for g in (proj.get("optional-dependencies") or {}).values() for x in g]
            + [x for g in (data.get("dependency-groups") or {}).values() for x in g if isinstance(x, str)]
        ):
            name, ver = _split_pep508(spec)
            deps[name] = ver
        poetry = data.get("tool", {}).get("poetry", {})
        for name, ver in {
            **poetry.get("dependencies", {}),
            **poetry.get("group", {}).get("dev", {}).get("dependencies", {}),
        }.items():
            if name.lower() != "python":
                deps[name.lower()] = ver if isinstance(ver, str) else None
        pyver = proj.get("requires-python") or poetry.get("dependencies", {}).get("python")
        pm = "uv" if (d / "uv.lock").exists() else "poetry" if poetry else "pdm" if (d / "pdm.lock").exists() else "pip"
        return Component(
            path=rel,
            ecosystem="python",
            language="python",
            language_version=_clean_version(pyver),
            build_tool=pm,
            package_manager=pm,
            dependencies=deps,
            frameworks=self._frameworks(deps),
        )

    def _requirements(self, m: Path, rel: str, d: Path) -> Component:
        deps = dict(
            _split_pep508(line)
            for line in m.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.lstrip().startswith(("#", "-"))
        )
        return Component(
            path=rel,
            ecosystem="python",
            language="python",
            build_tool="pip",
            package_manager="pip",
            dependencies=deps,
            frameworks=self._frameworks(deps),
        )

    def _gomod(self, m: Path, rel: str, d: Path) -> Component:
        text = m.read_text(encoding="utf-8")
        go = re.search(r"^go\s+([\d.]+)", text, re.M)
        deps = {mod: ver for mod, ver in re.findall(r"^\s*([\w.\-/]+\.[\w.\-/]+)\s+(v[\w.\-+]+)", text, re.M)}
        return Component(
            path=rel,
            ecosystem="go",
            language="go",
            language_version=go.group(1) if go else None,
            build_tool="go",
            package_manager="go",
            dependencies=deps,
            frameworks=self._frameworks(deps),
        )

    def _cargo(self, m: Path, rel: str, d: Path) -> Component | None:
        data = tomllib.loads(m.read_text(encoding="utf-8"))
        if "package" not in data and "workspace" in data:
            return None  # virtual workspace manifest; members are their own components
        deps = {
            k: (v if isinstance(v, str) else (v.get("version") if isinstance(v, dict) else None))
            for k, v in {**data.get("dependencies", {}), **data.get("dev-dependencies", {})}.items()
        }
        ed = data.get("package", {}).get("rust-version") or data.get("package", {}).get("edition")
        return Component(
            path=rel,
            ecosystem="rust",
            language="rust",
            language_version=str(ed) if ed else None,
            build_tool="cargo",
            package_manager="cargo",
            dependencies=deps,
            frameworks=self._frameworks(deps),
        )

    def _composer(self, m: Path, rel: str, d: Path) -> Component:
        data = json.loads(m.read_text(encoding="utf-8"))
        deps = {**data.get("require-dev", {}), **data.get("require", {})}
        return Component(
            path=rel,
            ecosystem="php",
            language="php",
            language_version=_clean_version(deps.pop("php", None)),
            build_tool="composer",
            package_manager="composer",
            dependencies=deps,
            frameworks=self._frameworks(deps),
        )

    def _gemfile(self, m: Path, rel: str, d: Path) -> Component:
        deps = {
            g: v or None
            for g, v in re.findall(
                r"""^\s*gem\s+['"]([\w\-]+)['"](?:\s*,\s*['"]([^'"]+)['"])?""", m.read_text(encoding="utf-8"), re.M
            )
        }
        return Component(
            path=rel,
            ecosystem="ruby",
            language="ruby",
            build_tool="bundler",
            package_manager="bundler",
            dependencies=deps,
            frameworks=self._frameworks(deps),
        )

    def _pubspec(self, m: Path, rel: str, d: Path) -> Component:
        data = yaml.safe_load(m.read_text(encoding="utf-8")) or {}
        deps = {
            k: (v if isinstance(v, str) else None)
            for k, v in {**(data.get("dev_dependencies") or {}), **(data.get("dependencies") or {})}.items()
        }
        return Component(
            path=rel,
            ecosystem="dart",
            language="dart",
            language_version=_clean_version((data.get("environment") or {}).get("sdk")),
            build_tool="flutter" if "flutter" in deps else "dart",
            package_manager="pub",
            dependencies=deps,
            frameworks=self._frameworks(deps),
        )

    def _csproj(self, m: Path, rel: str, d: Path) -> Component:
        root = ET.parse(m).getroot()  # noqa: S314
        tfm = root.findtext(".//TargetFramework") or root.findtext(".//TargetFrameworks")
        deps = {r.get("Include", ""): r.get("Version") for r in root.iter("PackageReference")}
        if root.get("Sdk", "").startswith("Microsoft.NET.Sdk.Web"):
            deps["Microsoft.AspNetCore"] = None
        return Component(
            path=rel,
            ecosystem="dotnet",
            language="csharp",
            language_version=tfm,
            build_tool="dotnet",
            package_manager="nuget",
            dependencies=deps,
            frameworks=self._frameworks(deps),
        )

    # 4 ------------------------------------------------------------------------------------------
    @staticmethod
    def _toolchain_pins(root: Path, ev: list[Evidence]) -> dict[str, str]:
        pins: dict[str, str] = {}
        simple = {
            ".nvmrc": "node",
            ".node-version": "node",
            ".python-version": "python",
            ".java-version": "java",
            ".ruby-version": "ruby",
            ".go-version": "go",
        }
        for f, tool in simple.items():
            p = root / f
            if p.is_file():
                pins[tool] = p.read_text(encoding="utf-8").strip().lstrip("v").splitlines()[0]
                ev.append(Evidence(path=f, signal=f"pin:{tool}={pins[tool]}"))
        tv = root / ".tool-versions"
        if tv.is_file():
            for line in tv.read_text(encoding="utf-8").splitlines():
                parts = line.split()
                if len(parts) >= 2 and not parts[0].startswith("#"):
                    pins.setdefault({"nodejs": "node"}.get(parts[0], parts[0]), parts[1])
        sdk = root / ".sdkmanrc"
        if sdk.is_file():
            m = re.search(r"^java=(\d+)", sdk.read_text(encoding="utf-8"), re.M)
            if m:
                pins.setdefault("java", m.group(1))
        gj = root / "global.json"
        if gj.is_file():
            pins.setdefault("dotnet", json.loads(gj.read_text(encoding="utf-8")).get("sdk", {}).get("version", ""))
        for rt in ("rust-toolchain.toml", "rust-toolchain"):
            p = root / rt
            if p.is_file():
                m = re.search(r'channel\s*=\s*"([^"]+)"', p.read_text(encoding="utf-8"))
                pins.setdefault("rust", m.group(1) if m else p.read_text(encoding="utf-8").strip())
        return pins

    @staticmethod
    def _apply_pins(c: Component, pins: dict[str, str]) -> None:
        key = {
            "jvm": "java",
            "node": "node",
            "python": "python",
            "go": "go",
            "rust": "rust",
            "dotnet": "dotnet",
            "ruby": "ruby",
        }.get(c.ecosystem)
        if key and key in pins and (c.language_version is None or key == "node"):
            c.language_version = pins[key]

    # 6 ------------------------------------------------------------------------------------------
    @staticmethod
    def _infra(root: Path, files: list[Path], ev: list[Evidence]) -> tuple[list[str], list[str]]:
        infra: set[str] = set()
        ci: set[str] = set()
        for f in files:
            rel = f.relative_to(root).as_posix()
            n = f.name
            if n == "Dockerfile" or n.endswith(".Dockerfile") or n == "Containerfile":
                infra.add("docker")
            elif n in {"docker-compose.yml", "docker-compose.yaml", "compose.yaml", "compose.yml"}:
                infra.add("compose")
            elif n == "Chart.yaml":
                infra.add("helm")
            elif n == "kustomization.yaml":
                infra.add("kustomize")
            elif f.suffix == ".tf":
                infra.add("terraform")
            elif n in {"serverless.yml", "serverless.yaml"}:
                infra.add("serverless-framework")
            elif n == "template.yaml" and "AWS::Serverless" in _head(f):
                infra.add("aws-sam")
            elif n == "cdk.json":
                infra.add("aws-cdk")
            elif rel.startswith(".github/workflows/") and f.suffix in {".yml", ".yaml"}:
                ci.add("github-actions")
            elif n == ".gitlab-ci.yml":
                ci.add("gitlab-ci")
            elif n == "Jenkinsfile":
                ci.add("jenkins")
            elif n == "azure-pipelines.yml":
                ci.add("azure-pipelines")
            elif f.suffix in {".yaml", ".yml"} and "apiVersion:" in _head(f) and "kind:" in _head(f):
                infra.add("kubernetes")
        for x in sorted(infra | ci):
            ev.append(Evidence(path=".", signal=f"infra:{x}", weight=0.5))
        return sorted(infra), sorted(ci)

    # 7 ------------------------------------------------------------------------------------------
    @staticmethod
    def _architecture(root: Path, files: list[Path], comps: list[Component]) -> list[str]:
        hints: set[str] = set()
        dirs = {p.name.lower() for f in files for p in f.relative_to(root).parents if p.name}
        if {"domain", "application", "infrastructure"} <= dirs or {"ports", "adapters"} <= dirs:
            hints.add("hexagonal/clean-architecture")
        if {"controller", "service", "repository"} <= dirs or {"controllers", "services", "repositories"} <= dirs:
            hints.add("layered")
        pkg = root / "package.json"
        if pkg.is_file() and "workspaces" in json.loads(pkg.read_text(encoding="utf-8")):
            hints.add("workspaces")
        if any((root / f).exists() for f in ("pnpm-workspace.yaml", "nx.json", "turbo.json", "lerna.json")):
            hints.add("workspaces")
        if any(f.category == "messaging" for c in comps for f in c.frameworks):
            hints.add("event-driven")
        if any(f.name in {"grpc"} for c in comps for f in c.frameworks) or any(f.suffix == ".proto" for f in files):
            hints.add("grpc")
        if len([c for c in comps if any(fw.category == "web" for fw in c.frameworks)]) >= 2:
            hints.add("microservices")
        if any(f.name in {"openapi.yaml", "openapi.yml", "openapi.json", "swagger.json"} for f in files):
            hints.add("openapi-contract")
        if any(f.suffix in {".graphql", ".gql"} for f in files):
            hints.add("graphql")
        return sorted(hints)

    @staticmethod
    def _confidence(comps: list[Component], languages: dict[str, float], ev: list[Evidence]) -> float:
        if not comps:
            return 0.3 if languages else 0.0
        score = 0.55
        score += min(0.2, 0.1 * len(comps))
        score += 0.1 if any(c.frameworks for c in comps) else 0
        score += 0.1 if any(c.language_version for c in comps) else 0
        score += 0.05 if all(languages.get(c.language, 0) > 0 or c.language == "kotlin" for c in comps) else -0.1
        score += sum(e.weight for e in ev if e.weight < 0) * 0.1
        return round(max(0.0, min(1.0, score)), 2)


def _head(p: Path, n: int = 2048) -> str:
    try:
        with p.open("r", encoding="utf-8", errors="ignore") as fh:
            return fh.read(n)
    except OSError:
        return ""


def _clean_version(v: Any) -> str | None:
    if not isinstance(v, str) or not v.strip():
        return None
    m = re.search(r"\d+(?:\.\d+){0,2}", v)
    return m.group(0) if m else None


def _resolve_prop(v: str | None, props: dict[str, str]) -> str | None:
    if v and v.startswith("${") and v.endswith("}"):
        return props.get(v[2:-1])
    return v


def _split_pep508(spec: str) -> tuple[str, str | None]:
    m = re.match(r"\s*([A-Za-z0-9_.\-]+)(?:\[[^\]]*\])?\s*(.*)", spec)
    if not m:
        return spec.strip().lower(), None
    return m.group(1).lower().replace("_", "-"), _clean_version(m.group(2))
