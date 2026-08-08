# `examples/ml_inference` — the motivating case

The inference ladder:

```
preferred accelerator -> alternate accelerator -> quantized / smaller model
    -> CPU -> cached answer
```

Each rung is a real, runnable inference backend. As accelerator capacity is
withdrawn, the [`Selector`](../../src/compute_fallback_ladder/selector.py) descends
to the highest obtainable backend; the last rungs (CPU, cached answer) are the
pattern's built-in degradation arm — the floor always serves *something*.

## The dependency-free demo (runs anywhere, exercised in CI)

```console
$ python -m examples.ml_inference.demo
- full capacity
    backend=gpu-preferred quality=1.0 answer=0.6200 exact=0.6200 drift=0.0000
- A100 withdrawn -> quantized rung
    backend=quantized-cpu-or-gpu quality=0.85 answer=0.6250 exact=0.6200 drift=0.0050
- same quantized rung, a LARGER input (error amplifies)
    backend=quantized-cpu-or-gpu quality=0.85 answer=312.5000 exact=310.0000 drift=2.5000
...
```

## The quality-loss trap (stated plainly)

Quantization's accuracy loss is **task-dependent and can stay invisible until a
customer finds it.** The demo shows this with a *computed* divergence, not an
invented number: the quantized rung's drift is ~0 on a small input and grows with
input size. A lower rung is a **different quality contract** — measure it on your
task, do not assume it is free.

## The real-model variant (optional, not in CI)

To see the trap on a genuinely small open model instead of a numeric stand-in:

```console
$ pip install 'compute-fallback-ladder[ml]'
$ python -m examples.ml_inference.real_model
model: sshleifer/tiny-gpt2 (full precision vs int8 weight-quantized)
preferred rung: full-precision (quality=1.0)
descended to:   int8-quantized (quality=0.8)
max abs logit difference (full vs int8): 0.0007
top-token agree? True (full=16046, int8=16046)
```

It runs [`sshleifer/tiny-gpt2`](https://huggingface.co/sshleifer/tiny-gpt2) (a few
megabytes, laptop-friendly) at full precision as the preferred rung and int8
weight-quantized as the lower rung, and reports the **real, computed** logit
divergence between them. On this tiny model the drift happens to be small — which
is itself the honest lesson: whether a quantized rung's loss matters depends on the
model and the task, so it must be measured, never assumed. This variant is not run
in CI (no model download in CI).
