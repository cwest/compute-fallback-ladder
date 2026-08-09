<!-- repo:managed -->
# Compute Fallback Ladder

**Keep a workload correct and available when its preferred compute is
unobtainable — by descending an ordered ladder of substitution rungs until one is
obtainable, and climbing back up when the preferred rung frees.**

The descent is only half the pattern. The **climb-back (promotion)** is what makes
this a *supply* pattern rather than a one-way degradation slide: when the preferred
rung's capacity returns, the workload migrates back up under policy. A "ladder"
reads as purely downward — resist that framing; the promotion arm is load-bearing.

This is a small, **vendor-neutral, dependency-free reference implementation** — a
teaching artifact you can read in one sitting and `pip install`, not a framework.
It is not a scheduler, a control plane, or a Kubernetes operator. Cloud products
appear here only as **examples** of the pattern, never as dependencies of the core.

> This is a reference implementation. It ships no benchmarks, claims no production
> adoption, and invents no performance numbers. Its job is to make the pattern
> concrete in code.

## The pattern in 20 lines

```python
from compute_fallback_ladder import (
    Ladder, Policy, Requirement, Rung, Selector, InMemoryProbe,
)

ladder = Ladder(rungs=[
    Rung("preferred", Requirement("H100", 8, 640), cost=100.0, quality=1.0),
    Rung("alternate", Requirement("A100", 8, 320), cost=60.0,  quality=0.9),
    Rung("cpu",       Requirement(None,  0, 64),   cost=5.0,   quality=0.4),  # floor: always serves
], policy=Policy(promotion_hysteresis=2))

probe = InMemoryProbe(available={"H100": 8, "A100": 8})
selector = Selector(ladder, probe, on_transition=print)

selector.select()                 # -> preferred (highest obtainable now)
probe.set_available("H100", 0)    # preferred capacity withdrawn
selector.select()                 # -> alternate (immediate descent)
probe.set_available("H100", 8)    # capacity returns...
selector.select(); selector.select()  # -> preferred (promoted after hysteresis clears)
```

Run the 30-second demo without writing any code:

```console
$ python -m examples.local.demo
```

## The core abstraction

| Concept | What it is |
|---|---|
| **`Rung`** | One substitution tier: what it needs (`Requirement`: accelerator kind / count / memory), what it costs, what quality it delivers. |
| **`Ladder`** | The ordered rungs (most preferred first) plus a `Policy`. The floor rung must be CPU-only so it is always obtainable. |
| **`Selector`** | Picks the **highest obtainable rung right now**. Descent is immediate; promotion is gated by hysteresis. This is the heart of the pattern. |
| **`CapacityProbe`** | The pluggable seam: *"can I actually get this right now?"* Ships an `InMemoryProbe` fake and a real, vendor-neutral `KubernetesProbe`. |
| **Promotion** | The climb-back, built into the `Selector` under `Policy`. |
| **`Transition`** | The observability event emitted on every change: which rung is active, why, and every transition — including a `max_hold_exceeded` alert when degradation persists too long. |

## Install

```console
$ pip install compute-fallback-ladder      # core: zero runtime dependencies
$ pip install 'compute-fallback-ladder[ml]' # optional: the real-model ml example
```

Requires Python 3.12+.

## Examples

Each example actually runs, and the local + kubernetes examples are exercised end
to end in CI.

- [`examples/local/`](examples/local/) — pure-fake probe, zero cloud. Watch the
  ladder walk down as capacity is withdrawn and climb back when it returns.
- [`examples/kubernetes/`](examples/kubernetes/) — the real `KubernetesProbe`
  against a `kind`/`minikube` cluster. Vendor-neutral, reproducible on a laptop.
- [`examples/gke-computeclasses/`](examples/gke-computeclasses/) — a worked GKE
  custom ComputeClass manifest mapping each field onto the pattern vocabulary:
  fallback priority **is** the selector, active migration **is** promotion (with
  the honest scheduler caveat carried verbatim).
- [`examples/ml_inference/`](examples/ml_inference/) — the motivating case:
  preferred accelerator → alternate → quantized/smaller model → CPU → cached
  answer, with the quality-loss trap demonstrated on a genuinely small open model.

## Mapping the pattern onto the three major clouds

The pattern is cloud-agnostic. Each cloud already provides mechanisms you can wire
into a `CapacityProbe` and a rung ladder. This table maps the vocabulary onto them;
each mechanism is linked to its primary documentation.

| Pattern concept | Google Cloud | AWS | Azure |
|---|---|---|---|
| **Ladder / fallback priority** (ordered rungs) | [GKE custom ComputeClasses — `priorities`](https://cloud.google.com/kubernetes-engine/docs/concepts/about-custom-compute-classes) | (compose from the primitives below) | (compose from the primitives below) |
| **Promotion** (climb back) | [GKE ComputeClasses — active migration](https://cloud.google.com/kubernetes-engine/docs/concepts/about-custom-compute-classes) | (application-driven re-request) | (application-driven re-request) |
| **Preflight / reserved capacity** (higher-assurance rungs) | [DWS flex-start](https://cloud.google.com/kubernetes-engine/docs/how-to/provisioningrequest) · [Compute reservations](https://cloud.google.com/compute/docs/instances/reservations-overview) | [EC2 Capacity Blocks for ML](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/ec2-capacity-blocks.html) · [On-Demand Capacity Reservations](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/ec2-capacity-reservations.html) | [Azure Capacity Reservations](https://learn.microsoft.com/en-us/azure/virtual-machines/capacity-reservation-overview) |
| **Cheaper / interruptible rungs** (lower on the ladder) | [GKE Spot VMs](https://cloud.google.com/kubernetes-engine/docs/concepts/spot-vms) | [EC2 Spot Instances](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/using-spot-instances.html) | [Azure Spot Virtual Machines](https://learn.microsoft.com/en-us/azure/virtual-machines/spot-vms) |

## Lineage — this extends known work, and says so

The Compute Fallback Ladder is not a green field. It generalizes a real lineage
from "one procurement channel" to "supply as a first-class design variable," and
it **contains** the degradation family (its lowest rungs are brownout /
cached-answer) rather than duplicating it. The honest ancestry:

- **Opportunistic computing / cycle scavenging** — Litzkow, Livny & Mutka,
  *Condor — a hunter of idle workstations*, ICDCS 1988
  (doi:10.1109/DCS.1988.12507). Project overview:
  [htcondor.org](https://htcondor.org/htcondor/overview/)
- **Backfill scheduling** — Mu'alem & Feitelson, *Utilization, predictability,
  workloads, and user runtime estimates in scheduling the IBM SP2 with
  backfilling*, IEEE TPDS 2001 (doi:10.1109/71.932708).
  [Bibliographic record](https://dblp.org/rec/journals/tpds/MualemF01.html)
- **Brownout / graceful degradation** — Klein, Maggio, Årzén &
  Hernández-Rodriguez, *Brownout: building more robust cloud applications*, ICSE
  2014 (doi:10.1145/2568225.2568227).
  [Publication record](https://portal.research.lu.se/en/publications/brownout-building-more-robust-cloud-applications)

It is a sibling of the **Circuit Breaker** (Nygard, *Release It!*, 2007): both are
stateful runtime decisions, but the breaker sheds *demand* while the ladder
re-sources *supply*.

## Development

```console
$ pip install -e '.[dev]'
$ pytest
```

The Kubernetes example additionally needs Docker, `kind`, and `kubectl`; see
[`examples/kubernetes/README.md`](examples/kubernetes/README.md).

## License

Apache-2.0. See [LICENSE](LICENSE).
