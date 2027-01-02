#!/usr/bin/env python3
"""Lint komodo/*.toml and the compose files its stacks deploy.

Errors (always fatal):
  - a resource file in the sync's resource_path does not parse
  - duplicate names within a resource type
  - a stack's server or linked_repo is not declared
  - a stack's compose file or config_files path is missing from the repo
  - a config_files entry names a service its compose files do not define
  - a procedure execution names a stack that is not declared
  - `docker compose config` rejects a stack's compose file, rendered with the
    stack's environment ([[VAR]] resolved from komodo/variables.toml; secrets
    become dummies), or a variable it uses is not in that environment
    (compose only warns and deploys an empty string)
  - an environment names a [[NAME]] that is neither in komodo/variables.toml
    nor in the komodo_periphery_secrets of the stack's server
  - a stack's after names a stack that is not declared

Policy findings (fatal with --strict):
  - a resource lacks the sync's match tag: with match_tags set, Komodo
    silently ignores an untagged resource instead of creating it (variables
    have no tags and are exempt)
  - a stack does not carry exactly one wave tag (wave-1 or wave-2), which
    the GitOps Apply stages select on
  - a repo file a compose mounts is not in the stack's config_files with
    requires = "Restart": the IfChanged waves would not notice the change,
    and a redeploy alone keeps the old single-file mount
  - a config_files entry's services are not the ones that mount the file: the
    Restart would hit the wrong container
  - a stack's environment sets a variable its compose files do not use, or no
    resource references a variable of komodo/variables.toml
  - a stack lacks deploy = true, sets auto_update, or has after without wave-2
    (or the reverse): only an HA secondary waits for its primary

A stack tagged manual-deploy is exempt from the tag, deploy and Restart
rules: it must carry no wave tag
and set deploy = false, so GitOps Apply never redeploys or restarts it (Vault,
which seals on every restart). It is deployed by hand.

Usage:
  scripts/komodo_lint.py                      # report policy findings
  scripts/komodo_lint.py --strict             # policy findings fail too
  scripts/komodo_lint.py --require-docker     # fail if docker compose is missing
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path
from typing import Any

import yaml


class ComposeLoader(yaml.SafeLoader):
    """SafeLoader that accepts compose's merge tags in an overlay file."""


for _tag in ("!reset", "!override"):
    ComposeLoader.add_constructor(_tag, lambda loader, node: None)

REPO = Path(__file__).resolve().parent.parent
KOMODO = REPO / "komodo"
INVENTORY = REPO / "ansible" / "inventory"
MATCH_TAG = "iac"
THIS_REPO = "example-org/proxmox-infra"
TYPES = ("server", "stack", "procedure", "repo", "variable", "alerter", "action", "build")
UNTAGGED = ("variable",)
WAVES = ("wave-1", "wave-2")
MANUAL = "manual-deploy"
VAR_REF = re.compile(r"\[\[([A-Za-z0-9_]+)\]\]")
COMPOSE_REF = re.compile(r"\$\{?([A-Za-z_][A-Za-z0-9_]*)")


def resource_files() -> list[Path]:
    sync = tomllib.loads((KOMODO / "resource-sync.toml").read_text())
    paths = sync["resource_sync"][0]["config"]["resource_path"]
    return [REPO / p for p in paths]


def stack_env(stack: dict[str, Any], variables: dict[str, str]) -> dict[str, str]:
    env = {}
    for line in stack["config"].get("environment", "").splitlines():
        if "=" not in line or line.lstrip().startswith("#"):
            continue
        key, _, value = line.partition("=")
        value = VAR_REF.sub(lambda m: variables.get(m.group(1), "lint-dummy"), value.strip())
        env[key.strip()] = value
    return env


def periphery_secrets(server: str) -> set[str]:
    """Names in komodo_periphery_secrets for a server: its host_vars, else the
    group_vars of its tags (hosts.snapshot.json), as Ansible resolves them.
    Unraid is not in the inventory; its install script lists them."""
    if server == "unraid":
        script = (REPO / "scripts" / "unraid_periphery.sh").read_text()
        return set(re.search(r'^SECRETS="([^"]*)"', script, re.MULTILINE).group(1).split())
    snapshot = json.loads((INVENTORY / "hosts.snapshot.json").read_text())
    tags = [t for hosts in snapshot.values() for h in hosts if h["hostname"] == server for t in h["tags"]]
    paths = [INVENTORY / "host_vars" / f"{server}.yml",
             *(INVENTORY / "group_vars" / f"{t.replace('-', '_')}.yml" for t in tags)]
    for path in paths:
        if path.is_file():
            secrets = (yaml.safe_load(path.read_text()) or {}).get("komodo_periphery_secrets")
            if secrets is not None:
                return set(secrets)
    return set()


