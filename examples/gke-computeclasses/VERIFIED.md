<!--
Copyright 2026 Casey West

Licensed under the Apache License, Version 2.0 (the "License");
you may not use this file except in compliance with the License.
You may obtain a copy of the License at

    http://www.apache.org/licenses/LICENSE-2.0

Unless required by applicable law or agreed to in writing, software
distributed under the License is distributed on an "AS IS" BASIS,
WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
See the License for the specific language governing permissions and
limitations under the License.
-->

# Live-sandbox verification of the GKE ComputeClass ladder

Before this file existed, [`computeclass.yaml`](computeclass.yaml) had only ever
had `kubectl apply --dry-run=server` run against it. Nothing was persisted, no
node was provisioned, no fallback was exercised. This document records a real,
non-dry-run session against a live [GKE](https://cloud.google.com/kubernetes-engine/docs/concepts/about-custom-compute-classes)
cluster so the example is proven, not asserted.

- **Cluster:** `spot-demo`, region `us-central1`, GKE control plane
  `v1.36.2-gke.2064000` (4-node `e2-standard-4` `default-pool`).
- **Date:** 2026-08-09 (all timestamps in the transcript are UTC).
- **Raw transcript:** [`verify-session.log`](verify-session.log) — every command
  and its real output, in order. This file summarizes it; the log is the
  evidence.

## What was proven, and what was not

| Ladder property | GKE mechanism | Result |
|---|---|---|
| **Real apply** (not dry-run) | `kubectl apply` of the manifest | **Proven.** The `ComputeClass` object was created and read back from the API server. |
| **Injected fields** | `whenUnsatisfiable`, `nodePoolAutoCreation` | **Proven present.** The API server always sets both; the shipped manifest was silent about them. |
| **Floor behavior** | `whenUnsatisfiable: DoNotScaleUp` | **Proven.** With the shipped defaults, a Pod targeting the class stayed `Pending` with `NotTriggerScaleUp`, and the class reported `CrdMisconfigured`. |
| **Descent** | `spec.priorities` + autoscaler | **Proven.** An unobtainable top rung forced GKE to provision a node from a lower, obtainable rung; the Pod ran there. |
| **Promotion / climb-back** | `spec.activeMigration.optimizeRulePriority` | **NOT proven in this environment.** No climb to the higher rung was observed within the session window. See the honest caveat below. |

## The two injected fields (the first surprise)

Applying the shipped manifest and reading it back showed the API server had
injected two fields the worked example never declared
(transcript STEP 1, lines 34–41):

```yaml
  nodePoolAutoCreation:
    enabled: false
  whenUnsatisfiable: DoNotScaleUp
```

Worse, the object was immediately **unhealthy** (transcript lines 42–54):

```
  reason: NapDisabledAndNoMatchingNodegroups
  message: Crd with NAP disabled should have at least one matching nodepool with autoscaling enabled.
  type: CrdMisconfigured
```

The shipped example's rungs are `a3-highgpu-8g`, `a2-highgpu-8g`,
`g2-standard-48`, and the `n4` family. The cluster's only node pool is
`e2-standard-4`, which matches no rung. With `nodePoolAutoCreation.enabled:
false`, GKE cannot create a matching pool, so the class has nothing to work with.

## Floor behavior: `DoNotScaleUp` places nothing (transcript STEP 1b)

A Pod requesting the shipped class via
`nodeSelector: cloud.google.com/compute-class: fallback-ladder-example` stayed
`Pending`:

```
NAME          READY   STATUS    RESTARTS   AGE
floor-probe   0/1     Pending   0          55s

REASON              MESSAGE
FailedScheduling    ... didn't match Pod's node affinity/selector ...
NotTriggerScaleUp   Pod didn't trigger scale-up:
```

This is the floor: when no rung is obtainable **and** auto-creation is off, GKE
scales nothing up. That is the opposite of the library's "the floor rung must
always serve something." The field that governs it, `whenUnsatisfiable`, was
never in the shipped manifest — so the example inherited a floor behavior it
never stated.

## Descent: proven (transcript STEP 2)

To exercise the descent arm without GPU cost, the session used a mechanism-demo
class (NOT the shipped GPU manifest): rung 0 = `m2-ultramem-208`, which has a
**hard regional quota of 0** in this project (so it is deterministically
unobtainable), rung 1 = `e2-standard-4`. Auto-creation was enabled and
`whenUnsatisfiable: ScaleUpAnyway`.

GKE first tried the top rung, then descended (transcript lines 120, 126–148):

```
TriggeredScaleUp   Pod triggered scale-up: [{ ... instanceGroups/nap-m2-ultrame-208-...-temporary-mig-... 0->1 ... }]
...
Scheduled          Successfully assigned default/ladder-probe-... to gke-spot-demo-nap-e2-standard-4-...

NAME                                                  INSTANCE-TYPE   COMPUTE-CLASS
gke-spot-demo-nap-e2-standard-4-1xwc5-370106df-76xs   e2-standard-4   fallback-ladder-demo
```

GKE created a temporary MIG for the `m2` rung, could not fill it (quota 0), and
**auto-created a node pool from the next rung** (`e2-standard-4`). The Pod ran on
the descended rung. Descent works.

## Promotion: NOT proven here (honest caveat — transcript STEP 3)

The climb-back arm (`activeMigration.optimizeRulePriority`) could not be
demonstrated in this sandbox:

- After making `n2-standard-4` the preferred rung, in-place active migration did
  not move the running Pod off the `e2` node within ~8 minutes.
- On a fresh reschedule, GKE expanded the **existing** `e2` node pool from the
  descent phase rather than creating an `n2` pool for the now-preferred rung. No
  `n2` node was ever created (transcript lines 179–221).

The confound: a standing lower-rung node pool made reusing `e2` cheaper for the
autoscaler than climbing to `n2`. A cleaner test would flip a higher rung from
unobtainable to obtainable (e.g. a quota grant) with no standing lower-rung pool
and allow a longer consolidation window; the sandbox service account cannot
change quota synchronously, so that lever was not available.

**Consequence for anything citing this repo:** descent and floor behavior may be
described as verified live; the promotion / climb-back arm may not. It remains a
documented GKE capability, not a locally-observed one.

## Teardown (transcript STEP 7 + verification)

The demo workload, both `ComputeClass` objects, and the auto-created node pool
were deleted. The cluster was confirmed back to its original state: only
`default-pool` with its 4 `e2-standard-4` nodes, the 6 built-in ComputeClasses,
and no stray MIGs or instances (transcript lines 241–268). The repository is
private and stays private.

## Reproducing

The mechanism-demo manifests used above are intentionally not committed (they
depend on this project's specific quota limits). The **shipped** example
([`computeclass.yaml`](computeclass.yaml)) now declares `whenUnsatisfiable` and
`nodePoolAutoCreation` explicitly, with the floor behavior explained inline, so a
reader sees the fields the API server would otherwise inject silently. To apply
it you need a GKE cluster with node auto-provisioning enabled and quota for at
least one rung; see the
[custom ComputeClass documentation](https://cloud.google.com/kubernetes-engine/docs/concepts/about-custom-compute-classes).
