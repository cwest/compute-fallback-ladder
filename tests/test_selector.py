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

"""Behavioral tests for the Selector -- the heart of the pattern.

These are the tests the card calls out by name:

* capacity withdrawn mid-flight forces a descent,
* capacity restored triggers promotion under policy,
* hysteresis prevents thrash,
* the floor rung always serves something.

None of these use a mock that merely asserts it was called: every test drives a
real InMemoryProbe whose capacity is withdrawn and restored, and asserts on the
rung the Selector actually chooses and the transition events it actually emits.
"""

from compute_fallback_ladder import (
    InMemoryProbe,
    Ladder,
    Policy,
    Requirement,
    Rung,
    Selector,
    Transition,
)


def _rung(name, accel, count, cost, quality):
    return Rung(name, Requirement(accel, count, 80 if accel else 8), cost, quality)


def _ladder(policy=None):
    rungs = [
        _rung("preferred", "H100", 8, 100.0, 1.0),
        _rung("alternate", "A100", 8, 60.0, 0.9),
        _rung("cpu", None, 0, 5.0, 0.4),
    ]
    return Ladder(rungs=rungs, policy=policy or Policy(promotion_hysteresis=1))


# --- selection: highest obtainable rung right now ---------------------------


def test_selects_highest_obtainable_rung():
    probe = InMemoryProbe(available={"H100": 8, "A100": 8})
    selector = Selector(_ladder(), probe)
    rung = selector.select()
    assert rung.name == "preferred"


def test_selects_alternate_when_preferred_unobtainable():
    probe = InMemoryProbe(available={"A100": 8})  # no H100
    selector = Selector(_ladder(), probe)
    assert selector.select().name == "alternate"


def test_selects_floor_when_nothing_else_obtainable():
    probe = InMemoryProbe(available={})  # no accelerators at all
    selector = Selector(_ladder(), probe)
    assert selector.select().name == "cpu"


def test_floor_rung_always_serves_something():
    # Even with a probe that reports nothing obtainable, select() never returns
    # None -- the floor is the always-available guarantee.
    probe = InMemoryProbe(available={})
    selector = Selector(_ladder(), probe)
    for _ in range(5):
        assert selector.select() is not None
        assert selector.select().name == "cpu"


# --- descent: capacity withdrawn mid-flight forces a descent ----------------


def test_capacity_withdrawn_mid_flight_forces_descent():
    probe = InMemoryProbe(available={"H100": 8, "A100": 8})
    selector = Selector(_ladder(), probe)
    assert selector.select().name == "preferred"

    probe.set_available("H100", 0)  # preferred capacity vanishes
    assert selector.select().name == "alternate"

    probe.set_available("A100", 0)  # alternate vanishes too
    assert selector.select().name == "cpu"


def test_descent_is_immediate_not_subject_to_hysteresis():
    # You cannot run on capacity you do not have: descent must not wait.
    probe = InMemoryProbe(available={"H100": 8})
    selector = Selector(
        _ladder(policy=Policy(promotion_hysteresis=5)), probe
    )
    assert selector.select().name == "preferred"
    probe.set_available("H100", 0)
    assert selector.select().name == "cpu"  # immediate, despite hysteresis=5


# --- promotion: capacity restored triggers promotion under policy -----------


def test_capacity_restored_triggers_promotion():
    probe = InMemoryProbe(available={})
    selector = Selector(_ladder(policy=Policy(promotion_hysteresis=1)), probe)
    assert selector.select().name == "cpu"

    probe.set_available("A100", 8)
    assert selector.select().name == "alternate"  # climbed back one rung

    probe.set_available("H100", 8)
    assert selector.select().name == "preferred"  # climbed back to the top


# --- hysteresis prevents thrash ---------------------------------------------


def test_hysteresis_prevents_promotion_thrash():
    # With hysteresis=3, a higher rung must be observed obtainable for 3
    # consecutive selects before the Selector promotes to it. A single flap of
    # capacity does not cause a promotion.
    probe = InMemoryProbe(available={})
    selector = Selector(_ladder(policy=Policy(promotion_hysteresis=3)), probe)
    assert selector.select().name == "cpu"

    probe.set_available("H100", 8)  # preferred flickers back
    assert selector.select().name == "cpu"  # 1st obtainable observation
    assert selector.select().name == "cpu"  # 2nd
    assert selector.select().name == "preferred"  # 3rd -> promote


