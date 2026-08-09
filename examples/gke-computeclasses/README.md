# `examples/gke-computeclasses` — the pattern shipping in a real product

This example is a worked GKE **custom ComputeClass** manifest,
[`computeclass.yaml`](computeclass.yaml), annotated to map each field onto the
Compute Fallback Ladder vocabulary. It is the proof the pattern is real and
already shipping — and precisely why a **vendor-neutral** reference implementation
(the rest of this repo) matters: today GKE ComputeClasses are the main thing that
implements the Ladder, and a pattern whose only implementation is one vendor's
product is harder to adopt across the industry.

Google Cloud appears here as an **example**, never as a dependency of the core
library.

## The mapping

| Pattern vocabulary | GKE ComputeClass field | What it does |
|---|---|---|
| **Selector / Ladder** (ordered rungs; pick the highest obtainable) | `spec.priorities` | An ordered list of priority rules; GKE provisions from the first rule whose capacity is obtainable. **Fallback priority IS the selector.** |
| **Promotion** (climb back when the preferred rung frees) | `spec.activeMigration.optimizeRulePriority` | Automatically replaces lower-priority nodes with higher-priority ones when they become available. **Active migration IS promotion.** |
| **Floor rung** (always serves something) | the last, CPU-only entry in `spec.priorities` | A broadly-available machine family GKE can always fall back to. |
| **Policy** (movement timing) | `spec.autoscalingPolicy` | The closest GKE analog to the library's `Policy`; tunes consolidation timing. Not identical to promotion hysteresis / max-hold. |

## The honest caveat (verbatim from the GKE docs)

> Custom ComputeClasses influence autoscaling decisions but are not considered by
> kube-scheduler.

A ComputeClass steers the **cluster autoscaler** — which nodes GKE *provisions* —
not the per-Pod scheduling decision. The docs add: *"During Pod scheduling, the
scheduler might not prioritize nodes with higher custom ComputeClass priorities,
even when existing nodes are available across various priorities."* So this is the
autoscaling arm of the Ladder, not a scheduling guarantee. Carry that caveat
whenever you cite ComputeClasses as a Ladder implementation.

Source (verify the fields and the caveat against the live doc):
<https://cloud.google.com/kubernetes-engine/docs/concepts/about-custom-compute-classes>

## Validate the manifest

This manifest targets a real GKE cluster (it is not applied by CI, which uses a
vendor-neutral `kind` cluster). To lint the YAML shape locally:

```console
$ python -c "import yaml, sys; yaml.safe_load(open('examples/gke-computeclasses/computeclass.yaml')); print('valid YAML')"
```

To apply it, you need a GKE cluster with custom ComputeClasses enabled; see the
GKE doc linked above.

## Proven against a live cluster

This example has been applied for real (not `--dry-run`) against a live GKE
cluster. The session — including the two fields the API server injects
(`whenUnsatisfiable` and `nodePoolAutoCreation`), the floor behavior, and a
demonstrated descent — is recorded in [`VERIFIED.md`](VERIFIED.md), with the raw
command transcript in [`verify-session.log`](verify-session.log). One honest
limit is documented there: the promotion / climb-back arm was **not** observed in
that environment, so descent and floor behavior may be cited as verified live
while promotion may not.
