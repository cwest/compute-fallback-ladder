# `examples/local` — the 30-second demo

No cloud, no dependencies. The [`InMemoryProbe`](../../src/compute_fallback_ladder/probe.py)
lets you withdraw and restore capacity on a script and watch the
[`Selector`](../../src/compute_fallback_ladder/selector.py) descend the ladder
and climb back.

```console
$ python -m examples.local.demo
step 1: Plenty of capacity: pick the best rung.
  [START ] now on 'preferred-h100' (quality=1.0) -- selected highest obtainable rung 'preferred-h100'
        running on: preferred-h100  (cost=100.0, quality=1.0)

step 2: H100 stock-out: preferred capacity withdrawn.
  [DOWN  v] now on 'alternate-a100' (quality=0.9) -- capacity for 'preferred-h100' unobtainable; descended to highest obtainable rung 'alternate-a100'
        running on: alternate-a100  (cost=60.0, quality=0.9)
...
step 8: ...clearing hysteresis for the top rung.
  [UP    ^] now on 'preferred-h100' (quality=1.0) -- capacity for 'preferred-h100' returned and cleared hysteresis; promoted from 'alternate-a100'
        running on: preferred-h100  (cost=100.0, quality=1.0)
```

Watch two things:

1. **Descent is immediate** — the moment a rung's capacity is withdrawn, the next
   `select()` drops to the highest rung that is still obtainable.
2. **Promotion is gated** — with `promotion_hysteresis=2`, a returning rung must
   be observed obtainable twice before the selector climbs back to it, so a single
   capacity flap does not thrash the workload.

This example is exercised end to end in CI (`tests/test_example_local.py`).
