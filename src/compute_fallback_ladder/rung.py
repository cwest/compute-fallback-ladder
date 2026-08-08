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

"""The core value objects of the pattern: Requirement and Rung.

A ``Rung`` is one substitution tier. Its whole reason to exist is to be an
*explicit, inspectable* declaration of three things a reader can point at:

* what compute it needs (``Requirement``),
* what it costs (``cost``, an abstract per-unit-of-work number -- no currency,
  no invented benchmark),
* and what quality it delivers (``quality``, in ``[0.0, 1.0]`` relative to the
  preferred rung).

Rungs carry no behaviour. The behaviour lives in the Selector.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Requirement:
    """What a rung needs from the compute supply.

    ``accelerator`` is a vendor-neutral label (e.g. ``"H100"``, ``"A100"``,
    ``"TPU-v5e"``) or ``None`` for a CPU-only rung. ``count`` is how many of
    that accelerator; ``0`` for CPU-only. ``memory_gib`` is the host memory
    the rung needs.
    """

    accelerator: str | None
    count: int
    memory_gib: int

    def __post_init__(self) -> None:
        if self.count < 0:
            raise ValueError(f"count must be >= 0, got {self.count}")
        if self.memory_gib < 0:
            raise ValueError(f"memory_gib must be >= 0, got {self.memory_gib}")


@dataclass(frozen=True, slots=True)
class Rung:
    """One tier of the ladder: a named, costed, quality-rated compute target."""

    name: str
    requirement: Requirement
    cost: float
    quality: float

    def __post_init__(self) -> None:
        if not self.name:
            raise ValueError("rung name must be non-empty")
        if not (0.0 <= self.quality <= 1.0):
            raise ValueError(
                f"quality must be in [0.0, 1.0], got {self.quality}"
            )
        if self.cost < 0:
            raise ValueError(f"cost must be >= 0, got {self.cost}")
