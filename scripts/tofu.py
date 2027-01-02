#!/usr/bin/env python3
"""Run OpenTofu in a terraform/<unit> directory with the unit's secrets.

  cd terraform/lxc && ../../scripts/tofu.py plan

Commands that evaluate variables (plan, apply, destroy, import, refresh,
console) get the unit's secrets from Vault (kv/terraform/*, docs/VAULT.md) as
TF_VAR_* in the environment of tofu alone, so they never touch disk, plus
instances/<unit>.auto.tfvars when the unit has one. Every other command runs
without Vault. A directory that was never initialised is initialised first.

Vault access uses the current token (`vault login -method=userpass`).
scripts/tofu_ci.py imports prepare() and passes its own Proxmox path.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

VAULT_ADDR = os.environ.get("VAULT_ADDR", "https://vault.example.com:8200")
PROXMOX = "proxmox"  # placeholder for the Proxmox token path, laptop or CI

# unit: [(Vault path under kv/, {field: variable})]
SECRETS: dict[str, list[tuple[str, dict[str, str]]]] = {
    "lxc": [
        (PROXMOX, {"api_token_id": "proxmox_api_token_id", "api_token_secret": "proxmox_api_token_secret"}),
        ("terraform/lxc", {"lxc_password": "lxc_password"}),
    ],
    "talos": [
        (PROXMOX, {"api_token_id": "proxmox_api_token_id", "api_token_secret": "proxmox_api_token_secret"}),
    ],
    "backup": [
        (PROXMOX, {"api_token_id": "proxmox_api_token_id", "api_token_secret": "proxmox_api_token_secret"}),
        ("terraform/backup", {"pbs_storage_password": "pbs_storage_password"}),
    ],
    "unifi": [
        ("terraform/unifi", {"api_key": "unifi_api_key", "wlan_passphrases": "wlan_passphrases"}),
    ],
    "vault": [],
}
VAR_COMMANDS = {"plan", "apply", "destroy", "import", "refresh", "console"}
NO_INIT = {"", "init", "fmt", "version", "-help", "-version"}


class VaultError(Exception):
    pass


def kv_get(path: str) -> dict:
    try:
        proc = subprocess.run(
            ["vault", "kv", "get", f"-address={VAULT_ADDR}", "-mount=kv", "-format=json", path],
            capture_output=True, text=True, check=False, timeout=60,
        )
    except subprocess.TimeoutExpired as exc:
        raise VaultError(f"vault kv get kv/{path}: no answer after {exc.timeout:.0f} s") from exc
    if proc.returncode != 0:
        raise VaultError(f"vault kv get kv/{path} failed (sealed, or no valid login?): "
                         f"{proc.stderr.strip()}")
    return json.loads(proc.stdout)["data"]["data"]


def prepare(unit_dir: Path, args: list[str],
            proxmox_path: str = "terraform/proxmox") -> tuple[list[str], dict[str, str]]:
    """The tofu command line and environment for one call in unit_dir."""
    unit = unit_dir.name
    if unit not in SECRETS:
        raise SystemExit(f"tofu.py: {unit_dir} is not a unit ({', '.join(SECRETS)})")
    env = dict(os.environ)
    command = args[0] if args else ""
    # A positional argument to apply is a saved plan, which already holds the
    # variables; tofu refuses -var-file next to it.
    saved_plan = command == "apply" and any(not a.startswith("-") for a in args[1:])
    if command not in VAR_COMMANDS or saved_plan:
        return ["tofu", *args], env

    for path, fields in SECRETS[unit]:
        path = proxmox_path if path == PROXMOX else path
        data = kv_get(path)
        for field, var in fields.items():
            if field not in data:
                raise VaultError(f"kv/{path} has no field {field}")
            value = data[field]
            env[f"TF_VAR_{var}"] = value if isinstance(value, str) else json.dumps(value)
    var_file = unit_dir / "instances" / f"{unit}.auto.tfvars"
    extra = [f"-var-file={var_file}"] if var_file.exists() else []
    return ["tofu", command, *extra, *args[1:]], env


def ensure_init(unit_dir: Path) -> None:
    if not (unit_dir / ".terraform").is_dir():
        subprocess.run(["tofu", "init", "-input=false"], cwd=unit_dir, check=True)


def main() -> int:
    args = sys.argv[1:]
    unit_dir = Path.cwd()
    try:
        cmd, env = prepare(unit_dir, args)
    except VaultError as exc:
        print(f"tofu.py: {exc}", file=sys.stderr)
        return 1
    if (args[0] if args else "") not in NO_INIT:
        ensure_init(unit_dir)
    os.execvpe(cmd[0], cmd, env)


if __name__ == "__main__":
    sys.exit(main())
