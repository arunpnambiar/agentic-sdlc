"""Least-privilege policy engine for MCP tool calls.

Decision order (first match wins, then *tightening only*):

1. Explicit rule in ``policy.yaml`` matching (server glob, tool glob[, skill]).
2. Otherwise MCP ``ToolAnnotations``: ``destructiveHint`` -> DESTRUCTIVE; ``readOnlyHint`` -> READ
   **only** for servers marked ``trust_annotations`` (annotations are untrusted server claims).
3. Otherwise ``default_unknown`` (WRITE): unknown tools are never silently auto-run.

Annotations may *escalate* an explicit rule (READ -> DESTRUCTIVE) but never relax it.
Approval requirements are then derived from level x environment.
"""

from __future__ import annotations

import fnmatch
import re
from enum import IntEnum
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field

from sdlc_factory.core.errors import ConfigError, GuardViolationError


class AccessLevel(IntEnum):
    READ = 0
    WRITE = 1
    DESTRUCTIVE = 2
    DENY = 3

    @classmethod
    def parse(cls, v: str) -> AccessLevel:
        return cls[v.upper()]


Environment = Literal["sandbox", "dev", "staging", "production"]


class PolicyRule(BaseModel):
    id: str
    server: str = "*"
    tool: str = "*"
    level: str
    skills: list[str] | None = None  # if set, only these skills may call matching tools
    auto_approve_in: list[Environment] = Field(default_factory=list)
    guards: list[str] = Field(default_factory=list)
    reason: str = ""

    def matches(self, server: str, tool: str) -> bool:
        return fnmatch.fnmatchcase(server, self.server) and fnmatch.fnmatchcase(tool, self.tool)


class ServerPolicy(BaseModel):
    trust_annotations: bool = False


class PolicyDoc(BaseModel):
    version: int = 1
    environment: Environment = "dev"
    default_unknown: str = "write"
    servers: dict[str, ServerPolicy] = Field(default_factory=dict)
    rules: list[PolicyRule]


class Decision(BaseModel):
    server: str
    tool: str
    level: AccessLevel
    requires_approval: bool
    rule_id: str
    reason: str
    guards: list[str] = Field(default_factory=list)

    @property
    def allowed(self) -> bool:
        return self.level is not AccessLevel.DENY


class PolicyEngine:
    def __init__(self, doc: PolicyDoc, *, environment: Environment | None = None) -> None:
        self.doc = doc
        self.environment: Environment = environment or doc.environment
        self._default_unknown = AccessLevel.parse(doc.default_unknown)
        unknown_guards = {g for r in doc.rules for g in r.guards} - set(GUARDS)
        if unknown_guards:
            raise ConfigError(f"unknown guards in policy: {sorted(unknown_guards)}")

    @classmethod
    def load(cls, path: str | Path, *, environment: Environment | None = None) -> PolicyEngine:
        try:
            data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
            return cls(PolicyDoc.model_validate(data), environment=environment)
        except (OSError, yaml.YAMLError, ValueError) as exc:
            raise ConfigError(f"invalid policy file {path}: {exc}") from exc

    def classify(
        self,
        server: str,
        tool: str,
        *,
        annotations: Any = None,
        skill_id: str | None = None,
    ) -> Decision:
        rule = next((r for r in self.doc.rules if r.matches(server, tool)), None)
        destructive_hint = bool(getattr(annotations, "destructive_hint", None))
        read_only_hint = bool(getattr(annotations, "read_only_hint", None))
        trusts = self.doc.servers.get(server, ServerPolicy()).trust_annotations

        if rule is not None:
            level = AccessLevel.parse(rule.level)
            rule_id, reason, guards = rule.id, rule.reason or "explicit rule", list(rule.guards)
            if rule.skills is not None and skill_id not in rule.skills:
                return Decision(
                    server=server,
                    tool=tool,
                    level=AccessLevel.DENY,
                    requires_approval=False,
                    rule_id=rule.id,
                    reason=f"skill '{skill_id}' not permitted by rule {rule.id}",
                )
        elif destructive_hint:
            level, rule_id, reason, guards = AccessLevel.DESTRUCTIVE, "annotation", "destructiveHint", []
        elif read_only_hint and trusts:
            level, rule_id, reason, guards = AccessLevel.READ, "annotation", "readOnlyHint (trusted server)", []
        else:
            level, rule_id, reason, guards = self._default_unknown, "default", "unclassified tool", []

        # Annotations can only tighten.
        if destructive_hint and level < AccessLevel.DESTRUCTIVE:
            level, reason = AccessLevel.DESTRUCTIVE, f"{reason}; escalated by destructiveHint"

        return Decision(
            server=server,
            tool=tool,
            level=level,
            rule_id=rule_id,
            reason=reason,
            guards=guards,
            requires_approval=self._needs_approval(level, rule),
        )

    def _needs_approval(self, level: AccessLevel, rule: PolicyRule | None) -> bool:
        if level in (AccessLevel.READ, AccessLevel.DENY):
            return False
        if level is AccessLevel.DESTRUCTIVE or self.environment == "production":
            return True
        return not (rule and self.environment in rule.auto_approve_in)

    @staticmethod
    def enforce_guards(decision: Decision, arguments: dict[str, Any]) -> None:
        for name in decision.guards:
            GUARDS[name](arguments)


# --- argument guards (defence in depth: servers are also configured read-only) ----------------
_SQL_WRITE = re.compile(
    r"\b(insert|update|delete|merge|upsert|drop|alter|create|truncate|grant|revoke|comment|copy|vacuum|"
    r"reindex|cluster|call|do|lock|refresh|set\s+role|replace)\b",
    re.IGNORECASE,
)
_SQL_ALLOWED_START = re.compile(r"^\s*(select|with|explain|show|describe|values|table)\b", re.IGNORECASE)


def _strip_sql_comments_and_strings(sql: str) -> str:
    sql = re.sub(r"--[^\n]*", " ", sql)
    sql = re.sub(r"/\*.*?\*/", " ", sql, flags=re.S)
    return re.sub(r"'(?:[^']|'')*'", "''", sql)


def guard_sql_read_only(arguments: dict[str, Any]) -> None:
    for key in ("sql", "query", "statement"):
        if key in arguments and isinstance(arguments[key], str):
            cleaned = _strip_sql_comments_and_strings(arguments[key])
            statements = [s for s in cleaned.split(";") if s.strip()]
            for stmt in statements:
                if not _SQL_ALLOWED_START.match(stmt) or _SQL_WRITE.search(stmt):
                    raise GuardViolationError(
                        "SQL guard: only read-only statements are permitted", context={"statement": stmt.strip()[:200]}
                    )


def guard_no_force_push(arguments: dict[str, Any]) -> None:
    if arguments.get("force") or arguments.get("force_push"):
        raise GuardViolationError("force-push is never permitted")


def guard_protected_branches(arguments: dict[str, Any]) -> None:
    # 'branch'/'ref' are *write targets* (e.g. create_or_update_file, push_files). A PR whose
    # 'base' is main is fine: merging still requires human review on GitHub.
    for key in ("branch", "ref"):
        val = str(arguments.get(key, ""))
        if re.fullmatch(r"(refs/heads/)?(main|master|release/.*|prod.*)", val):
            raise GuardViolationError(f"direct writes to protected branch '{val}' are not permitted")


GUARDS = {
    "sql_read_only": guard_sql_read_only,
    "no_force_push": guard_no_force_push,
    "protected_branches": guard_protected_branches,
}
