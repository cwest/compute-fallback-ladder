# `examples/kubernetes` — the real probe against a kind cluster

The [`KubernetesProbe`](../../src/compute_fallback_ladder/adapters/kubernetes.py)
answers obtainability from a real cluster with `kubectl get nodes -o json`. It is
vendor-neutral — any conformant cluster works — and dependency-free (it shells out
to `kubectl`; there is no Python Kubernetes client dependency).

A laptop `kind` node has no physical accelerator, so the setup script advertises a
**fake extended resource** (`cfl.dev/accelerator-units`) and an accelerator
**label** (`cfl.dev/accelerator=demo-gpu`) on the node. This is the standard,
device-plugin-free way to give the scheduler and node status accelerator capacity
for a reproducible test. Nothing here pretends to be a real vendor device plugin;
the `cfl.dev/*` names make that explicit.

## Prerequisites

- Docker
- [`kind`](https://kind.sigs.k8s.io/) and
  [`kubectl`](https://kubernetes.io/docs/tasks/tools/)

## Run it

```console
$ examples/kubernetes/setup.sh          # create the cluster + advertise fake capacity
$ python -m examples.kubernetes.demo
  transition: initial -> gpu (selected highest obtainable rung 'gpu')
chosen rung: gpu (quality=1.0, cost=50.0)

$ examples/kubernetes/withdraw.sh       # remove the fake capacity
$ python -m examples.kubernetes.demo
  transition: initial -> cpu (selected highest obtainable rung 'cpu')
chosen rung: cpu (quality=0.5, cost=5.0)
```

The ladder picks the `gpu` rung while the node advertises accelerator capacity,
and descends to the `cpu` floor once the capacity is withdrawn — the same
descent behaviour as the local example, driven by real cluster state instead of a
fake.

## In CI

[`run_ci.sh`](run_ci.sh) runs the whole loop end to end — create, assert the GPU
rung, withdraw, assert the descent to CPU — and exits non-zero on any mismatch.
The [CI workflow](../../.github/workflows/ci.yml) runs it on a `kind` cluster on
every push.

> Note on eventual consistency: after the node-status PATCH, the kubelet mirrors
> the extended resource into `allocatable`, but not instantly. Both `setup.sh` and
> `withdraw.sh` poll until the change is visible in `allocatable` before returning,
> so a demo run immediately afterward never races the reconciliation.