def test_hysteresis_counter_resets_when_capacity_flaps_away():
    probe = InMemoryProbe(available={})
    selector = Selector(_ladder(policy=Policy(promotion_hysteresis=3)), probe)
    assert selector.select().name == "cpu"

    probe.set_available("H100", 8)
    assert selector.select().name == "cpu"  # 1 consecutive
    probe.set_available("H100", 0)  # flap away -> resets the counter
    assert selector.select().name == "cpu"
    probe.set_available("H100", 8)
    assert selector.select().name == "cpu"  # counter restarts at 1
    assert selector.select().name == "cpu"  # 2
    assert selector.select().name == "preferred"  # 3 -> promote


# --- observability: every transition is emitted -----------------------------


def test_transitions_are_recorded_with_reason():
    events: list[Transition] = []
    probe = InMemoryProbe(available={"H100": 8, "A100": 8})
    selector = Selector(
        _ladder(policy=Policy(promotion_hysteresis=1)),
        probe,
        on_transition=events.append,
    )
    selector.select()  # initial: -> preferred
    probe.set_available("H100", 0)
    selector.select()  # descend -> alternate
    probe.set_available("H100", 8)
    selector.select()  # promote -> preferred

    kinds = [(e.kind, e.to_rung) for e in events]
    assert kinds == [
        ("initial", "preferred"),
        ("descend", "alternate"),
        ("promote", "preferred"),
    ]
    # every transition carries a human-readable reason
    assert all(e.reason for e in events)


def test_no_transition_event_when_rung_is_unchanged():
    events: list[Transition] = []
    probe = InMemoryProbe(available={"H100": 8})
    selector = Selector(_ladder(), probe, on_transition=events.append)
    selector.select()  # initial -> preferred
    selector.select()  # still preferred: no new event
    selector.select()
    assert [e.kind for e in events] == ["initial"]


def test_active_rung_is_exposed():
    probe = InMemoryProbe(available={"H100": 8})
    selector = Selector(_ladder(), probe)
    assert selector.active is None  # nothing selected yet
    selector.select()
    assert selector.active.name == "preferred"


# --- max degraded hold: bounded tolerance of a degraded rung ----------------


def test_max_degraded_hold_emits_alert_when_exceeded():
    # After max_degraded_seconds on a degraded rung, an alert transition is
    # emitted so operators know degradation has persisted too long. The clock is
    # injectable so the test is deterministic (no real sleeping).
    now = [1000.0]
    events: list[Transition] = []
    probe = InMemoryProbe(available={})  # forced to the floor
    selector = Selector(
        _ladder(policy=Policy(promotion_hysteresis=1, max_degraded_seconds=60.0)),
        probe,
        on_transition=events.append,
        clock=lambda: now[0],
    )
    selector.select()  # -> cpu (degraded), at t=1000
    now[0] = 1030.0
    selector.select()  # 30s later: within tolerance, no alert
    assert not any(e.kind == "max_hold_exceeded" for e in events)

    now[0] = 1070.0
    selector.select()  # 70s on the degraded rung: exceeds 60s -> alert
    assert any(e.kind == "max_hold_exceeded" for e in events)


def test_max_degraded_hold_alert_fires_once_per_degraded_episode():
    now = [0.0]
    events: list[Transition] = []
    probe = InMemoryProbe(available={})
    selector = Selector(
        _ladder(policy=Policy(promotion_hysteresis=1, max_degraded_seconds=10.0)),
        probe,
        on_transition=events.append,
        clock=lambda: now[0],
    )
    selector.select()
    now[0] = 100.0
    selector.select()
    now[0] = 200.0
    selector.select()
    # Only one alert for this single continuous degraded episode.
    assert sum(1 for e in events if e.kind == "max_hold_exceeded") == 1
