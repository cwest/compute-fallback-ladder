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
- **Raw transcripts:** [`verify-session.log`](verify-session.log) records the
  descent and floor run; [`promote-session.log`](promote-session.log) records the
  later promotion / climb-back run. Every command and its real output, in order.
  This file summarizes both; the logs are the evidence.

Between them the two transcripts show the **complete cycle**: descent to a lower
rung when the top rung is unobtainable, the `DoNotScaleUp` floor, and the
climb back to a higher rung when its capacity returns.

## What was proven

| Ladder property | GKE mechanism | Result |
|---|---|---|
| **Real apply** (not dry-run) | `kubectl apply` of the manifest | **Proven.** The `ComputeClass` object was created and read back from the API server. |
| **Injected fields** | `whenUnsatisfiable`, `nodePoolAutoCreation` | **Proven present.** The API server always sets both; the shipped manifest was silent about them. |
| **Floor behavior** | `whenUnsatisfiable: DoNotScaleUp` | **Proven.** With the shipped defaults, a Pod targeting the class stayed `Pending` with `NotTriggerScaleUp`, and the class reported `CrdMisconfigured`. |
| **Descent** | `spec.priorities` + autoscaler | **Proven.** An unobtainable top rung forced GKE to provision a node from a lower, obtainable rung; the Pod ran there. |
| **Promotion / climb-back** | `spec.activeMigration.optimizeRulePriority` | **Proven** ([`promote-session.log`](promote-session.log)). When a higher rung became obtainable, GKE created a higher-rung node, cordoned and drained the lower node, moved the Pod up, and deleted the drained node. Full climb-back took **5m41s**. |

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

## Why promotion was not seen the first time (diagnosis, written before the retest)

The first run left promotion unproven and said so. Before retesting, the reason
was diagnosed against the GKE
[active migration](https://cloud.google.com/kubernetes-engine/docs/concepts/about-custom-compute-classes)
documentation, which states the exact sequence `optimizeRulePriority` performs:
GKE **creates a new higher-priority node**, **cordons** the lower node,
**drains** it (evicting Pods, subject to `PodDisruptionBudget` and
`terminationGracePeriodSeconds`), lets the controller reschedule the Pod onto the
new node, then **deletes** the drained node. Promotion is node replacement driven
by the autoscaler, not an in-place move and not a scheduler decision.

Measured against that mechanism, the first run's test had three defects:

1. **It never restored the original top rung.** The top rung was `m2` (regional
   quota 0), which stayed unobtainable the whole time. The run instead swapped in
   a *different* machine type (`n2`) as a new rung 0 — rewriting the ladder rather
   than letting the preferred rung's capacity return.
2. **A standing lower-rung pool absorbed the workload.** The `e2` NAP pool created
   during descent was still present. When the Pod was force-rescheduled, expanding
   that cheap existing pool beat creating an `n2` pool, so no climb happened.
3. **The window was too short.** ~8 minutes in-place is below the
   `consolidationDelayMinutes: 5` plus node-create plus drain budget.

None of this pointed at a missing field: the shipped example already declares
`activeMigration.optimizeRulePriority: true` and `nodePoolAutoCreation.enabled:
true`, which is exactly what promotion needs. The gap was the test, not the config.

## Promotion: proven (transcript `promote-session.log`)

The retest removed all three defects. Starting from a genuinely descended state
(rung 0 `m2-ultramem-208`, quota 0, unobtainable; floor `e2-standard-4`), a higher
rung was made genuinely obtainable — rung 0 set to `n2-standard-4`, a family with
**no standing node pool** in the cluster, so GKE had to *create* a higher-rung
node rather than reuse a cheap existing one. The Pod was left **running** on the
floor node; nothing was deleted or rescheduled by hand. Active migration did the
rest.

The climb-back ran exactly as the documented mechanism predicts:

```
2026-08-09T18:14:01Z  n2 made the obtainable top rung (promotion triggered)
2026-08-09T18:18:31Z  TriggeredScaleUp on nap-n2-standard-4-*  (GKE creates the higher-rung node)
2026-08-09T18:19:22Z  new n2 node NodeReady
2026-08-09T18:19:33Z  e2 floor node: ScaleDown "marked the node as toBeDeleted/unschedulable" (cordon+drain)
2026-08-09T18:19:34Z  Pod rescheduled onto the n2 node
2026-08-09T18:19:42Z  Pod Started on the n2 node
~2026-08-09T18:23:55Z drained e2 node deleted; its empty NAP pool removed
```

Node view at the moment of transition (transcript "PROMOTION captured"): the `e2`
node reads `Ready,SchedulingDisabled` (cordoned) while a fresh
`n2-standard-4` node carries the Pod:

```
gke-spot-demo-nap-e2-standard-4-1mnvx-...   Ready,SchedulingDisabled   e2-standard-4   fallback-ladder-promo
gke-spot-demo-nap-n2-standard-4-sb6dl-...   Ready                      n2-standard-4   fallback-ladder-promo
```

Crucially, GKE **created a new `n2` node pool** (`nap-n2-standard-4-sb6dla9h`)
instead of expanding the standing `e2` pool — the first run's confound is gone.

**Promotion duration: 5 minutes 41 seconds**, from making the higher rung
obtainable (18:14:01Z) to the Pod running on it (18:19:42Z). The bulk of that is
the `consolidationDelayMinutes: 5` gate before GKE acts; the node create, drain,
and reschedule together took under a minute once triggered. Tune promotion
promptness with `spec.autoscalingPolicy` — a shorter `consolidationDelayMinutes`
trades a faster climb for more churn.

## Teardown (both transcripts, STEP 7 + verification)

Each run deleted its demo workload, `ComputeClass` objects, and any auto-created
node pool, and confirmed the cluster back to its original state: only
`default-pool` with its 4 `e2-standard-4` nodes, the 6 built-in ComputeClasses,
and no stray MIGs or instances. The repository is private and stays private.

## Reproducing

The mechanism-demo manifests used above are intentionally not committed (they
depend on this project's specific quota limits). The **shipped** example
([`computeclass.yaml`](computeclass.yaml)) declares `whenUnsatisfiable`,
`nodePoolAutoCreation`, and `activeMigration.optimizeRulePriority` explicitly,
with the floor and promotion behavior explained inline, so a reader sees the
fields the API server would otherwise inject silently and the field that drives
the climb-back. To apply it you need a GKE cluster with node auto-provisioning
enabled and quota for at least one rung; to see promotion, start on a lower rung
and make a higher rung obtainable (without a standing pool of it) and wait past
`consolidationDelayMinutes`. See the
[custom ComputeClass documentation](https://cloud.google.com/kubernetes-engine/docs/concepts/about-custom-compute-classes).
