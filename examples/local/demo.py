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

"""The 30-second demo: watch the ladder walk down and climb back.

Run it:

    python -m examples.local.demo

No cloud, no dependencies -- just the in-memory fake probe whose capacity we
withdraw and restore on a script, so you can watch the Selector descend to a
cheaper rung and then promote back when the preferred rung returns. Every
transition is printed from the observability event, which is exactly what a real
deployment would export as a metric/log.
"""

from __future__ import annotations

from compute_fallback_ladder import (
    InMemoryProbe,
    Ladder,
    Policy,
    Requirement,
    Rung,
    Selector,
    Transition,
)


def build_ladder() -> Ladder:
    """A four-rung ladder: preferred GPU -> alternate GPU -> CPU -> cached."""
    return Ladder(
        rungs=[
            Rung("preferred-h100", Requirement("H100", 8, 640), cost=100.0, quality=1.0),
            Rung("alternate-a100", Requirement("A100", 8, 320), cost=60.0, quality=0.9),
            Rung("cpu", Requirement(None, 0, 64), cost=5.0, quality=0.4),
            # The floor must be CPU-only; a "cached answer" rung is modelled as
            # CPU-only too, but here the CPU rung already guarantees the floor.
        ],
        # Require two consecutive obtainable observations before promoting, so a
        # single capacity flap does not thrash the workload.
        policy=Policy(promotion_hysteresis=2, max_degraded_seconds=None),
    )


def _print_transition(event: Transition) -> None:
    arrow = {
        "initial": "START ",
        "descend": "DOWN  v",
        "promote": "UP    ^",
        "max_hold_exceeded": "ALERT !",
    }.get(event.kind, event.kind)
    print(f"  [{arrow}] now on '{event.to_rung}' (quality={event.quality}) -- {event.reason}")


def main() -> None:
    ladder = build_ladder()
    probe = InMemoryProbe(available={"H100": 8, "A100": 8})
    selector = Selector(ladder, probe, on_transition=_print_transition)

    steps = [
        ("Plenty of capacity: pick the best rung.", None),
        ("H100 stock-out: preferred capacity withdrawn.", ("H100", 0)),
        ("A100 stock-out too: only CPU left.", ("A100", 0)),
        ("Still nothing but CPU.", None),
        ("A100 capacity returns.", ("A100", 8)),
        ("...one more cycle to clear promotion hysteresis.", None),
        ("H100 capacity returns.", ("H100", 8)),
        ("...clearing hysteresis for the top rung.", None),
        ("Back to the preferred rung.", None),
    ]

    for i, (note, change) in enumerate(steps, start=1):
        if change is not None:
            probe.set_available(*change)
        print(f"\nstep {i}: {note}")
        rung = selector.select()
        print(f"        running on: {rung.name}  (cost={rung.cost}, quality={rung.quality})")


if __name__ == "__main__":
    main()
