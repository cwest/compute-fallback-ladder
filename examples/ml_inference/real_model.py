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

"""Optional real-model variant of the ML-inference ladder.

The default ``demo.py`` is dependency-free so it always runs (including in CI).
This variant runs a GENUINELY SMALL open model on the CPU -- full precision as the
preferred rung, dynamically int8-quantized as a lower rung -- so you can see the
quality-loss trap on real model outputs, not a numeric stand-in.

It requires ``torch`` and ``transformers`` (``pip install
'compute-fallback-ladder[ml]'``) and downloads a tiny model on first run. It is
NOT run in CI (no model download in CI); run it locally:

    python -m examples.ml_inference.real_model

The model is ``sshleifer/tiny-gpt2`` -- a few megabytes, chosen so this runs on
any laptop. It exists to demonstrate the *mechanism*; its raw outputs are not
meaningful text, which is itself an honest reminder that a smaller/quantized rung
is a different quality contract.
"""

from __future__ import annotations

import sys

from compute_fallback_ladder import (
    InMemoryProbe,
    Ladder,
    Policy,
    Requirement,
    Rung,
    Selector,
)

MODEL_ID = "sshleifer/tiny-gpt2"


def _require_deps():
    try:
        import torch  # noqa: F401
        import transformers  # noqa: F401
    except ImportError as exc:  # pragma: no cover - optional path
        print(
            "this variant needs torch + transformers: "
            "pip install 'compute-fallback-ladder[ml]'",
            file=sys.stderr,
        )
        raise SystemExit(2) from exc


def _weight_quantized_copy(model):
    """Return the model with each Linear weight int8 weight-quantized in place.

    This is a portable, backend-independent post-training weight quantization: it
    scales each weight tensor into int8, then dequantizes back to float, which
    injects exactly the rounding error a real int8 kernel would carry -- without
    depending on a platform-specific torch quantization engine (fbgemm/qnnpack),
    which is not present on every build. The point of the example is the *quality
    contract change*, and this reproduces it faithfully on any torch install.
    """
    import torch

    with torch.no_grad():
        for module in model.modules():
            if isinstance(module, torch.nn.Linear):
                w = module.weight.data
                scale = w.abs().max() / 127.0
                if scale > 0:
                    q = torch.clamp(torch.round(w / scale), -127, 127)
                    module.weight.data = q * scale
    return model


def build_ladder() -> Ladder:
    return Ladder(
        rungs=[
            Rung("full-precision", Requirement("A100", 1, 40), cost=60.0, quality=1.0),
            Rung("int8-quantized", Requirement(None, 0, 8), cost=10.0, quality=0.8),
        ],
        policy=Policy(promotion_hysteresis=1),
    )


def main() -> int:  # pragma: no cover - exercised manually, not in CI
    _require_deps()
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    tok = AutoTokenizer.from_pretrained(MODEL_ID)
    full = AutoModelForCausalLM.from_pretrained(MODEL_ID).eval()
    quantized = _weight_quantized_copy(AutoModelForCausalLM.from_pretrained(MODEL_ID).eval())

    prompt = "The compute fallback ladder keeps a workload"
    ids = tok(prompt, return_tensors="pt").input_ids

    def logits(model) -> "torch.Tensor":
        with torch.no_grad():
            return model(ids).logits[0, -1]

    probe = InMemoryProbe(available={"A100": 1})
    selector = Selector(build_ladder(), probe)

    print(f"model: {MODEL_ID} (full precision vs int8 weight-quantized)\n")

    rung = selector.select()
    full_next = logits(full)
    print(f"preferred rung: {rung.name} (quality={rung.quality})")

    probe.set_available("A100", 0)  # withdraw the accelerator
    rung = selector.select()
    quant_next = logits(quantized)
    print(f"descended to:   {rung.name} (quality={rung.quality})")

    # A real, computed divergence between the two rungs -- no invented number.
    max_abs_diff = (full_next - quant_next).abs().max().item()
    top_full = int(full_next.argmax())
    top_quant = int(quant_next.argmax())
    print(f"\nmax abs logit difference (full vs int8): {max_abs_diff:.4f}")
    print(f"top-token agree? {top_full == top_quant} "
          f"(full={top_full}, int8={top_quant})")
    print(
        "\nThe quantized rung is cheaper and more obtainable, but its outputs "
        "differ.\nWhether that difference matters is task-dependent -- which is "
        "exactly why a\nlower rung must be measured on YOUR task, not assumed to "
        "be free."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
