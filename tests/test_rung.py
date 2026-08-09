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

"""Behavioral tests for the core value objects: Requirement and Rung.

These are pure data with a little validation. The pattern's teaching value
depends on a rung being an explicit, inspectable declaration of *what it needs*,
*what it costs*, and *what quality it delivers* -- so those fields are load
bearing and tested here.
"""

import pytest

from compute_fallback_ladder import Requirement, Rung


def test_requirement_declares_accelerator_kind_count_and_memory():
    req = Requirement(accelerator="H100", count=8, memory_gib=640)
    assert req.accelerator == "H100"
    assert req.count == 8
    assert req.memory_gib == 640


def test_requirement_cpu_only_has_no_accelerator():
    # The floor of a ladder is typically CPU-only: accelerator is None.
    req = Requirement(accelerator=None, count=0, memory_gib=32)
    assert req.accelerator is None
    assert req.count == 0


def test_requirement_rejects_negative_count():
    with pytest.raises(ValueError):
        Requirement(accelerator="A100", count=-1, memory_gib=80)


def test_requirement_is_frozen():
    req = Requirement(accelerator="A100", count=1, memory_gib=80)
    with pytest.raises(Exception):
        req.count = 2  # type: ignore[misc]


def test_rung_declares_need_cost_and_quality():
    rung = Rung(
        name="preferred",
        requirement=Requirement(accelerator="H100", count=8, memory_gib=640),
        cost=100.0,
        quality=1.0,
    )
    assert rung.name == "preferred"
    assert rung.requirement.accelerator == "H100"
    assert rung.cost == 100.0
    assert rung.quality == 1.0


def test_rung_quality_must_be_between_zero_and_one():
    with pytest.raises(ValueError):
        Rung(
            name="bad",
            requirement=Requirement(accelerator=None, count=0, memory_gib=8),
            cost=1.0,
            quality=1.5,
        )


def test_rung_name_must_be_nonempty():
    with pytest.raises(ValueError):
        Rung(
            name="",
            requirement=Requirement(accelerator=None, count=0, memory_gib=8),
            cost=1.0,
            quality=1.0,
        )


def test_rung_is_frozen():
    rung = Rung(
        name="preferred",
        requirement=Requirement(accelerator="H100", count=1, memory_gib=80),
        cost=100.0,
        quality=1.0,
    )
    with pytest.raises(Exception):
        rung.cost = 5.0  # type: ignore[misc]
