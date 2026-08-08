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

"""End-to-end test of the ML-inference example (dependency-free numeric path).

Asserts the pattern's real behaviour on the motivating case: the ladder descends
through inference backends as accelerator capacity is withdrawn, and the quantized
rung's error is DATA-DEPENDENT -- small on a small input, larger on a big one --
which is the quality-loss trap the example teaches. No model download, no
mocks-asserting-they-were-called.
"""

from examples.ml_inference.demo import (
    _full_precision,
    _quantized,
    backend_for,
    build_ladder,
    infer,
    main,
)
from compute_fallback_ladder import InMemoryProbe, Selector


def test_ladder_descends_through_inference_backends():
    probe = InMemoryProbe(available={"H100": 1, "A100": 1, "L4": 1})
    selector = Selector(build_ladder(), probe)
    assert infer(selector, 2.0, 0.31).backend == "gpu-preferred"
    probe.set_available("H100", 0)
    assert infer(selector, 2.0, 0.31).backend == "gpu-alternate"
    probe.set_available("A100", 0)
    assert infer(selector, 2.0, 0.31).backend == "quantized-cpu-or-gpu"
    probe.set_available("L4", 0)
    assert infer(selector, 2.0, 0.31).backend == "cpu"


def test_quantization_error_is_data_dependent():
    w = 0.31  # off the quantization grid
    small_drift = abs(_quantized(2.0, w) - _full_precision(2.0, w))
    large_drift = abs(_quantized(1000.0, w) - _full_precision(1000.0, w))
    # The trap: error is ~invisible on a small input but real on a large one.
    assert small_drift < large_drift
    assert large_drift > 0.0


def test_floor_backend_always_returns_something():
    # Even at the cached-answer floor, a request is answered (not an exception).
    result = backend_for("cached")(2.0, 0.31)
    assert isinstance(result, float)


def test_ml_example_main_runs(capsys):
    main()
    out = capsys.readouterr().out
    assert "quantized" in out
    assert "quality-loss trap" in out
