#!/usr/bin/env python3
"""Create/update the Semaphore project objects from ansible/configs/semaphore.yml.

Semaphore stores its whole configuration — projects, repositories, inventories,
environments, key store, templates, schedules — in a SQLite DB inside a Docker volume. None
of it is in git, so a lost volume means rebuilding ~15 interlinked objects by
hand. This script makes that state declarative and reproducible.

Idempotent: every object is matched by name, then PUT if it exists or POST if it
does not. Re-running is a no-op.

Renaming: give the object `previous_name: <old name>` for one apply. It is then
matched by either name and updated in place, so it keeps its id; a template
keeps its task history, which a delete-and-create would lose. Drop the key
once the rename is live.

Usage (the make targets set SEMAPHORE_URL and read SEMAPHORE_API_TOKEN from
kv/proxmox-infra/semaphore api_token unless it is already set):
  make -C ansible semaphore-bootstrap ARGS=--dry-run   # print what would change
  make -C ansible semaphore-bootstrap                  # apply
  make -C ansible semaphore-doctor                     # verify, exit 1 if not

Target the host directly, NOT semaphore.example.com: the ingress is behind
Authentik forward-auth, which an API token cannot traverse.

The SSH private key is deliberately NOT managed here — create it once in the UI
so the key material never passes through this script or the repo.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

import flags

CONFIG = Path(__file__).resolve().parent.parent / "configs" / "semaphore.yml"


class SemaphoreError(RuntimeError):
    pass


def _load_yaml(path: Path) -> dict[str, Any]:
    """Parse the config. PyYAML ships with ansible, which this repo requires."""
    try:
        import yaml
    except ImportError:  # pragma: no cover
        raise SemaphoreError("PyYAML not available — run inside the ansible venv")
    return yaml.safe_load(path.read_text())


class Client:
    def __init__(self, url: str, token: str, dry_run: bool = False) -> None:
        self.url = url.rstrip("/")
        self.token = token
        self.dry_run = dry_run

    def request(self, method: str, path: str, body: Any = None) -> Any:
        if self.dry_run and method in {"POST", "PUT", "DELETE"}:
            print(f"  DRY-RUN {method} {path} {json.dumps(body) if body else ''}")
            return {}
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(
            f"{self.url}/api{path}", data=data, method=method,
            headers={
                "Authorization": f"Bearer {self.token}",
                "Content-Type": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                raw = resp.read()
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode(errors="replace")[:300]
            raise SemaphoreError(f"{method} {path} -> {exc.code}: {detail}") from exc
        except urllib.error.URLError as exc:
            raise SemaphoreError(f"{method} {path} unreachable: {exc.reason}") from exc

    def find(self, items: list[dict], name: str) -> dict | None:
        return next((i for i in items if i.get("name") == name), None)

    def report(self, what: str, done: str) -> None:
        print(f"  {what} {'would be ' if self.dry_run else ''}{done}")


def sync_project(api: Client, spec: dict) -> int:
    projects = api.request("GET", "/projects") or []
    existing = api.find(projects, spec["name"])
    if existing:
        print(f"project '{spec['name']}' exists (id {existing['id']})")
        alert = spec.get("alert", False)
        if existing.get("alert") != alert:
            # PUT replaces the whole project, so send it back with only alert changed.
            api.request("PUT", f"/project/{existing['id']}", {**existing, "alert": alert})
            api.report("project: alert", f"set to {alert}")
        return existing["id"]
    created = api.request("POST", "/projects", {
        "name": spec["name"], "alert": spec.get("alert", False),
    })
    api.report(f"project '{spec['name']}'", "created")
    return created.get("id", 0)


def match(api: Client, items: list[dict], spec: dict) -> dict | None:
    """The live object for a spec, by name or by the name it is renamed from."""
    found = api.find(items, spec["name"])
    if found is None and spec.get("previous_name"):
        found = api.find(items, spec["previous_name"])
    return found


def sync_named(
    api: Client, pid: int, kind: str, specs: list[dict],
    build: Any, existing: list[dict] | None = None,
) -> dict[str, int]:
    """POST/PUT each spec by name; return {name: id}."""
    items = existing if existing is not None else (
        api.request("GET", f"/project/{pid}/{kind}") or []
    )
    ids: dict[str, int] = {}
    for spec in specs:
        name = spec["name"]
        found = match(api, items, spec)
        body = build(spec)
        body["project_id"] = pid
        if found:
            body["id"] = found["id"]
            api.request("PUT", f"/project/{pid}/{kind}/{found['id']}", body)
            ids[name] = found["id"]
            if found.get("name") != name:
                api.report(f"{kind}: '{found.get('name')}'", f"renamed to '{name}'")
            else:
                api.report(f"{kind}: '{name}'", "updated")
        else:
            created = api.request("POST", f"/project/{pid}/{kind}", body)
            ids[name] = created.get("id", 0)
            api.report(f"{kind}: '{name}'", "created")
    return ids


# (API kind, config key), in dependency order: a builder reads the ids of the
# kinds before it.
KINDS = (
    ("repositories", "repositories"),
    ("inventory", "inventories"),
    ("environment", "environments"),
    ("templates", "templates"),
    ("schedules", "schedules"),
)


def build_body(kind: str, s: dict, ids: dict[str, dict[str, int]]) -> dict[str, Any]:
    """The API body for one spec. `ids` maps kind -> name -> live id. Used by
    apply and by the doctor, so both agree on what the config means."""
    if kind == "repositories":
        return {
            "name": s["name"], "git_url": s["git_url"],
            "git_branch": s["git_branch"], "ssh_key_id": ids["keys"][s["ssh_key"]],
        }
    if kind == "inventory":
        return {
            "name": s["name"], "type": s["type"], "inventory": s["inventory"],
            "ssh_key_id": ids["keys"][s["ssh_key"]],
        }
    if kind == "environment":
        # `env` and `json` are stored as JSON strings, not objects.
        return {
            "name": s["name"],
            "env": json.dumps(s.get("env", {})),
            "json": json.dumps(s.get("json", {})),
        }
    if kind == "templates":
        body: dict[str, Any] = {
            "name": s["name"], "playbook": s["playbook"], "app": "ansible",
            "inventory_id": ids["inventory"][s["inventory"]],
            "repository_id": ids["repositories"][s["repository"]],
            "environment_id": ids["environment"][s["environment"]],
            "type": "",
            "suppress_success_alerts": s.get("suppress_success_alerts", True),
        }
        if s.get("description"):
            body["description"] = s["description"]
        if s.get("arguments"):
            body["arguments"] = json.dumps(s["arguments"])
        if s.get("survey_vars"):
            body["survey_vars"] = s["survey_vars"]
        return body
    # Cron is evaluated in SEMAPHORE_SCHEDULE_TIMEZONE (server-side, UTC
    # unless set).
    return {
        "name": s["name"], "cron_format": s["cron"],
        "template_id": ids["templates"][s["template"]],
        "active": s.get("active", True), "type": "",
    }


def undeclared(cfg: dict, kind: str, live: list[dict]) -> list[dict]:
    """Live objects apply deletes. Templates and schedules only: the config
    fully owns them, so one dropped here should disappear from the UI rather
    than linger as a stale button or a job that still fires. Keys,
    repositories, inventories and environments are left alone, as they may be
    referenced by objects this config does not describe."""
    if kind not in ("templates", "schedules"):
        return []
    # `live` was read before any rename, so a previous_name counts as wanted.
    wanted = {
        n for i in cfg.get(kind, []) for n in (i["name"], i.get("previous_name")) if n
    }
    return [i for i in live if i["name"] not in wanted]


def apply(api: Client, cfg: dict) -> int:
    pid = sync_project(api, cfg["project"])
    if not pid:  # dry-run without a project: nothing below it can be read
        return 0

    keys = api.request("GET", f"/project/{pid}/keys") or []
    ids: dict[str, dict[str, int]] = {"keys": {k["name"]: k["id"] for k in keys}}
    for spec in cfg.get("keys", []):
        if spec["name"] not in ids["keys"]:
            print(
                f"  MISSING key '{spec['name']}' — create it in the UI "
                "(Key Store, type SSH). Key material is never handled here.",
                file=sys.stderr,
            )
            return 1

    stale = []
    for kind, section in KINDS:
        live = api.request("GET", f"/project/{pid}/{kind}") or []
        ids[kind] = sync_named(
            api, pid, kind, cfg.get(section, []),
            lambda s, kind=kind: build_body(kind, s, ids), existing=live,
        )
        stale += [(kind, item) for item in undeclared(cfg, kind, live)]

    for kind, item in stale:
        api.request("DELETE", f"/project/{pid}/{kind}/{item['id']}")
        api.report(f"{kind}: '{item['name']}'", "removed")
    return 0


def _norm(value: Any) -> Any:
    """Compare config and API output on equal footing: Semaphore omits or
    nulls what is empty or false."""
    if isinstance(value, dict):
        return {k: n for k, v in value.items() if (n := _norm(v)) is not None}
    if isinstance(value, list):
        return [_norm(v) for v in value] or None
    return None if value in ("", False) else value


def _json(value: Any) -> Any:
    try:
        return json.loads(value or "null")
    except json.JSONDecodeError:
        return value


def differences(kind: str, want: dict, have: dict) -> list[str]:
    """The fields that differ, without their values: an environment can hold a
    secret someone typed in the UI."""
    if kind == "templates":
        # apply leaves these out when the config does, which clears them.
        want = {"description": None, "arguments": None, "survey_vars": None, **want}
    found = []
    for field, value in want.items():
        live = have.get(field)
        if field in ("env", "json", "arguments"):
            value, live = _json(value), _json(live)
        value, live = _norm(value), _norm(live)
        if field in ("env", "json"):
            value, live = value or {}, live or {}
            if isinstance(live, dict):
                found += [f"{field}.{k}" for k in sorted(value.keys() | live.keys())
                          if value.get(k) != live.get(k)]
                continue
        if value != live:
            found.append(field)
    return found


def doctor(api: Client, cfg: dict) -> int:
    problems: list[str] = []
    projects = api.request("GET", "/projects") or []
    project = api.find(projects, cfg["project"]["name"])
    if not project:
        print(f"  PROBLEM: project '{cfg['project']['name']}' missing", file=sys.stderr)
        return 1
    pid = project["id"]
    if project.get("alert", False) != cfg["project"].get("alert", False):
        problems.append("project: alert differs")

    keys = api.request("GET", f"/project/{pid}/keys") or []
    ids: dict[str, dict[str, int]] = {"keys": {k["name"]: k["id"] for k in keys}}
    for spec in cfg.get("keys", []):
        if spec["name"] not in ids["keys"]:
            problems.append(f"keys: '{spec['name']}' missing")

    for kind, section in KINDS:
        live = api.request("GET", f"/project/{pid}/{kind}") or []
        ids[kind] = {}
        for spec in cfg.get(section, []):
            name = spec["name"]
            found = match(api, live, spec)
            if not found:
                problems.append(f"{kind}: '{name}' missing")
                continue
            ids[kind][name] = found["id"]
            try:
                want = build_body(kind, spec, ids)
            except KeyError as exc:
                problems.append(f"{kind}: '{name}' needs {exc}, which is missing")
                continue
            fields = differences(kind, want, found)
            if fields:
                problems.append(f"{kind}: '{name}' differs in {', '.join(fields)}")
        for item in undeclared(cfg, kind, live):
            problems.append(f"{kind}: '{item['name']}' is not in the config; apply deletes it")

    sys.stderr.write(f"semaphore-doctor: project '{project['name']}' (id {pid})\n")
    for p in problems:
        sys.stderr.write(f"  PROBLEM: {p}\n")
    if problems:
        sys.stderr.write(f"semaphore-doctor: {len(problems)} problem(s)\n")
        return 1
    sys.stderr.write("semaphore-doctor: ok\n")
    return 0


def main() -> None:
    args = flags.parse(__doc__)
    url = os.environ.get("SEMAPHORE_URL")
    token = os.environ.get("SEMAPHORE_API_TOKEN")
    if not url or not token:
        sys.exit("SEMAPHORE_URL and SEMAPHORE_API_TOKEN must be set")

    cfg = _load_yaml(CONFIG)
    doctor_mode = args.doctor
    api = Client(url, token, dry_run=doctor_mode or args.dry_run)
    try:
        sys.exit(doctor(api, cfg) if doctor_mode else apply(api, cfg))
    except SemaphoreError as exc:
        sys.exit(f"error: {exc}")


if __name__ == "__main__":
    main()
