#!/usr/bin/env python3
"""Check that every LXC is listed everywhere a host has to be.

Terraform's lxc.auto.tfvars says which hosts exist. A host missing from one of
these files works, but is not managed, patched, reachable by Semaphore or
resolvable by name, and nothing else reports it:

  komodo/servers.toml                           [[server]] (docker hosts;
                                                Komodo Core does not list itself)
  ansible/configs/technitium.yml                a hosts:, ptr: or aliases: record
  ansible/inventory/group_vars/all/patching.yml one wave, or os_patch_excluded_hosts
  ansible/playbooks/hosts/security-updates.yml  the excluded hosts, by name
  ansible/inventory/hosts.snapshot.json         the entry Semaphore reads
  services/semaphore/known_hosts                its SSH host key

A name in one of the host-only lists that Terraform does not know is a
leftover of a removed host. IPs are compared by check_ips.py. Runs from the
repo root: `make check-hosts [HOST=<name>]`, pre-commit and CI lint:host-ips.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import tomllib
from collections import Counter
from pathlib import Path

import yaml
from check_ips import TFVARS, terraform_hosts

ROOT = Path(__file__).resolve().parent.parent
CORE = "komodo"
# Komodo servers that are not LXCs, so no other list has them.
NOT_LXC = {"unraid"}


def load() -> dict:
    """The host names each file lists (DNS: names and addresses)."""
    patching = yaml.safe_load((ROOT / "ansible/inventory/group_vars/all/patching.yml").read_text())
    tech = yaml.safe_load((ROOT / "ansible/configs/technitium.yml").read_text())
    updates = yaml.safe_load((ROOT / "ansible/playbooks/hosts/security-updates.yml").read_text())
    snapshot = json.loads((ROOT / "ansible/inventory/hosts.snapshot.json").read_text())
    known = (ROOT / "services/semaphore/known_hosts").read_text().splitlines()
    return {
        "servers": {s["name"] for s in tomllib.loads((ROOT / "komodo/servers.toml").read_text())["server"]},
        "dns": set(tech["hosts"]) | set(tech["ptr"].values()) | set(tech["aliases"]),
        "waves": Counter(h for wave in patching["os_patch_waves"] for h in wave["hosts"]),
        "excluded": set(patching["os_patch_excluded_hosts"]),
        "updates": set(re.findall(r"[a-z][a-z0-9-]*", updates[0]["hosts"].split("default(")[1].split(")")[0])),
        "snapshot": {h["hostname"]: h for h in snapshot["../../terraform/lxc"]},
        "known": {line.split(",")[0] for line in known if line.strip()},
    }


def problems(hosts: dict[str, dict], files: dict) -> dict[str, list[str]]:
    """{host: [what is missing or left over]}."""
    found: dict[str, list[str]] = {}

    def report(name: str, text: str) -> None:
        found.setdefault(name, []).append(text)

    for name, host in hosts.items():
        if "docker" in host["tags"] and name != CORE and name not in files["servers"]:
            report(name, "no [[server]] in komodo/servers.toml")
        if not {name, host["ip"]} & files["dns"]:
            report(name, "no record in ansible/configs/technitium.yml")
        excluded = name in files["excluded"]
        listed = files["waves"][name] + excluded
        if listed == 0:
            report(name, "in no wave of group_vars/all/patching.yml, nor in os_patch_excluded_hosts")
        elif listed > 1:
            report(name, "listed more than once in group_vars/all/patching.yml")
        if excluded != (name in files["updates"]):
            report(name, "os_patch_excluded_hosts and playbooks/hosts/security-updates.yml disagree")
        entry = files["snapshot"].get(name)
        if not entry:
            report(name, "not in hosts.snapshot.json, run: make -C ansible semaphore-files")
        elif (entry["ip"], str(entry["vmid"]), set(entry["tags"])) != (
            host["ip"], host["vmid"], host["tags"],
        ):
            report(name, "hosts.snapshot.json is out of date, run: make -C ansible semaphore-files")
        if name not in files["known"]:
            report(name, "no key in services/semaphore/known_hosts, run: make -C ansible ssh-known-hosts")

    for where, names in {
        "komodo/servers.toml": files["servers"] - NOT_LXC,
        "group_vars/all/patching.yml": set(files["waves"]) | files["excluded"],
        "hosts.snapshot.json": set(files["snapshot"]),
        "services/semaphore/known_hosts": files["known"],
    }.items():
        for name in names - set(hosts):
            report(name, f"in {where}, but not in the tfvars")
    return found


def main() -> int:
    parser = argparse.ArgumentParser(description="Check that every LXC is listed everywhere")
    parser.add_argument("host", nargs="?", help="check this host only")
    args = parser.parse_args()

    hosts = terraform_hosts(TFVARS[:1])
    if args.host and args.host not in hosts:
        sys.exit(f"check-hosts: {args.host} is not in {TFVARS[0].relative_to(ROOT)}")
    found = problems(hosts, load())
    if args.host:
        found = {k: v for k, v in found.items() if k == args.host}
    for name, texts in sorted(found.items()):
        for text in texts:
            print(f"  MISSING {name}: {text}")
    total = sum(map(len, found.values()))
    print(f"check-hosts: {1 if args.host else len(hosts)} host(s), {total} problem(s)")
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main())
