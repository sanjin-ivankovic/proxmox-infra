#!/usr/bin/env python3
"""OpenTofu in GitLab CI: the nightly drift check, the plan on main and the
manual apply, for the lxc, talos, backup and unifi units.

  tofu_ci.py drift   read-only plans plus the inventory doctor; exit 1 on
                     any change or failure
  tofu_ci.py plan    read-only plans, and what apply would refuse
  tofu_ci.py apply   plan with write credentials, refuse the whole run if
                     any plan deletes, replaces or adds an LXC host, then
                     apply exactly the checked plans

drift and plan log in to Vault as ci-terraform-drift (PVEAuditor token plus
TerraformStorageRead on each Terraform-managed storage, read-only R2 key,
-lock=false); apply as ci-terraform-apply. Each role's
kv/ci/<role> holds api_token_id, api_token_secret, r2_access_key_id and
r2_secret_access_key; the PVE token reaches the units through scripts/tofu.py.

Outside CI (no VAULT_ID_TOKEN) the current VAULT_TOKEN is used as is, and
AWS_SHARED_CREDENTIALS_FILE, when set, receives the R2 key instead of
~/.aws/credentials.

Plan files hold state, and lxc state holds every host's SSH private key, so
they live in a temporary directory for the length of the run and are never
artifacts.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import tofu

ROOT = Path(__file__).resolve().parent.parent
UNITS = ["lxc", "talos", "backup", "unifi"]


def run(cmd: list[str], cwd: Path = ROOT, stdin: str | None = None) -> str:
    return subprocess.run(cmd, cwd=cwd, input=stdin, capture_output=True, text=True,
                          check=True).stdout


def login(role: str) -> None:
    jwt = os.environ.get("VAULT_ID_TOKEN")
    if jwt:
        os.environ["VAULT_TOKEN"] = run(
            ["vault", "write", "-field=token", "auth/jwt/login", f"role=ci-{role}", "jwt=-"],
            stdin=jwt,
        ).strip()
    kv = json.loads(run(["vault", "kv", "get", "-mount=kv", "-format=json", f"ci/{role}"]))
    data = kv["data"]["data"]
    # Every backend.tf uses the AWS profile r2-terraform.
    path = Path(os.environ.get("AWS_SHARED_CREDENTIALS_FILE", Path.home() / ".aws" / "credentials"))
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(f"[r2-terraform]\naws_access_key_id = {data['r2_access_key_id']}\n"
                f"aws_secret_access_key = {data['r2_secret_access_key']}\n")


def plan(unit: str, out: Path, role: str) -> int:
    """0 no changes, 2 changes, anything else failed (tofu's -detailed-exitcode)."""
    print(f"=== plan terraform/{unit} ===", flush=True)
    unit_dir = ROOT / "terraform" / unit
    read_only = role == "terraform-drift"
    # Every plan covers the whole unit: never -target or -exclude here, or a
    # "No changes" would hide the skipped resources. A resource the read-only
    # token cannot read fails the plan instead (docs/TERRAFORM.md).
    args = ["-lock=false"] if read_only else []
    init = subprocess.run(["tofu", "init", "-input=false", "-no-color"], check=False, cwd=unit_dir)
    if init.returncode != 0:
        return 1
    try:
        cmd, env = tofu.prepare(unit_dir, ["plan", "-input=false", "-no-color",
                                           "-detailed-exitcode", f"-out={out}", *args],
                                proxmox_path=f"ci/{role}")
    except tofu.VaultError as exc:
        print(exc, file=sys.stderr)
        return 1
    return subprocess.run(cmd, env=env, check=False, cwd=unit_dir).returncode


def refusals(unit: str, out: Path) -> list[str]:
    doc = json.loads(run(["tofu", "show", "-json", str(out)], cwd=ROOT / "terraform" / unit))
    found = []
    for change in doc.get("resource_changes", []):
        actions = change["change"]["actions"]
        if "delete" in actions:
            what = "replace" if "create" in actions else "delete"
            found.append(f"{unit}: {what} {change['address']}")
        elif change["type"] == "tls_private_key" and "create" in actions:
            # A new host's key is written to the runner's ~/.ssh and lost with
            # it; create hosts from the laptop (host-lifecycle).
            found.append(f"{unit}: new LXC host {change['address']}")
    return found


def main() -> int:
    mode = sys.argv[1] if len(sys.argv) == 2 else ""
    if mode not in ("drift", "plan", "apply"):
        sys.exit("usage: tofu_ci.py drift|plan|apply")
    os.environ["TF_IN_AUTOMATION"] = "1"
    role = "terraform-apply" if mode == "apply" else "terraform-drift"
    login(role)

    workdir = Path(tempfile.mkdtemp(prefix="tfplans-"))
    try:
        changed, failed, refused = [], [], []
        for unit in UNITS:
            out = workdir / f"{unit}.tfplan"
            rc = plan(unit, out, role)
            if rc == 2:
                changed.append(unit)
                if mode != "drift":
                    refused += refusals(unit, out)
            elif rc != 0:
                failed.append(unit)

        if mode == "drift":
            print("=== inventory snapshot vs state ===", flush=True)
            doctor = subprocess.run(
                ["python3", "inventory/terraform_state_inventory.py", "--doctor",
                 "--no-keys"],
                check=False, cwd=ROOT / "ansible")
            if doctor.returncode != 0:
                failed.append("inventory")

        print(f"changes: {' '.join(changed) or 'none'}  failed: {' '.join(failed) or 'none'}")
        for r in refused:
            print(f"REFUSED {r}")
        if mode == "drift":
            return 1 if changed or failed else 0
        if mode == "plan":
            if refused:
                print("apply:tofu would refuse this; run it from the laptop.")
            return 1 if failed else 0

        if failed or refused:
            print("apply: nothing applied", file=sys.stderr)
            return 1
        for unit in changed:
            print(f"=== apply terraform/{unit} ===", flush=True)
            rc = subprocess.run(
                ["tofu", "apply", "-input=false", "-no-color", str(workdir / f"{unit}.tfplan")],
                check=False, cwd=ROOT / "terraform" / unit,
            ).returncode
            if rc != 0:
                print(f"apply: terraform/{unit} failed; later units not applied", file=sys.stderr)
                return 1
        print(f"applied: {' '.join(changed) or 'nothing to apply'}")
        return 0
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
