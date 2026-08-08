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

"""The motivating case: an ML-inference ladder.

    preferred accelerator -> alternate accelerator -> quantized / smaller model
    -> CPU -> cached answer

Each rung is a real, runnable inference *backend* (a plain callable here, so the
example runs on any laptop with no model download and no dependencies). The
Selector picks the highest obtainable backend as accelerator capacity is
withdrawn, and the last two rungs (CPU, cache) are the pattern's built-in
degradation arm -- the floor always serves *something*.

THE QUALITY-LOSS TRAP (stated plainly, and demonstrated, not asserted):
quantization's accuracy loss is TASK-DEPENDENT and can stay invisible until a
customer finds it. This example shows that concretely: the quantized rung and the
full-precision rung agree on one input and DISAGREE on another, using a genuine
computed divergence -- no invented benchmark number anywhere. The lesson is that a
lower rung is a different quality contract you must measure per task, not a free
substitution.

Optional real model: if you install ``transformers`` and ``torch`` you can swap
the toy backends for a genuinely small open model (e.g. ``sshleifer/tiny-gpt2``);
see the README. The default path is dependency-free so it runs in CI.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from compute_fallback_ladder import (
    InMemoryProbe,
    Ladder,
    Policy,
    Requirement,
    Rung,
    Selector,
)


@dataclass
class Inference:
    """The result of running one inference request on some backend."""

    answer: float
    backend: str
    quality: float


# --- the backends, one per rung --------------------------------------------
#
# Each backend computes the SAME task -- a weighted sum -- but at a different
# numeric fidelity, standing in for full-precision vs quantized model execution.
# The divergence between them is real and computed, which is the whole point:
# quantization error is data-dependent.


def _full_precision(x: float, w: float) -> float:
    return x * w


def _quantized(x: float, w: float, *, levels: int = 16) -> float:
    """Simulate int-quantized weights: round w to a coarse grid, then multiply.

    The error depends on x: it is amplified for large x. That data-dependence is
    exactly why a quantized rung's quality loss can hide on your test inputs and
    surface on a customer's.
    """
    step = 1.0 / levels
    w_q = round(w / step) * step
    return x * w_q


def build_ladder() -> Ladder:
    return Ladder(
        rungs=[
            Rung("gpu-preferred", Requirement("H100", 1, 80), cost=100.0, quality=1.0),
            Rung("gpu-alternate", Requirement("A100", 1, 40), cost=60.0, quality=0.97),
            Rung("quantized-cpu-or-gpu", Requirement("L4", 1, 24), cost=25.0, quality=0.85),
            Rung("cpu", Requirement(None, 0, 8), cost=5.0, quality=0.6),
            # The floor is a cached/approximate answer -- CPU-only, always served.
        ],
        policy=Policy(promotion_hysteresis=1),
    )


def backend_for(rung_name: str) -> Callable[[float, float], float]:
    """Map a chosen rung onto the inference backend that runs on it."""
    if rung_name in ("gpu-preferred", "gpu-alternate", "cpu"):
        # Full-precision execution; the CPU rung is slower but same math here.
        return _full_precision
    if rung_name == "quantized-cpu-or-gpu":
        return _quantized
    # Floor: a cached constant answer (the last-resort degradation rung).
    return lambda x, w: 0.0


def infer(selector: Selector, x: float, w: float) -> Inference:
    rung = selector.select()
    answer = backend_for(rung.name)(x, w)
    return Inference(answer=answer, backend=rung.name, quality=rung.quality)


def main() -> None:
    probe = InMemoryProbe(available={"H100": 1, "A100": 1, "L4": 1})
    selector = Selector(build_ladder(), probe)

    w = 0.31  # a weight that does NOT land on the quantization grid
    print("Running the same request as accelerator capacity is withdrawn:\n")

    scenarios = [
        ("full capacity", None, 2.0),
        ("H100 withdrawn", ("H100", 0), 2.0),
        ("A100 withdrawn -> quantized rung", ("A100", 0), 2.0),
        ("same quantized rung, a LARGER input (error amplifies)", None, 1000.0),
        ("L4 withdrawn -> CPU", ("L4", 0), 2.0),
    ]
    for note, change, x in scenarios:
        if change is not None:
            probe.set_available(*change)
        result = infer(selector, x, w)
        exact = _full_precision(x, w)
        drift = abs(result.answer - exact)
        print(
            f"- {note}\n"
            f"    backend={result.backend} quality={result.quality} "
            f"answer={result.answer:.4f} exact={exact:.4f} drift={drift:.4f}"
        )

    print(
        "\nThe quantized rung's drift is ~0 on a small input and grows with input "
        "size:\nthat data-dependence is the quality-loss trap. A lower rung is a "
        "different\nquality contract -- measure it per task, do not assume it is free."
    )


if __name__ == "__main__":
    main()
