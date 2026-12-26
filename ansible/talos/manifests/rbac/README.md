# Node reader RBAC

`node-reader.yaml` lets the nodes (group `system:nodes`) get, list and watch
Node objects. Without it a kubelet may read only its own node, and the console
fills with this error:

```text
User "system:node:talos-xxx-yyy" cannot list resource "nodes"
in API group "" at the cluster scope: node "talos-xxx-yyy"
cannot list all nodes, only its own node object
```

It holds a ClusterRole and a ClusterRoleBinding, both named
`system:node-reader`.

## Who applies it

1. `ansible/playbooks/talos/03-bootstrap.yml` applies this file right after the
   cluster bootstrap, before ArgoCD exists.
2. From its first sync on, ArgoCD owns the same two objects:
   `apps/infra/priority-classes/node-reader.yaml` in the argo-apps repo.

A change to the live rules goes into argo-apps, because ArgoCD reverts manual
edits. Keep the rules in this file equal to it.

## Check

```bash
kubectl get clusterrole,clusterrolebinding system:node-reader
kubectl auth can-i list nodes --as=system:node:probe --as-group=system:nodes
```

## Apply by hand

Needed only when ArgoCD is not running. From the repo root:

```bash
kubectl --kubeconfig ansible/talos/configs/kubeconfig \
  apply -f ansible/talos/manifests/rbac/node-reader.yaml
```
