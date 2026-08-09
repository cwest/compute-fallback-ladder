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

"""Behavioral tests for Ladder: the ordered rungs plus policy.

A Ladder is an inspectable, ordered artifact -- rung 0 is the most preferred,
the last rung is the floor. It validates the pattern's non-negotiable invariant:
the floor rung must always serve something (be CPU-only / always obtainable), so
selection can never fall off the bottom.
"""

import pytest

from compute_fallback_ladder import Ladder, Policy, Requirement, Rung


def _rung(name, accel, count, cost, quality):
    return Rung(name, Requirement(accel, count, 80 if accel else 8), cost, quality)


def test_ladder_exposes_rungs_in_preference_order():
    rungs = [
        _rung("preferred", "H100", 8, 100.0, 1.0),
        _rung("alternate", "A100", 8, 60.0, 0.9),
        _rung("cpu", None, 0, 5.0, 0.4),
    ]
    ladder = Ladder(rungs=rungs)
    assert [r.name for r in ladder.rungs] == ["preferred", "alternate", "cpu"]
    assert ladder.floor.name == "cpu"


def test_ladder_rejects_empty_rungs():
    with pytest.raises(ValueError):
        Ladder(rungs=[])


def test_ladder_rejects_non_cpu_floor():
    # The floor must be always-obtainable (CPU-only). An accelerator floor could
    # itself become unobtainable, violating "always serves something".
    rungs = [
        _rung("preferred", "H100", 8, 100.0, 1.0),
        _rung("still-needs-a-gpu", "A100", 1, 60.0, 0.9),
    ]
    with pytest.raises(ValueError):
        Ladder(rungs=rungs)


def test_ladder_rejects_duplicate_rung_names():
    rungs = [
        _rung("same", "H100", 8, 100.0, 1.0),
        _rung("same", None, 0, 5.0, 0.4),
    ]
    with pytest.raises(ValueError):
        Ladder(rungs=rungs)


def test_ladder_default_policy_is_present():
    ladder = Ladder(rungs=[_rung("cpu", None, 0, 5.0, 0.4)])
    assert isinstance(ladder.policy, Policy)


def test_ladder_accepts_explicit_policy():
    policy = Policy(promotion_hysteresis=3, max_degraded_seconds=120.0)
    ladder = Ladder(rungs=[_rung("cpu", None, 0, 5.0, 0.4)], policy=policy)
    assert ladder.policy.promotion_hysteresis == 3
    assert ladder.policy.max_degraded_seconds == 120.0


def test_policy_rejects_negative_hysteresis():
    with pytest.raises(ValueError):
        Policy(promotion_hysteresis=-1)


def test_ladder_index_of_returns_rung_position():
    rungs = [
        _rung("preferred", "H100", 8, 100.0, 1.0),
        _rung("cpu", None, 0, 5.0, 0.4),
    ]
    ladder = Ladder(rungs=rungs)
    assert ladder.index_of("preferred") == 0
    assert ladder.index_of("cpu") == 1
