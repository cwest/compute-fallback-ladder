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

"""The Selector: pick the highest obtainable rung right now, under policy.

This is the heart of the pattern and the part no vendor catalog names today.
Call :meth:`Selector.select` on each scheduling / request cycle; it re-probes
capacity and returns the rung the workload should run on now. It handles both
arms of the ladder:

* **Descent** is immediate and unconditional -- if the active rung's capacity is
  gone, you move down this cycle, because you cannot run on capacity you do not
  have.
* **Promotion** (the climb-back) is gated by ``Policy.promotion_hysteresis`` so a
  flapping capacity signal cannot thrash the workload between rungs. The
  promotion arm is what makes this a *supply* pattern rather than a one-way
  degradation slide -- do not omit it.

The Selector is deliberately not a scheduler and not a control plane. It makes a
decision and reports it; acting on the decision (actually launching on the chosen
rung) is the caller's job.
"""

from __future__ import annotations

import time
from collections.abc import Callable

from compute_fallback_ladder.ladder import Ladder
from compute_fallback_ladder.observability import Transition
from compute_fallback_ladder.probe import CapacityProbe
from compute_fallback_ladder.rung import Rung


class Selector:
    """Stateful chooser of the highest obtainable rung under policy."""

    def __init__(
        self,
        ladder: Ladder,
        probe: CapacityProbe,
        *,
        on_transition: Callable[[Transition], None] | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._ladder = ladder
        self._probe = probe
        self._on_transition = on_transition
        self._clock = clock

        self._active: Rung | None = None
        # Index of the highest rung currently clearing the promotion hysteresis
        # counter, and how many consecutive obtainable observations it has.
        self._promotion_candidate: int | None = None
        self._promotion_streak = 0
        # When the current degraded episode began, and whether we have already
        # alerted for it (so max_hold fires once per episode).
        self._degraded_since: float | None = None
        self._max_hold_alerted = False

    @property
    def active(self) -> Rung | None:
        """The rung currently selected, or None before the first select()."""
        return self._active

    def select(self) -> Rung:
        """Re-probe and return the rung to run on now, emitting any transition."""
        now = self._clock()
        target_index = self._highest_obtainable_index()

        if self._active is None:
            self._set_active(target_index, "initial", now)
            self._track_degradation(target_index, now)
            assert self._active is not None
            return self._active

        active_index = self._ladder.index_of(self._active.name)

        if target_index > active_index:
            # A lower rung is the best obtainable: the active rung's capacity is
            # gone. Descend immediately; hysteresis never blocks a descent.
            self._reset_promotion()
            self._set_active(target_index, "descend", now)
        elif target_index < active_index:
            # A higher rung is obtainable. Promote only after it has cleared the
            # hysteresis streak.
            if self._promotion_cleared(target_index):
                self._reset_promotion()
                self._set_active(target_index, "promote", now)
        else:
            # Best obtainable == active. No movement; a flap resets any
            # in-progress promotion streak toward a higher rung.
            self._reset_promotion()

        assert self._active is not None
        self._track_degradation(self._ladder.index_of(self._active.name), now)
        return self._active

    # --- internals ---------------------------------------------------------

    def _highest_obtainable_index(self) -> int:
        """Index of the most-preferred rung obtainable now (floor guaranteed)."""
        for i, rung in enumerate(self._ladder.rungs):
            if self._probe.is_obtainable(rung.requirement):
                return i
        # The floor is CPU-only and always obtainable, so this is unreachable in
        # practice; return it explicitly to make the guarantee total.
        return len(self._ladder.rungs) - 1

    def _promotion_cleared(self, candidate_index: int) -> bool:
        """Advance the hysteresis streak for candidate_index; True when cleared."""
        if self._promotion_candidate == candidate_index:
            self._promotion_streak += 1
        else:
            self._promotion_candidate = candidate_index
            self._promotion_streak = 1
        return self._promotion_streak >= self._ladder.policy.promotion_hysteresis

    def _reset_promotion(self) -> None:
        self._promotion_candidate = None
        self._promotion_streak = 0

    def _set_active(self, index: int, kind: str, now: float) -> None:
        from_rung = self._active.name if self._active else None
        rung = self._ladder.rungs[index]
        self._active = rung
        self._emit(
            Transition(
                kind=kind,
                from_rung=from_rung,
                to_rung=rung.name,
                reason=self._reason_for(kind, from_rung, rung),
                at=now,
                quality=rung.quality,
            )
        )

    def _track_degradation(self, active_index: int, now: float) -> None:
        """Manage the degraded-episode clock and emit the max_hold alert once."""
        max_hold = self._ladder.policy.max_degraded_seconds
        degraded = active_index > 0  # anything below the preferred rung
        if not degraded:
            self._degraded_since = None
            self._max_hold_alerted = False
            return

        if self._degraded_since is None:
            self._degraded_since = now
            self._max_hold_alerted = False
            return

        if (
            max_hold is not None
            and not self._max_hold_alerted
            and (now - self._degraded_since) > max_hold
        ):
            self._max_hold_alerted = True
            rung = self._active
            assert rung is not None
            elapsed = now - self._degraded_since
            self._emit(
                Transition(
                    kind="max_hold_exceeded",
                    from_rung=rung.name,
                    to_rung=rung.name,
                    reason=(
                        f"degraded on rung '{rung.name}' for {elapsed:.0f}s, "
                        f"exceeding max_degraded_seconds={max_hold:.0f}"
                    ),
                    at=now,
                    quality=rung.quality,
                )
            )

    def _emit(self, event: Transition) -> None:
        if self._on_transition is not None:
            self._on_transition(event)

    @staticmethod
    def _reason_for(kind: str, from_rung: str | None, rung: Rung) -> str:
        if kind == "initial":
            return f"selected highest obtainable rung '{rung.name}'"
        if kind == "descend":
            return (
                f"capacity for '{from_rung}' unobtainable; descended to "
                f"highest obtainable rung '{rung.name}'"
            )
        if kind == "promote":
            return (
                f"capacity for '{rung.name}' returned and cleared hysteresis; "
                f"promoted from '{from_rung}'"
            )
        return f"transition to '{rung.name}'"
