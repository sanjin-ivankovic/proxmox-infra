#!/usr/bin/env python3
"""Check that hand-written host IPs match the Terraform host lists.

Terraform's instance tfvars are the source of truth for every guest's IP
(and VMID). Several files repeat those values next to the host's name; this
check fails when one of them drifts after a re-IP or a rebuild:

  komodo/servers.toml                          [[server]] name -> address
  ansible/configs/technitium.yml               hosts: (A) and ptr: records
  ansible/inventory/group_vars/all/patching.yml os_patch_dns_probes
  ansible/inventory/talos/hosts.yml            ansible_host and vmid
  ansible/talos/patches/nodes/<node>.yaml      LinkConfig address
  ansible/talos/patches/controlplane.yaml      Layer2VIPConfig must be
                                               talos_vip_address
  scripts/talos-derived-snapshot.sh            default nodes; its endpoint must
                                               be talos_vip_address
  services/semaphore/known_hosts               name,ip pairs
  services/pihole/docker-compose.yml           FTLCONF_dns_revServers must be
                                               the two Technitium hosts

Only entries whose name is a Terraform host are compared; network gear,
aliases and service VIPs are out of scope. Runs from the repo root:
`make check-ips`, pre-commit and CI lint:host-ips.
"""

from __future__ import annotations

import re
import sys
import tomllib
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
TFVARS = [
    ROOT / "terraform/lxc/instances/lxc.auto.tfvars",
    ROOT / "terraform/talos/instances/talos.auto.tfvars",
]
HOSTNAME = re.compile(r"^\s*hostname\s*=\s*\"([^\"]+)\"", re.MULTILINE)


def terraform_hosts(tfvars: list[Path] = TFVARS) -> dict[str, dict]:
    """{hostname: {"ip": ..., "vmid": ..., "tags": {...}}} from the instance tfvars.

    Each host's attributes are read from its hostname line up to the next
    one; the blocks nest (features, mount points), so brace matching fails.
    """
    hosts: dict[str, dict] = {}
    for path in tfvars:
        text = path.read_text()
        marks = list(HOSTNAME.finditer(text))
        for i, m in enumerate(marks):
            body = text[m.start(): marks[i + 1].start() if i + 1 < len(marks) else len(text)]
            ip = re.search(r"^\s*ip\s*=\s*\"([\d.]+)/\d+\"", body, re.MULTILINE)
            vmid = re.search(r"^\s*vmid\s*=\s*(\d+)", body, re.MULTILINE)
            tags = re.search(r"^\s*tags\s*=\s*\[([^\]]*)\]", body, re.MULTILINE)
            if not ip:
                sys.exit(f"check-ips: {path.name}: no ip for {m.group(1)}")
            hosts[m.group(1)] = {
                "ip": ip.group(1),
                "vmid": vmid.group(1) if vmid else "",
                "tags": set(re.findall(r'"([^"]+)"', tags.group(1))) if tags else set(),
            }
    return hosts