def repo_mounts(compose_path: Path) -> dict[Path, set[str]]:
    """Repo files a compose bind-mounts (directories expanded to their files)
    and the services that mount them."""
    compose = yaml.load(compose_path.read_text(), ComposeLoader) or {}
    mounts: dict[Path, set[str]] = {}
    for name, service in (compose.get("services") or {}).items():
        for volume in service.get("volumes") or []:
            source = volume.get("source") if isinstance(volume, dict) else volume.split(":", 1)[0]
            if not source or not source.startswith("."):
                continue
            target = (compose_path.parent / source).resolve()
            files = sorted(f for f in target.rglob("*") if f.is_file()) if target.is_dir() else [target]
            for file in files:
                if file.exists():
                    mounts.setdefault(file, set()).add(name)
    return mounts


def compose_config(compose_paths: list[Path], env: dict[str, str]) -> str | None:
    with tempfile.NamedTemporaryFile("w", suffix=".env") as env_file:
        env_file.write("".join(f"{k}={v}\n" for k, v in env.items()))
        env_file.flush()
        result = subprocess.run(
            ["docker", "compose", *(a for p in compose_paths for a in ("-f", str(p))), "--env-file", env_file.name, "config", "-q"],
            capture_output=True, text=True, check=False,
            # Compose prefers the caller's variables over --env-file, so one
            # exported in this shell would hide a missing one.
            env={k: v for k, v in os.environ.items() if k in ("PATH", "HOME", "DOCKER_CONFIG")},
        )
    if result.returncode != 0:
        return result.stderr.strip() or "failed"
    warnings = [line for line in result.stderr.splitlines() if "level=warning" in line]
    return "; ".join(re.sub(r"^.*?msg=", "", line) for line in warnings) or None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--strict", action="store_true", help="policy findings fail the run")
    parser.add_argument("--require-docker", action="store_true", help="fail if docker compose is unavailable")
    args = parser.parse_args()

    errors: list[str] = []
    findings: list[str] = []
    resources: dict[str, list[dict[str, Any]]] = {t: [] for t in TYPES}
    for path in resource_files():
        try:
            data = tomllib.loads(path.read_text())
        except (OSError, tomllib.TOMLDecodeError) as exc:
            errors.append(f"{path.relative_to(REPO)}: {exc}")
            continue
        for kind in TYPES:
            for item in data.get(kind, []):
                item["_file"] = path.relative_to(REPO)
                resources[kind].append(item)

    for kind, items in resources.items():
        seen: set[str] = set()
        for item in items:
            name = item.get("name", "?")
            if name in seen:
                errors.append(f"{item['_file']}: duplicate {kind} '{name}'")
            seen.add(name)
            tags = item.get("tags") or []
            if kind not in UNTAGGED and MATCH_TAG not in tags:
                findings.append(f"{item['_file']}: {kind} '{name}' lacks tag '{MATCH_TAG}'")
            if kind == "stack" and MANUAL in tags:
                if any(t in WAVES for t in tags) or item.get("deploy", False):
                    findings.append(f"{item['_file']}: stack '{name}' is {MANUAL}: no wave tag and deploy = false")
            elif kind == "stack":
                if sum(t in WAVES for t in tags) != 1:
                    findings.append(f"{item['_file']}: stack '{name}' needs exactly one of {', '.join(WAVES)}")
                if item.get("deploy") is not True:
                    findings.append(f"{item['_file']}: stack '{name}' needs deploy = true (or the tag {MANUAL})")
                if bool(item.get("after")) != ("wave-2" in tags):
                    findings.append(f"{item['_file']}: stack '{name}': after and wave-2 belong together")

    servers = {s["name"] for s in resources["server"]}
    repos = {r["name"] for r in resources["repo"]}
    stacks = {s["name"]: s for s in resources["stack"]}
    variables = {v["name"]: str(v.get("value", "")) for v in resources["variable"]}
    referenced = set(VAR_REF.findall(str([i for k, items in resources.items() if k != "variable" for i in items])))
    findings += [f"{v['_file']}: no resource references variable '{v['name']}'"
                 for v in resources["variable"] if v["name"] not in referenced]
    docker = shutil.which("docker") is not None
    if not docker and args.require_docker:
        errors.append("docker compose is required (--require-docker) but docker is not installed")

    for name, stack in stacks.items():
        config = stack.get("config", {})
        where = f"{stack['_file']}: stack '{name}'"
        if config.get("server") not in servers:
            errors.append(f"{where}: unknown server '{config.get('server')}'")
        linked = config.get("linked_repo")
        if linked and linked not in repos:
            errors.append(f"{where}: unknown linked_repo '{linked}'")
        errors += [f"{where}: after names unknown stack '{a}'" for a in stack.get("after", []) if a not in stacks]
        if config.get("auto_update"):
            findings.append(f"{where}: auto_update deploys outside GitOps Apply")
        known = variables.keys() | periphery_secrets(config.get("server", ""))
        for ref in sorted(set(VAR_REF.findall(config.get("environment", ""))) - known):
            errors.append(f"{where}: [[{ref}]] is neither a Komodo variable nor a periphery secret of its server")
        if not (linked or config.get("repo") == THIS_REPO):
            continue
        listed = {}
        compose_services: set[str] = set()
        used: set[str] = set()
        compose_paths: list[Path] = []
        mounts: dict[Path, set[str]] = {}
        for entry in config.get("config_files", []):
            listed[entry["path"]] = entry.get("requires", "None")
            if not (REPO / entry["path"]).is_file():
                errors.append(f"{where}: config_files path '{entry['path']}' does not exist")
        for rel in config.get("file_paths", []):
            compose_path = REPO / rel
            if not compose_path.is_file():
                errors.append(f"{where}: compose file '{rel}' does not exist")
                continue
            try:
                for mounted, mounters in repo_mounts(compose_path).items():
                    mounts.setdefault(mounted, set()).update(mounters)
            except yaml.YAMLError as exc:
                errors.append(f"{where}: '{rel}' is not valid YAML: {exc}".replace("\n", " "))
                continue
            used |= set(COMPOSE_REF.findall(compose_path.read_text()))
            compose_services |= set((yaml.load(compose_path.read_text(), ComposeLoader) or {}).get("services") or {})
            compose_paths.append(compose_path)
        for mounted, mounters in mounts.items():
            key = str(mounted.relative_to(REPO))
            for entry in config.get("config_files", []):
                if entry["path"] == key and set(entry.get("services") or mounters) != mounters:
                    findings.append(f"{where}: config_files '{key}' names services {entry['services']}, "
                                    f"but {sorted(mounters)} mount it")
            if listed.get(key) != "Restart" and MANUAL not in (stack.get("tags") or []):
                findings.append(f"{where}: mounted '{key}' is not in config_files with requires = \"Restart\"")
        if docker and compose_paths:
            problem = compose_config(compose_paths, stack_env(stack, variables))
            if problem:
                errors.append(f"{where}: docker compose config: {problem}")

        for key in stack_env(stack, variables):
            if key not in used and not key.startswith("COMPOSE_"):
                findings.append(f"{where}: environment sets '{key}', which no compose file uses")
        for entry in config.get("config_files", []):
            for service in entry.get("services", []):
                if compose_services and service not in compose_services:
                    errors.append(f"{where}: config_files '{entry['path']}' names unknown service '{service}'")

    for proc in resources["procedure"]:
        for stage in proc.get("config", {}).get("stage", []):
            for execution in stage.get("executions", []):
                target = execution.get("execution", {}).get("params", {}).get("stack")
                if target and target not in stacks:
                    errors.append(f"{proc['_file']}: procedure '{proc['name']}' targets unknown stack '{target}'")

    for line in errors:
        print(f"  ERROR {line}")
    for line in findings:
        print(f"  {'ERROR' if args.strict else 'note '} {line}")
    print(f"komodo-lint: {len(stacks)} stack(s), {len(errors)} error(s), {len(findings)} policy finding(s)"
          + ("" if docker else " (docker missing: compose configs not checked)"))
    return 1 if errors or (args.strict and findings) else 0


if __name__ == "__main__":
    sys.exit(main())
