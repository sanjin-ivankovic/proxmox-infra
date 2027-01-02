#!/usr/bin/env python3
"""Run a Komodo Procedure through its GitLab-style webhook listener.

Used by CI (deploy:stacks, deploy:images) and by hand. The listener authenticates
the X-Gitlab-Token header against Core's webhook secret, read here from
KOMODO_WEBHOOK_SECRET (never a command-line argument). Exits non-zero on any
non-2xx answer.

With KOMODO_API_KEY and KOMODO_API_SECRET (a user with base permission Read)
it also waits for the run and exits non-zero if the run, or any automated
update that started during it, failed. A procedure can succeed while one of its stack
deploys fails: the sync and batch deploys record a failed compose up on the
stack's own update, not on the procedure's. Without the key it reports only
that the run started.

Usage:
  KOMODO_WEBHOOK_SECRET=... scripts/komodo_trigger.py "Redeploy Images"
"""

from __future__ import annotations

import io
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

KOMODO_URL = os.environ.get("KOMODO_URL", "https://komodo.example.com")
BRANCH = os.environ.get("KOMODO_BRANCH", "main")
TIMEOUT = int(os.environ.get("KOMODO_WAIT_TIMEOUT", "1200"))
POLL = int(os.environ.get("KOMODO_POLL", "5"))


# Komodo's built-in users (Procedure, Git Webhook, Resource Sync, ...) have the
# ids 0 to 8. An update does not name the run that caused it, but one by any
# other operator is a person's.
SERVICE_USER = "0" * 23


class KomodoError(RuntimeError):
    pass


def post(url: str, body: dict[str, Any], headers: dict[str, str]) -> bytes:
    request = urllib.request.Request(
        url, method="POST", data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", **headers},
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.read()
    except urllib.error.HTTPError as exc:
        raise KomodoError(f"{url} answered HTTP {exc.code}: {exc.read()[:200]!r}") from exc
    except urllib.error.URLError as exc:
        raise KomodoError(f"{KOMODO_URL} unreachable: {exc.reason}") from exc
    except OSError as exc:
        raise KomodoError(f"{url} failed: {exc}") from exc


def read(type_: str, params: dict[str, Any]) -> Any:
    headers = {
        "X-Api-Key": os.environ["KOMODO_API_KEY"],
        "X-Api-Secret": os.environ["KOMODO_API_SECRET"],
    }
    answer = post(f"{KOMODO_URL}/read", {"type": type_, "params": params}, headers)
    try:
        return json.loads(answer)
    except ValueError as exc:
        raise KomodoError(f"{type_} answered no JSON: {answer[:200]!r}") from exc


def updates(query: dict[str, Any]) -> list[dict[str, Any]]:
    """Newest first; one page (100) is enough for one run."""
    return read("ListUpdates", {"query": query, "page": 0}).get("updates", [])


def trigger(name: str) -> None:
    procedure = urllib.parse.quote(name, safe="")
    post(
        f"{KOMODO_URL}/listener/gitlab/procedure/{procedure}/{BRANCH}",
        {"ref": f"refs/heads/{BRANCH}"},
        {"X-Gitlab-Token": os.environ["KOMODO_WEBHOOK_SECRET"], "X-Gitlab-Event": "Push Hook"},
    )
    print(f"komodo: started '{name}'")


def finished_run(query: dict[str, Any]) -> dict[str, Any]:
    """The first run matching query, once Complete."""
    deadline = time.monotonic() + TIMEOUT
    run_id = None
    while time.monotonic() < deadline:
        if run_id is None:
            new = updates(query)
            run_id = min(new, key=lambda u: u["start_ts"])["id"] if new else None
        if run_id is not None:
            run = read("GetUpdate", {"id": run_id})
            if run["status"] == "Complete":
                return run
        time.sleep(POLL)
    raise KomodoError(f"did not finish within {TIMEOUT} s")


def wait(name: str) -> int:
    # A resource carries its id as Mongo's {"_id": {"$oid": ...}}; list items as "id".
    pid = read("GetProcedure", {"procedure": name})["_id"]["$oid"]
    runs = {"target.type": "Procedure", "target.id": pid, "operation": "RunProcedure"}
    # The newest earlier run is the baseline, so the runner's clock never
    # has to agree with Core's.
    previous = updates(runs)
    baseline = previous[0]["start_ts"] if previous else 0

    trigger(name)
    run = finished_run({**runs, "start_ts": {"$gt": baseline}})

    window = [
        u for u in updates({"start_ts": {"$gte": run["start_ts"], "$lte": run["end_ts"]}})
        if u["operator"].startswith(SERVICE_USER)
    ]
    stacks = {s["id"]: s["name"] for s in read("ListStacks", {})}
    failed = [u for u in window if not u.get("success", True)]
    for u in sorted(window, key=lambda u: u["start_ts"]):
        target = u.get("target", {})
        label = target.get("type")
        if label == "Stack":
            label = stacks.get(target.get("id"), target.get("id"))
        # Komodo records a DeployStack update for every stack a procedure checks;
        # no_op marks the ones it found unchanged and did not deploy.
        state = "FAILED" if u in failed else "unchanged" if u.get("no_op") else "ok"
        print(f"  {state:<9} {u['operation']} {label}")
    for u in failed:
        for log in read("GetUpdate", {"id": u["id"]}).get("logs", []):
            if not log.get("success", True):
                detail = (log.get("stderr") or log.get("stdout") or "").strip()[-800:]
                print(f"--- {u['operation']} / {log.get('stage')}:\n{detail}", file=sys.stderr)
    seconds = (run["end_ts"] - run["start_ts"]) / 1000
    if failed:
        print(f"komodo: '{name}' finished in {seconds:.0f} s, {len(failed)} update(s) failed",
              file=sys.stderr)
        return 1
    print(f"komodo: '{name}' succeeded in {seconds:.0f} s")
    return 0


def main() -> int:
    if len(sys.argv) != 2:
        sys.exit("usage: komodo_trigger.py <procedure name or id>")
    if not os.environ.get("KOMODO_WEBHOOK_SECRET"):
        sys.exit("KOMODO_WEBHOOK_SECRET is not set")
    # CI shows stdout and stderr in one log; keep them in order.
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(line_buffering=True)
    name = sys.argv[1]
    try:
        if os.environ.get("KOMODO_API_KEY") and os.environ.get("KOMODO_API_SECRET"):
            return wait(name)
        trigger(name)
        print("komodo: KOMODO_API_KEY not set, the result is not checked")
        return 0
    except KomodoError as exc:
        print(f"komodo: '{name}': {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
