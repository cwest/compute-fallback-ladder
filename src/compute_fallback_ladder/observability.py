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

"""Observability: the Transition event the Selector emits.

A team cannot operate a ladder blind. Every time the active rung changes -- and
every time degradation persists past the policy's tolerance -- the Selector
emits a ``Transition`` describing *which* rung is now active, *why*, and (for
alerts) *how long* the system has been degraded. The event kinds and their
meanings are part of the teaching:

* ``initial``          -- the first rung selected on a fresh Selector.
* ``descend``          -- moved to a lower (less preferred) rung because the
                          active rung's capacity became unobtainable.
* ``promote``          -- climbed back to a higher rung whose capacity returned
                          and cleared the promotion hysteresis. This is the
                          under-sold half of the pattern: the ladder is a supply
                          pattern, not a one-way degradation slide.
* ``max_hold_exceeded`` -- an alert: the system has run on a degraded rung longer
                          than ``Policy.max_degraded_seconds``. Not a movement;
                          a signal that silent degradation has persisted.
"""

from __future__ import annotations

from dataclasses import dataclass

TransitionKind = str  # one of: initial, descend, promote, max_hold_exceeded


@dataclass(frozen=True, slots=True)
class Transition:
    """A single observable change in the Selector's state."""

    kind: TransitionKind
    from_rung: str | None
    to_rung: str
    reason: str
    at: float
    quality: float
