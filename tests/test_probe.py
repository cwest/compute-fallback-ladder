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

"""Behavioral tests for the CapacityProbe seam and the in-memory fake.

The probe is the pluggable seam that answers the pattern's central runtime
question: "can I actually get this right now?" The in-memory fake is what makes
the local example and the whole test suite deterministic -- capacity is a value
you set, so a test can withdraw and restore it and assert what the ladder does.
"""

import pytest

from compute_fallback_ladder import CapacityProbe, InMemoryProbe, Requirement


def test_capacity_probe_is_abstract():
    with pytest.raises(TypeError):
        CapacityProbe()  # type: ignore[abstract]


def test_in_memory_probe_reports_obtainable_when_capacity_present():
    probe = InMemoryProbe(available={"H100": 8})
    assert probe.is_obtainable(Requirement("H100", 8, 640)) is True


def test_in_memory_probe_reports_unobtainable_when_short():
    probe = InMemoryProbe(available={"H100": 4})
    assert probe.is_obtainable(Requirement("H100", 8, 640)) is False


def test_in_memory_probe_reports_unobtainable_when_accelerator_absent():
    probe = InMemoryProbe(available={"A100": 100})
    assert probe.is_obtainable(Requirement("H100", 1, 80)) is False


def test_in_memory_probe_cpu_only_requirement_is_always_obtainable():
    # A None-accelerator (CPU-only) rung is the floor: always obtainable.
    probe = InMemoryProbe(available={})
    assert probe.is_obtainable(Requirement(None, 0, 32)) is True


def test_in_memory_probe_capacity_can_be_withdrawn_and_restored():
    probe = InMemoryProbe(available={"H100": 8})
    req = Requirement("H100", 8, 640)
    assert probe.is_obtainable(req) is True

    probe.set_available("H100", 0)  # capacity withdrawn mid-flight
    assert probe.is_obtainable(req) is False

    probe.set_available("H100", 8)  # capacity restored
    assert probe.is_obtainable(req) is True


def test_in_memory_probe_exact_count_boundary():
    probe = InMemoryProbe(available={"A100": 2})
    assert probe.is_obtainable(Requirement("A100", 2, 80)) is True
    assert probe.is_obtainable(Requirement("A100", 3, 80)) is False
