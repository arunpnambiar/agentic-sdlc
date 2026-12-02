from __future__ import annotations

from pathlib import Path

from conftest import write
from sdlc_factory.stack.detector import StackDetector

POM = """<?xml version="1.0"?>
<project xmlns="http://maven.apache.org/POM/4.0.0">
  <parent><groupId>org.springframework.boot</groupId><artifactId>spring-boot-starter-parent</artifactId>
    <version>3.5.6</version></parent>
  <properties><java.version>21</java.version><r4j.version>2.3.0</r4j.version></properties>
  <dependencies>
    <dependency><groupId>org.springframework.boot</groupId><artifactId>spring-boot-starter-web</artifactId></dependency>
    <dependency><groupId>org.springframework.kafka</groupId><artifactId>spring-kafka</artifactId></dependency>
    <dependency><groupId>io.github.resilience4j</groupId><artifactId>resilience4j-spring-boot3</artifactId>
      <version>${r4j.version}</version></dependency>
    <dependency><groupId>org.springframework.boot</groupId><artifactId>spring-boot-starter-test</artifactId></dependency>
  </dependencies>
</project>"""


def test_spring_boot_maven_service(tmp_path: Path, conventions) -> None:
    write(
        tmp_path,
        {
            "pom.xml": POM,
            "mvnw": "#!/bin/sh\n",
            "src/main/java/com/acme/domain/Order.java": "package com.acme.domain; public record Order() {}",
            "src/main/java/com/acme/application/PlaceOrder.java": "class PlaceOrder {}",
            "src/main/java/com/acme/infrastructure/Repo.java": "class Repo {}",
            "Dockerfile": "FROM eclipse-temurin:21-jre\n",
            ".github/workflows/ci.yml": "on: push\n",
            "src/main/resources/openapi.yaml": "openapi: 3.1.0\n",
        },
    )
    p = StackDetector().detect(tmp_path)
    c = p.components[0]
    assert (p.primary_language, c.language_version, c.build_tool) == ("java", "21", "maven-wrapper")
    fw = {f.name: f.version for f in c.frameworks}
    assert fw["spring-boot"] == "3.5.6" and "kafka" in fw and fw["resilience4j"] == "2.3.0" and "junit5" in fw
    assert {"docker"} <= set(p.infra) and p.ci == ["github-actions"]
    assert {"hexagonal/clean-architecture", "event-driven", "openapi-contract"} <= set(p.architecture_hints)
    assert p.confidence >= 0.8
    assert conventions.resolve(c).id == "java-spring-boot-maven"


def test_pnpm_monorepo_nextjs_and_nest(tmp_path: Path, conventions) -> None:
    write(
        tmp_path,
        {
            "package.json": '{"name":"root","private":true,"packageManager":"pnpm@10.4.0",'
            '"devDependencies":{"turbo":"^2"}}',
            "pnpm-workspace.yaml": "packages: ['apps/*']\n",
            ".nvmrc": "v24.11.0\n",
            "apps/web/package.json": '{"dependencies":{"next":"15.5.0","react":"19.2.0"},"devDependencies":'
            '{"typescript":"^5.9.0","@playwright/test":"^1.56.0","tailwindcss":"^4.1.0"}}',
            "apps/web/tsconfig.json": "{}",
            "apps/web/app/page.tsx": "export default function P(){return null}",
            "apps/api/package.json": '{"dependencies":{"@nestjs/core":"^11.1.0","@prisma/client":"6.16.0"},'
            '"devDependencies":{"typescript":"5.9.2","vitest":"3.2.0"}}',
            "apps/api/src/main.ts": "export {}",
        },
    )
    p = StackDetector().detect(tmp_path)
    by_path = {c.path: c for c in p.components}
    web, api = by_path["apps/web"], by_path["apps/api"]
    assert p.monorepo and "workspaces" in p.architecture_hints and "microservices" in p.architecture_hints
    assert web.package_manager == "pnpm" and web.language == "typescript" and web.language_version == "24.11.0"
    assert web.has("nextjs") and web.has("playwright") and api.has("nestjs") and api.has("prisma")
    assert conventions.resolve(web).id == "web-react-nextjs"
    assert conventions.resolve(api).id == "node-typescript"
    assert "" not in by_path  # tooling-only workspace root is not a component


def test_python_fastapi_uv(tmp_path: Path, conventions) -> None:
    write(
        tmp_path,
        {
            "pyproject.toml": '[project]\nname="svc"\nrequires-python=">=3.13"\n'
            'dependencies=["fastapi[standard]>=0.120","sqlalchemy>=2.0.44"]\n[dependency-groups]\ndev=["pytest>=9"]\n',
            "uv.lock": "",
            "src/svc/main.py": "from fastapi import FastAPI\n",
        },
    )
    p = StackDetector().detect(tmp_path)
    c = p.components[0]
    assert (c.language_version, c.package_manager) == ("3.13", "uv")
    assert c.has("fastapi") and c.has("sqlalchemy") and c.has("pytest")
    assert conventions.resolve(c).id == "python"


def test_go_and_unknown(tmp_path: Path, conventions) -> None:
    write(
        tmp_path / "go",
        {
            "go.mod": "module x\n\ngo 1.25.1\n\nrequire (\n\tgithub.com/gin-gonic/gin v1.11.0\n)\n",
            "main.go": "package main",
        },
    )
    p = StackDetector().detect(tmp_path / "go")
    assert p.components[0].language_version == "1.25.1" and p.components[0].has("gin")
    write(tmp_path / "empty", {"notes.txt": "hello"})
    assert StackDetector().detect(tmp_path / "empty").confidence < 0.5
