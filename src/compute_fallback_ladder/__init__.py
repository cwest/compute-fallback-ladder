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

"""compute-fallback-ladder: a vendor-neutral reference implementation of the
Compute Fallback Ladder pattern.

The Compute Fallback Ladder keeps a workload correct and available when its
preferred compute is unobtainable, by descending an ordered ladder of
substitution rungs until one is obtainable -- and climbing back up when the
preferred rung frees. The descent is only half the pattern; the climb-back
(promotion) is what makes it a *supply* pattern rather than a degradation one.
"""

from __future__ import annotations

from compute_fallback_ladder.ladder import Ladder, Policy
from compute_fallback_ladder.observability import Transition
from compute_fallback_ladder.probe import CapacityProbe, InMemoryProbe
from compute_fallback_ladder.rung import Requirement, Rung
from compute_fallback_ladder.selector import Selector

__all__ = [
    "CapacityProbe",
    "InMemoryProbe",
    "Ladder",
    "Policy",
    "Requirement",
    "Rung",
    "Selector",
    "Transition",
]