def main() -> int:
    hosts = terraform_hosts()
    if not hosts:
        print("check-ips: no hosts parsed from the Terraform tfvars", file=sys.stderr)
        return 1
    problems: list[str] = []

    def expect(where: str, name: str, got: str, field: str = "ip") -> None:
        want = hosts[name][field]
        if str(got) != want:
            problems.append(f"{where}: {name} has {field} {got}, Terraform says {want}")

    servers = tomllib.loads((ROOT / "komodo/servers.toml").read_text()).get("server", [])
    for srv in servers:
        if srv["name"] in hosts:
            addr = re.search(r"//([\d.]+)", srv.get("config", {}).get("address", ""))
            expect("komodo/servers.toml", srv["name"], addr.group(1) if addr else "(none)")

    tech = yaml.safe_load((ROOT / "ansible/configs/technitium.yml").read_text())
    for name, ip in (tech.get("hosts") or {}).items():
        if name in hosts:
            expect("technitium.yml hosts", name, ip)
    for ip, name in (tech.get("ptr") or {}).items():
        if name in hosts:
            expect("technitium.yml ptr", name, ip)

    patching = yaml.safe_load((ROOT / "ansible/inventory/group_vars/all/patching.yml").read_text())
    for probe in patching.get("os_patch_dns_probes") or []:
        if probe["name"] in hosts:
            expect("patching.yml os_patch_dns_probes", probe["name"], probe["ip"])

    for line in (ROOT / "services/semaphore/known_hosts").read_text().splitlines():
        name, _, ip = line.split(" ")[0].partition(",")
        if name in hosts:
            expect("semaphore/known_hosts", name, ip)

    pihole = yaml.safe_load((ROOT / "services/pihole/docker-compose.yml").read_text())
    # "<enabled>,<cidr>,<server>,<domain>" entries joined with ";".
    rev = pihole["services"]["pihole"]["environment"]["FTLCONF_dns_revServers"]
    got = {entry.split(",")[2] for entry in rev.split(";")}
    want = {h["ip"] for name, h in hosts.items() if name.startswith("technitium-")}
    if got != want:
        problems.append(f"pihole revServers: {sorted(got)}, Terraform says {sorted(want)}")

    def walk(node: dict) -> None:
        for name, hv in (node.get("hosts") or {}).items():
            if name in hosts and hv:
                if "ansible_host" in hv:
                    expect("inventory/talos/hosts.yml", name, hv["ansible_host"])
                if "vmid" in hv:
                    expect("inventory/talos/hosts.yml", name, hv["vmid"], "vmid")
        for child in (node.get("children") or {}).values():
            walk(child or {})

    walk(yaml.safe_load((ROOT / "ansible/inventory/talos/hosts.yml").read_text())["all"])

    for patch in sorted((ROOT / "ansible/talos/patches/nodes").glob("*.yaml")):
        name = patch.stem
        if name not in hosts:
            continue
        docs = [d for d in yaml.safe_load_all(patch.read_text()) if d]
        addrs = [
            a["address"].split("/")[0]
            for d in docs
            if d.get("kind") == "LinkConfig"
            for a in (d.get("addresses") or [])
        ]
        if hosts[name]["ip"] not in addrs:
            problems.append(
                f"talos/patches/nodes/{patch.name}: addresses {addrs}, Terraform says {hosts[name]['ip']}"
            )

    snapshot = (ROOT / "scripts/talos-derived-snapshot.sh").read_text()
    nodes = re.search(r"NODES=\(([\d. ]+)\)", snapshot)
    got = set(nodes.group(1).split()) if nodes else set()
    want = {h["ip"] for h in terraform_hosts(TFVARS[1:]).values()}
    if got != want:
        problems.append(f"talos-derived-snapshot.sh: NODES {sorted(got)}, Terraform says {sorted(want)}")
    endpoint = re.search(r"TALOS_ENDPOINT:-([\d.]+)", snapshot)
    talos_vars = yaml.safe_load((ROOT / "ansible/inventory/talos/group_vars/all/vars.yml").read_text())
    vip = talos_vars["talos_vip_address"]
    if not endpoint or endpoint.group(1) != vip:
        problems.append(f"talos-derived-snapshot.sh: endpoint is not talos_vip_address {vip}")
    controlplane = yaml.safe_load_all((ROOT / "ansible/talos/patches/controlplane.yaml").read_text())
    vips = [d["name"] for d in controlplane if d and d.get("kind") == "Layer2VIPConfig"]
    if vips != [vip]:
        problems.append(f"talos/patches/controlplane.yaml: Layer2VIPConfig {vips}, talos_vip_address is {vip}")

    for p in problems:
        print(f"  MISMATCH {p}")
    print(f"check-ips: {len(hosts)} Terraform hosts, {len(problems)} mismatch(es)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
