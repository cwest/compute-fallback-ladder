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

"""The CapacityProbe seam: "can I actually get this right now?"

This is the pluggable boundary of the pattern. The core ships two things here:

* ``InMemoryProbe`` -- a deterministic fake for tests and the local demo, where
  capacity is a value you set and can withdraw or restore at will.

The real ``KubernetesProbe`` lives in ``adapters.kubernetes`` so the core stays
dependency-free and cloud-neutral; importing the core never imports an adapter.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from compute_fallback_ladder.rung import Requirement


class CapacityProbe(ABC):
    """Abstract seam. A probe answers one question about one Requirement.

    Implementations MUST be side-effect free with respect to the supply: a probe
    observes obtainability, it does not reserve or consume capacity. It is a
    best-effort signal (capacity can vanish between the probe and the launch),
    which is why the Selector re-probes rather than trusting a cached answer.
    """

    @abstractmethod
    def is_obtainable(self, requirement: Requirement) -> bool:
        """Return True iff ``requirement`` can be satisfied right now."""
        raise NotImplementedError


class InMemoryProbe(CapacityProbe):
    """A deterministic fake whose available capacity is a mutable dict.

    A CPU-only requirement (``accelerator is None``) is always obtainable: it is
    the floor of the ladder, the rung that must always serve something.
    """

    def __init__(self, available: dict[str, int] | None = None) -> None:
        self._available: dict[str, int] = dict(available or {})

    def set_available(self, accelerator: str, count: int) -> None:
        """Set (or withdraw, with ``count=0``) available units of one kind."""
        self._available[accelerator] = count

    def is_obtainable(self, requirement: Requirement) -> bool:
        if requirement.accelerator is None:
            return True
        return self._available.get(requirement.accelerator, 0) >= requirement.count
