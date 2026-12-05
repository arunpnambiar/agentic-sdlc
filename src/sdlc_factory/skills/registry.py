"""Skill registry: discovers ``skills/<id>/skill.yaml`` manifests at startup (or on reload).

A skill is *data*, not code: a manifest (contract + permissions + handoffs), a playbook (process,
toolbox, proof; see ``playbook.py``) and JSON Schemas. One generic runtime executes all of them, so adding a skill
never touches the orchestrator. Schemas may ``$ref`` shared definitions in ``skills/_shared``.
"""

from __future__ import annotations

import fnmatch
import json
from pathlib import Path
from typing import Any, Literal

import yaml
from jsonschema import Draft202012Validator
from pydantic import BaseModel, Field
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012

from sdlc_factory.core.errors import ConfigError, SkillNotFoundError
from sdlc_factory.skills.playbook import Playbook, load_playbook


class Handoff(BaseModel):
    to: str
    when: str


class Budget(BaseModel):
    max_turns: int = 30
    max_tool_calls: int = 80
    max_refinements: int = 3
    max_output_repairs: int = 2


class SkillManifest(BaseModel):
    id: str
    name: str
    version: str
    description: str
    tier: Literal["planner", "worker", "fast"] = "worker"
    writes_code: bool = False
    allowed_tools: list[str] = Field(default_factory=list, description="'server:tool-glob' patterns")
    required_servers: list[str] = Field(default_factory=list)
    handoffs: list[Handoff] = Field(default_factory=list)
    verification: list[str] = Field(default_factory=list)
    budget: Budget = Field(default_factory=Budget)

    # populated by the loader
    root: Path = Field(default=Path("."), exclude=True)
    system_prompt: str = Field(default="", exclude=True)
    input_schema: dict[str, Any] = Field(default_factory=dict, exclude=True)
    output_schema: dict[str, Any] = Field(default_factory=dict, exclude=True)
    playbook: Playbook | None = Field(default=None, exclude=True)

    def tool_allowed(self, server: str, tool: str) -> bool:
        return any(fnmatch.fnmatchcase(f"{server}:{tool}", p) for p in self.allowed_tools)

    def can_handoff_to(self, skill_id: str) -> bool:
        return any(h.to == skill_id for h in self.handoffs)


class SkillRegistry:
    def __init__(self, skills_dir: str | Path) -> None:
        self.root = Path(skills_dir).resolve()
        self._skills: dict[str, SkillManifest] = {}
        self._schema_registry = self._shared_registry()
        self.reload()

    def _shared_registry(self) -> Registry:
        reg: Registry = Registry()
        shared = self.root / "_shared"
        for f in sorted(shared.glob("*.json")) if shared.is_dir() else []:
            schema = json.loads(f.read_text(encoding="utf-8"))
            reg = reg.with_resource(
                schema.get("$id", f.name), Resource.from_contents(schema, default_specification=DRAFT202012)
            )
        return reg

    def reload(self) -> None:
        skills: dict[str, SkillManifest] = {}
        for manifest in sorted(self.root.glob("*/skill.yaml")):
            d = manifest.parent
            try:
                m = SkillManifest.model_validate(yaml.safe_load(manifest.read_text(encoding="utf-8")))
                m.root = d
                m.system_prompt = (d / "SKILL.md").read_text(encoding="utf-8")
                m.input_schema = json.loads((d / "schemas" / "input.schema.json").read_text(encoding="utf-8"))
                m.output_schema = json.loads((d / "schemas" / "output.schema.json").read_text(encoding="utf-8"))
                Draft202012Validator.check_schema(m.input_schema)
                Draft202012Validator.check_schema(m.output_schema)
                m.playbook = load_playbook(d)
            except (OSError, ValueError, yaml.YAMLError) as exc:
                raise ConfigError(f"skill '{d.name}' is invalid: {exc}") from exc
            if m.id != d.name:
                raise ConfigError(f"skill id '{m.id}' must equal its directory name '{d.name}'")
            skills[m.id] = m
        for m in skills.values():
            for h in m.handoffs:
                if h.to not in skills:
                    raise ConfigError(f"skill '{m.id}' hands off to unknown skill '{h.to}'")
        self._skills = skills

    def get(self, skill_id: str) -> SkillManifest:
        try:
            return self._skills[skill_id]
        except KeyError:
            raise SkillNotFoundError(f"unknown skill '{skill_id}'", context={"known": sorted(self._skills)}) from None

    def all(self) -> list[SkillManifest]:
        return list(self._skills.values())

    @property
    def schema_registry(self) -> Registry:
        return self._schema_registry

    def validator(self, schema: dict[str, Any]) -> Draft202012Validator:
        return Draft202012Validator(schema, registry=self._schema_registry)

    def catalog_for_planner(self) -> str:
        return "\n".join(f"- {s.id}: {s.description} (writes_code={s.writes_code})" for s in self.all())
