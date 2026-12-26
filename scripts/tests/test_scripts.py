"""Tests for the pure functions of scripts/ and ansible/scripts/ whose bugs
would reach live systems: the apply gate and the DNS, Pi-hole and Proxmox
comparisons. Run from the repo root: pytest scripts/tests
"""

import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(REPO / "scripts"), str(REPO / "ansible/scripts")]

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
