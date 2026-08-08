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

"""A vendor-neutral CapacityProbe backed by Kubernetes node schedulability.

Every cloud speaks Kubernetes, so "is there a Ready node that can host this
requirement right now?" is a portable, vendor-neutral obtainability signal. This
adapter answers it with ``kubectl get nodes -o json`` -- no python kubernetes
client dependency, keeping the package dependency-free. The command runner is
injected, so it is fully unit-testable with canned JSON and exercised end to end
against a real kind cluster in the kubernetes example.

Mapping from the pattern's Requirement onto a node:

* A CPU-only requirement (``accelerator is None``) is obtainable iff at least one
  node is ``Ready``.
* An accelerator requirement is obtainable iff at least one **single** Ready node
  both carries the matching accelerator label (e.g. ``cfl.dev/accelerator=A100``)
  and has enough allocatable units of the accelerator resource (e.g.
  ``nvidia.com/gpu``) to host the whole request. Scheduling is per-node, so
  capacity is NOT summed across nodes -- an 8-GPU pod needs one 8-GPU node.

The probe is best-effort and side-effect free: it observes, it does not reserve.
If it cannot reach the cluster it returns ``False`` (it must never claim
obtainable on an error).
"""

from __future__ import annotations

import json
import subprocess
from collections.abc import Callable

from compute_fallback_ladder.probe import CapacityProbe
from compute_fallback_ladder.rung import Requirement

# A Ready node's "allocatable" accelerator resource is an integer count string.

Runner = Callable[[], str]
"""Returns the raw stdout of `kubectl get nodes -o json`."""


def _default_runner() -> str:
    return subprocess.run(
        ["kubectl", "get", "nodes", "-o", "json"],
        capture_output=True,
        text=True,
        check=True,
        timeout=15,
    ).stdout


def _node_is_ready(node: dict) -> bool:
    for cond in node.get("status", {}).get("conditions", []):
        if cond.get("type") == "Ready":
            return cond.get("status") == "True"
    return False


class KubernetesProbe(CapacityProbe):
    """CapacityProbe that reads node schedulability from a Kubernetes cluster."""

    def __init__(
        self,
        *,
        accelerator_resource: str = "nvidia.com/gpu",
        accelerator_label: str = "cfl.dev/accelerator",
        runner: Runner = _default_runner,
    ) -> None:
        self._accelerator_resource = accelerator_resource
        self._accelerator_label = accelerator_label
        self._runner = runner

    def is_obtainable(self, requirement: Requirement) -> bool:
        try:
            payload = json.loads(self._runner())
        except Exception:
            # Best-effort: an unreachable cluster is not "obtainable".
            return False

        nodes = payload.get("items", [])
        ready_nodes = [n for n in nodes if _node_is_ready(n)]

        if requirement.accelerator is None:
            return len(ready_nodes) > 0

        for node in ready_nodes:
            if self._node_can_host(node, requirement):
                return True
        return False

    def _node_can_host(self, node: dict, requirement: Requirement) -> bool:
        labels = node.get("metadata", {}).get("labels", {})
        if labels.get(self._accelerator_label) != requirement.accelerator:
            return False
        allocatable = node.get("status", {}).get("allocatable", {})
        available = _parse_count(allocatable.get(self._accelerator_resource, "0"))
        return available >= requirement.count


def _parse_count(value: str) -> int:
    """Parse an integer accelerator count from a Kubernetes quantity string."""
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0
