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

"""The Ladder: the ordered rungs plus the policy that governs movement on them.

The Ladder is the pattern's central artifact -- the thing a reader points at in
an architecture diagram. It is deliberately inert: it holds the rungs and the
policy and validates the invariants, but it makes no runtime decisions. Those
belong to the Selector.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from compute_fallback_ladder.rung import Rung


@dataclass(frozen=True, slots=True)
class Policy:
    """The rules the Selector obeys when moving between rungs.

    ``promotion_hysteresis`` -- how many consecutive selections a higher rung
    must be observed obtainable before the Selector promotes to it. ``1`` means
    promote as soon as it is obtainable; larger values damp thrash from a
    flapping capacity signal. Descent is never subject to hysteresis: you cannot
    run on capacity you do not have.

    ``max_degraded_seconds`` -- how long the Selector tolerates running on a
    degraded (below-preferred) rung before emitting a ``max_hold_exceeded``
    observability alert. ``None`` disables the alert. This bounds *silent*
    degradation; it does not itself force any movement.
    """

    promotion_hysteresis: int = 1
    max_degraded_seconds: float | None = None

    def __post_init__(self) -> None:
        if self.promotion_hysteresis < 0:
            raise ValueError(
                f"promotion_hysteresis must be >= 0, got {self.promotion_hysteresis}"
            )
        if self.max_degraded_seconds is not None and self.max_degraded_seconds < 0:
            raise ValueError(
                f"max_degraded_seconds must be >= 0, got {self.max_degraded_seconds}"
            )


@dataclass(frozen=True, slots=True)
class Ladder:
    """An ordered set of rungs (most preferred first) plus a Policy.

    Invariants, validated at construction:

    * at least one rung,
    * rung names are unique (they identify transitions in observability),
    * the floor (last) rung must be always-obtainable -- CPU-only, i.e. its
      requirement declares no accelerator. This is what guarantees the Selector
      can always serve something.
    """

    rungs: list[Rung]
    policy: Policy = field(default_factory=Policy)

    def __post_init__(self) -> None:
        if not self.rungs:
            raise ValueError("a Ladder needs at least one rung")
        names = [r.name for r in self.rungs]
        if len(names) != len(set(names)):
            raise ValueError(f"rung names must be unique, got {names}")
        if self.floor.requirement.accelerator is not None:
            raise ValueError(
                "the floor (last) rung must be CPU-only (accelerator=None) so it "
                f"is always obtainable; got {self.floor.requirement.accelerator!r}"
            )

    @property
    def floor(self) -> Rung:
        """The always-obtainable rung at the bottom of the ladder."""
        return self.rungs[-1]

    def index_of(self, name: str) -> int:
        """Return the preference index of the named rung (0 == most preferred)."""
        for i, r in enumerate(self.rungs):
            if r.name == name:
                return i
        raise KeyError(name)
