"""Tests for the pure functions of scripts/ and ansible/scripts/ whose bugs
would reach live systems: the apply gate and the DNS, Pi-hole and Proxmox
comparisons. Run from the repo root: pytest scripts/tests
"""

import json
import sys
from collections import Counter
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(REPO / "scripts"), str(REPO / "ansible/scripts")]

import check_hosts
import pihole_doctor
import proxmox_notify
import technitium_bootstrap
import tofu_ci


@pytest.mark.parametrize(("type_", "actions", "refused"), [
    ("dns_record", ["update"], None),
    ("dns_record", ["create"], None),
    ("dns_record", ["delete"], "delete"),
    ("dns_record", ["delete", "create"], "replace"),
    ("dns_record", ["forget"], "forget"),
    ("proxmox_virtual_environment_vm", ["create"], "new guest"),
    ("proxmox_virtual_environment_vm", ["update"], None),
])
def test_apply_gate(monkeypatch, type_, actions, refused):
    change = {"address": "x.y", "type": type_, "change": {"actions": actions}}
    monkeypatch.setattr(tofu_ci, "run", lambda *a, **k: json.dumps({"resource_changes": [change]}))
    want = [f"lxc: {refused} x.y"] if refused else []
    assert tofu_ci.refusals("lxc", Path("plan")) == want


def test_desired_records():
    cfg = {"zones": {"forward": "example.test", "reverse": ["2.0.192.in-addr.arpa"]},
           "hosts": {"Web": "192.0.2.10"}, "aliases": {"192.0.2.10": ["www"]}}
    records = technitium_bootstrap.desired_records(cfg)
    assert records["web.example.test", "A"] == ("example.test", {"192.0.2.10"})
    assert records["www.example.test", "A"] == ("example.test", {"192.0.2.10"})
    assert records["10.2.0.192.in-addr.arpa", "PTR"] == ("2.0.192.in-addr.arpa", {"Web.example.test"})
    with pytest.raises(technitium_bootstrap.TechnitiumError, match="PTR declared twice"):
        technitium_bootstrap.desired_records({**cfg, "ptr": {"192.0.2.10": "other"}})


def test_parse_entries():
    text = "# comment\nads.test  # why\n\n(^|\\.)a#b$\n"
    assert pihole_doctor.parse_entries(text) == {"ads.test", "(^|\\.)a#b$"}


def test_endpoint_drift():
    want = {"url": "https://ntfy.test", "header": {"Title": "x"}, "body": "hello"}
    have = {**proxmox_notify._endpoint_body(want), "secret": [{"name": "token"}]}
    assert proxmox_notify._endpoint_drift(want, have) == []
    assert proxmox_notify._endpoint_drift({**want, "body": "bye"}, have) == ["body differs"]


def host_files(**changes):
    files = {"servers": {"web"}, "dns": {"web"}, "waves": Counter({"web": 1}), "excluded": set(),
             "updates": set(), "known": {"web"},
             "snapshot": {"web": {"ip": "192.0.2.10", "vmid": 100, "tags": ["docker"]}}}
    return {**files, **changes}


@pytest.mark.parametrize(("changes", "want"), [
    ({}, None),
    ({"dns": {"192.0.2.10"}}, None),
    ({"waves": Counter(), "excluded": {"web"}, "updates": {"web"}}, None),
    ({"servers": set()}, "servers.toml"),
    ({"dns": set()}, "technitium.yml"),
    ({"waves": Counter()}, "in no wave"),
    ({"waves": Counter({"web": 2})}, "more than once"),
    ({"waves": Counter(), "excluded": {"web"}}, "disagree"),
    ({"snapshot": {}}, "not in hosts.snapshot.json"),
    ({"snapshot": {"web": {"ip": "192.0.2.11", "vmid": 100, "tags": ["docker"]}}}, "out of date"),
    ({"known": set()}, "known_hosts"),
    ({"servers": {"web", "gone"}}, "not in the tfvars"),
    ({"servers": {"web", "unraid"}}, None),
])
def test_host_listed_everywhere(changes, want):
    hosts = {"web": {"ip": "192.0.2.10", "vmid": "100", "tags": {"docker"}}}
    texts = [t for ts in check_hosts.problems(hosts, host_files(**changes)).values() for t in ts]
    assert len(texts) == (want is not None)
    assert want is None or want in texts[0]
