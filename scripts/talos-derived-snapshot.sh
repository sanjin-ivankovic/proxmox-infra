#!/usr/bin/env bash
# Snapshot what Talos derives from the machine config, per node, so two
# snapshots can be diffed to prove a config change is a no-op in effect.
#
# `talosctl apply-config --dry-run` diffs the config documents, which says
# nothing when a change only moves settings between documents. These
# resources are what the controllers actually render: static pod specs,
# kubelet and component configs, bootstrap manifests, node labels/taints,
# kernel settings, resolvers, time servers, links, addresses and routes.
# Secret resources are excluded. The VIP is an address only on the node that
# holds it, so it can move between two snapshots.
#
# Usage: scripts/talos-derived-snapshot.sh <out-dir> [node-ip...]
#   default nodes: all control planes and workers
#   compare:       diff -r <before-dir> <after-dir>
#
# Needs talosctl and yq; reads TALOSCONFIG (default:
# ansible/talos/configs/talosconfig) and uses the VIP as endpoint. Any read
# error ends the run: two snapshots with the same gap would compare as equal.

set -euo pipefail

OUT="${1:-}"
[[ -n "${OUT}" ]] || {
    echo "Usage: $0 <out-dir> [node-ip...]" >&2
    exit 1
}
shift
NODES=("$@")
((${#NODES[@]})) || NODES=(10.140.0.41 10.140.0.42 10.140.0.43 10.140.0.51 10.140.0.52 10.140.0.53)

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
export TALOSCONFIG="${TALOSCONFIG:-${REPO_ROOT}/ansible/talos/configs/talosconfig}"
ENDPOINT="${TALOS_ENDPOINT:-10.140.0.40}"

RESOURCES=(
    # Kubernetes control plane (control-plane nodes only; empty on workers)
    apiserverconfigs admissioncontrolconfigs auditpolicyconfigs
    authenticationconfigs authorizationconfigs controllermanagerconfigs
    schedulerconfigs etcdencryptionconfigs staticpods
    bootstrapmanifestsconfigs extramanifestsconfigs manifests
    etcdconfigs etcdspecs certsans
    # Kubelet and node registration
    kubeletconfigs kubeletspecs kubeprismconfigs nodelabelspecs
    nodetaintspecs nodenames machinetypes
    # Host
    kernelmodulespecs kernelparamspecs timeserverspecs resolverspecs
    hostdnsconfigs registryconfigs discoveryconfigs volumeconfigs
    volumetrimschedules kubernetesaccessconfigs
    linkspecs addressspecs routespecs operatorspecs
)

mkdir -p "${OUT}"
chmod 700 "${OUT}"
tmp="$(mktemp -d)"
trap 'rm -rf "${tmp}"' EXIT

for node in "${NODES[@]}"; do
    dir="${OUT}/${node}"
    mkdir -p "${dir}"
    for res in "${RESOURCES[@]}"; do
        rm -f "${dir}/${res}.yaml"
        # A resource the node does not have is empty output and exit 0; a type
        # this Talos version does not know is "is not registered".
        if ! talosctl get "${res}" --nodes "${node}" --endpoints "${ENDPOINT}" -o yaml \
            >"${tmp}/out" 2>"${tmp}/err"; then
            grep -q 'is not registered' "${tmp}/err" && continue
            echo "${node}: reading ${res} failed; the snapshot is incomplete:" >&2
            cat "${tmp}/err" >&2
            exit 1
        fi
        [[ -s "${tmp}/out" ]] || continue
        # Volatile metadata changes on every reconcile and would drown the
        # real differences.
        yq 'del(.node, .metadata.version, .metadata.created, .metadata.updated)' \
            "${tmp}/out" >"${dir}/${res}.yaml"
    done
    echo "${node}: $(find "${dir}" -name '*.yaml' | wc -l | tr -d ' ') resource files"
done
