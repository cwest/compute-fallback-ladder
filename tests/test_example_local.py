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

"""End-to-end test of the local example: it must really descend and promote.

This is what CI runs to prove the local example works -- not that a function was
called, but that driving the example's own ladder through a capacity script
produces the descend-then-promote transition sequence the demo advertises.
"""

from compute_fallback_ladder import InMemoryProbe, Selector, Transition
from examples.local.demo import build_ladder, main


def test_local_example_descends_then_promotes():
    ladder = build_ladder()
    probe = InMemoryProbe(available={"H100": 8, "A100": 8})
    events: list[Transition] = []
    selector = Selector(ladder, probe, on_transition=events.append)

    selector.select()  # -> preferred
    probe.set_available("H100", 0)
    selector.select()  # descend -> alternate
    probe.set_available("A100", 0)
    selector.select()  # descend -> cpu (floor)
    probe.set_available("A100", 8)
    selector.select()  # 1st obtainable observation (hysteresis=2)
    selector.select()  # promote -> alternate
    probe.set_available("H100", 8)
    selector.select()  # 1st obtainable observation
    selector.select()  # promote -> preferred

    kinds = [(e.kind, e.to_rung) for e in events]
    assert kinds == [
        ("initial", "preferred-h100"),
        ("descend", "alternate-a100"),
        ("descend", "cpu"),
        ("promote", "alternate-a100"),
        ("promote", "preferred-h100"),
    ]


def test_local_example_main_runs_without_error(capsys):
    main()
    out = capsys.readouterr().out
    # The demo must visibly show both arms of the ladder.
    assert "DOWN" in out
    assert "UP" in out
    assert "preferred-h100" in out
    assert "cpu" in out
