"""Convention packs: per-stack idioms + verification commands, loaded *after* detection.

Packs live in ``conventions/*.yaml`` and are matched against each detected ``Component`` by
ecosystem / language / frameworks / build tool, most specific (highest ``priority``) first,
with ``generic.yaml`` as the fallback. Adding a new stack = dropping in a YAML file.
"""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel, Field

from sdlc_factory.core.errors import ConfigError
from sdlc_factory.stack.detector import Component


class Match(BaseModel):
    ecosystem: str | None = None
    languages: list[str] | None = None
    frameworks_any: list[str] | None = None
    build_tools: list[str] | None = None

    def score(self, c: Component) -> int:
        s = 0
        if self.ecosystem:
            if self.ecosystem != c.ecosystem:
                return -1
            s += 1
        if self.languages:
            if c.language not in self.languages:
                return -1
            s += 1
        if self.build_tools:
            if (c.build_tool or "") not in self.build_tools:
                return -1
            s += 1
        if self.frameworks_any:
            if not any(c.has(f) for f in self.frameworks_any):
                return -1
            s += 2
        return s


class Gate(BaseModel):
    name: str
    cmd: list[str]
    required: bool = True
    timeout_s: int = 900


class ConventionPack(BaseModel):
    id: str
    priority: int = 0
    match: Match = Field(default_factory=Match)
    gates: list[Gate] = Field(default_factory=list)  # ordered cheapest -> most expensive
    idioms: list[str] = Field(default_factory=list)
    layout: dict[str, str] = Field(default_factory=dict)
    logging: str = ""
    error_handling: str = ""
    testing: str = ""
    docs_libraries: list[str] = Field(default_factory=list)  # Context7 queries to ground generation

    def prompt_block(self) -> str:
        lines = [f"## Conventions ({self.id})"]
        lines += [f"- {i}" for i in self.idioms]
        if self.layout:
            lines.append("Layout: " + "; ".join(f"{k} -> {v}" for k, v in self.layout.items()))
        for title, body in (("Logging", self.logging), ("Errors", self.error_handling), ("Testing", self.testing)):
            if body:
                lines.append(f"{title}: {body}")
        lines.append("Verification gates: " + " -> ".join(g.name for g in self.gates))
        return "\n".join(lines)


class ConventionRegistry:
    def __init__(self, packs: list[ConventionPack]) -> None:
        if not any(p.id == "generic" for p in packs):
            raise ConfigError("conventions/generic.yaml (fallback pack) is required")
        self.packs = sorted(packs, key=lambda p: -p.priority)

    @classmethod
    def load(cls, directory: str | Path) -> ConventionRegistry:
        packs = []
        for f in sorted(Path(directory).glob("*.yaml")):
            try:
                packs.append(ConventionPack.model_validate(yaml.safe_load(f.read_text(encoding="utf-8"))))
            except (yaml.YAMLError, ValueError) as exc:
                raise ConfigError(f"invalid convention pack {f.name}: {exc}") from exc
        return cls(packs)

    def resolve(self, component: Component) -> ConventionPack:
        best: tuple[int, int, ConventionPack] | None = None
        for p in self.packs:
            s = p.match.score(component)
            if s < 0:
                continue
            key = (s, p.priority, p)
            if best is None or key[:2] > best[:2]:
                best = key
        assert best is not None  # generic matches everything
        return best[2]
