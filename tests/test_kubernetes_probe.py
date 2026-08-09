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

"""Behavioral tests for the KubernetesProbe adapter.

The adapter is vendor-neutral: it asks a Kubernetes cluster "is there a
schedulable node that can satisfy this requirement right now?" via
``kubectl get nodes -o json``, and maps the pattern's Requirement onto node
allocatable resources and labels. It shells out (no python kubernetes client
dependency), so the command runner is injected and these tests drive it with
canned kubectl JSON -- no real cluster needed. The kubernetes *example* exercises
it end to end against a real kind cluster in CI.
"""

import json

from compute_fallback_ladder import Requirement
from compute_fallback_ladder.adapters.kubernetes import KubernetesProbe


def _nodes(*nodes):
    """Build a kubectl `get nodes -o json` payload from (labels, allocatable)."""
    items = []
    for labels, allocatable, ready in nodes:
        items.append(
            {
                "metadata": {"labels": labels},
                "status": {
                    "allocatable": allocatable,
                    "conditions": [
                        {"type": "Ready", "status": "True" if ready else "False"}
                    ],
                },
                "spec": {},
            }
        )
    return json.dumps({"items": items})


def test_cpu_only_requirement_obtainable_with_any_ready_node():
    runner = lambda: _nodes(({}, {"cpu": "4", "memory": "16Gi"}, True))
    probe = KubernetesProbe(accelerator_resource="nvidia.com/gpu", runner=runner)
    assert probe.is_obtainable(Requirement(None, 0, 8)) is True


def test_cpu_only_requirement_unobtainable_with_no_ready_nodes():
    runner = lambda: _nodes(({}, {"cpu": "4", "memory": "16Gi"}, False))
    probe = KubernetesProbe(accelerator_resource="nvidia.com/gpu", runner=runner)
    assert probe.is_obtainable(Requirement(None, 0, 8)) is False


def test_gpu_requirement_obtainable_when_node_has_enough_allocatable_gpus():
    runner = lambda: _nodes(
        (
            {"cfl.dev/accelerator": "A100"},
            {"cpu": "48", "memory": "192Gi", "nvidia.com/gpu": "8"},
            True,
        )
    )
    probe = KubernetesProbe(
        accelerator_resource="nvidia.com/gpu",
        accelerator_label="cfl.dev/accelerator",
        runner=runner,
    )
    assert probe.is_obtainable(Requirement("A100", 8, 80)) is True


def test_gpu_requirement_unobtainable_when_not_enough_allocatable():
    runner = lambda: _nodes(
        (
            {"cfl.dev/accelerator": "A100"},
            {"cpu": "48", "memory": "192Gi", "nvidia.com/gpu": "4"},
            True,
        )
    )
    probe = KubernetesProbe(
        accelerator_resource="nvidia.com/gpu",
        accelerator_label="cfl.dev/accelerator",
        runner=runner,
    )
    assert probe.is_obtainable(Requirement("A100", 8, 80)) is False


def test_gpu_requirement_unobtainable_when_accelerator_label_mismatches():
    runner = lambda: _nodes(
        (
            {"cfl.dev/accelerator": "H100"},
            {"cpu": "48", "memory": "192Gi", "nvidia.com/gpu": "8"},
            True,
        )
    )
    probe = KubernetesProbe(
        accelerator_resource="nvidia.com/gpu",
        accelerator_label="cfl.dev/accelerator",
        runner=runner,
    )
    # Asking for A100 but the only GPU node is labelled H100.
    assert probe.is_obtainable(Requirement("A100", 8, 80)) is False


def test_not_ready_gpu_node_does_not_count():
    runner = lambda: _nodes(
        (
            {"cfl.dev/accelerator": "A100"},
            {"cpu": "48", "memory": "192Gi", "nvidia.com/gpu": "8"},
            False,  # NotReady
        )
    )
    probe = KubernetesProbe(
        accelerator_resource="nvidia.com/gpu",
        accelerator_label="cfl.dev/accelerator",
        runner=runner,
    )
    assert probe.is_obtainable(Requirement("A100", 8, 80)) is False


def test_gpu_capacity_summed_is_per_node_not_cluster_wide():
    # Scheduling is per-node: two nodes with 4 GPUs each cannot satisfy a single
    # 8-GPU pod requirement. The probe checks a single node can host the request.
    runner = lambda: _nodes(
        (
            {"cfl.dev/accelerator": "A100"},
            {"nvidia.com/gpu": "4", "memory": "192Gi"},
            True,
        ),
        (
            {"cfl.dev/accelerator": "A100"},
            {"nvidia.com/gpu": "4", "memory": "192Gi"},
            True,
        ),
    )
    probe = KubernetesProbe(
        accelerator_resource="nvidia.com/gpu",
        accelerator_label="cfl.dev/accelerator",
        runner=runner,
    )
    assert probe.is_obtainable(Requirement("A100", 8, 80)) is False
    assert probe.is_obtainable(Requirement("A100", 4, 80)) is True


def test_runner_error_is_treated_as_unobtainable_for_accelerators():
    def boom():
        raise RuntimeError("kubectl not reachable")

    probe = KubernetesProbe(
        accelerator_resource="nvidia.com/gpu", runner=boom
    )
    # A probe is best-effort; if it cannot see the cluster it must not claim
    # obtainable. CPU floor stays obtainable only via the in-memory floor, not
    # here -- the k8s probe returns False on error.
    assert probe.is_obtainable(Requirement("A100", 1, 80)) is False
