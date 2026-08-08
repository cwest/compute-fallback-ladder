# Copyright 2026 Casey West
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Run the ladder against a real Kubernetes cluster (kind/minikube).

This example uses the real ``KubernetesProbe``, which shells out to
``kubectl get nodes -o json``. It is vendor-neutral: any conformant cluster
works. Because a laptop kind cluster has no physical accelerators, the setup
script advertises a *fake extended resource* (``cfl.dev/accelerator-units``) and
an accelerator *label* on the node -- the standard, device-plugin-free way to make
the scheduler and node status show accelerator capacity for a reproducible demo.

Run it:

    examples/kubernetes/setup.sh          # create kind cluster + fake capacity
    python -m examples.kubernetes.demo    # probe it, print the chosen rung
    examples/kubernetes/withdraw.sh       # remove the fake capacity
    python -m examples.kubernetes.demo    # watch it descend to CPU

See examples/kubernetes/README.md for the full walk-through.
"""

from __future__ import annotations

import sys

from compute_fallback_ladder import Ladder, Policy, Requirement, Rung, Selector
from compute_fallback_ladder.adapters.kubernetes import KubernetesProbe

# The fake extended resource the setup script advertises on the kind node, and
# the label it applies. These match what a real GPU device plugin + node labeller
# would set (e.g. nvidia.com/gpu and a node-feature-discovery label); we use
# cfl.dev/* names so nothing here pretends to be a real vendor plugin.
ACCELERATOR_RESOURCE = "cfl.dev~1accelerator-units"  # JSON-Pointer-escaped for setup
ACCELERATOR_RESOURCE_KEY = "cfl.dev/accelerator-units"
ACCELERATOR_LABEL = "cfl.dev/accelerator"


def build_ladder() -> Ladder:
    return Ladder(
        rungs=[
            Rung("gpu", Requirement("demo-gpu", 1, 16), cost=50.0, quality=1.0),
            Rung("cpu", Requirement(None, 0, 4), cost=5.0, quality=0.5),
        ],
        policy=Policy(promotion_hysteresis=1),
    )


def main() -> int:
    probe = KubernetesProbe(
        accelerator_resource=ACCELERATOR_RESOURCE_KEY,
        accelerator_label=ACCELERATOR_LABEL,
    )
    selector = Selector(build_ladder(), probe, on_transition=lambda e: print(
        f"  transition: {e.kind} -> {e.to_rung} ({e.reason})"
    ))
    try:
        rung = selector.select()
    except Exception as exc:  # pragma: no cover - defensive for a missing cluster
        print(f"could not probe the cluster: {exc}", file=sys.stderr)
        print("is kubectl on PATH and a cluster reachable? run setup.sh first.",
              file=sys.stderr)
        return 2
    print(f"chosen rung: {rung.name} (quality={rung.quality}, cost={rung.cost})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
