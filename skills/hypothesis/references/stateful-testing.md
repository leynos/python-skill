# Stateful testing with RuleBasedStateMachine

`RuleBasedStateMachine` generates operation histories against a reference model
and a system under test, checks invariants after steps, and shrinks failures
towards a small reproducer. Use it when a meaningful history causes the bug.

## Contents

- [Specify the state machine](#specify-the-state-machine)
- [Anatomy](#anatomy)
- [Boundary histories](#boundary-histories)
- [Reading a failure](#reading-a-failure)
- [Isolation and scope](#isolation-and-scope)
- [Common mistakes](#common-mistakes)
- [Sources](#sources)

## Specify the state machine

Name the observable behaviour before simplifying the model. This example
assumes a least-recently-used (LRU) `Cache` with capacity eight:

- Writing a key stores its value and makes it most recent.
- Reading a present key returns its value and makes it most recent.
- Reading a missing key returns `None` without changing recency.
- A write beyond capacity evicts the least recent key.
- `len(cache)` counts retained keys.

Values are integers, so `None` unambiguously means missing. Import the real
`Cache` implementation in a consuming test. A dictionary alone would not model
its eviction contract; a separate recency list makes that behaviour explicit.

## Anatomy

<!-- tested-example: hypothesis-lru-state-machine -->
```python
from hypothesis import strategies as st
from hypothesis.stateful import Bundle, RuleBasedStateMachine, invariant, rule


class CacheTest(RuleBasedStateMachine):
    keys: Bundle[str] = Bundle("keys")

    def __init__(self) -> None:
        super().__init__()
        self.model: dict[str, int] = {}
        self.recency: list[str] = []
        self.cache = Cache(capacity=8)

    def touch(self, key: str) -> None:
        if key in self.recency:
            self.recency.remove(key)
        self.recency.append(key)

    @rule(target=keys, k=st.text(min_size=1, max_size=8))
    def add_key(self, k: str) -> str:
        return k

    @rule(k=keys, v=st.integers())
    def set_value(self, k: str, v: int) -> None:
        self.cache[k] = v
        self.model[k] = v
        self.touch(k)
        if len(self.recency) > 8:
            evicted = self.recency.pop(0)
            del self.model[evicted]

    @rule(k=keys)
    def get_value(self, k: str) -> None:
        assert self.cache.get(k) == self.model.get(k)
        if k in self.model:
            self.touch(k)

    @invariant()
    def retained_size_agrees(self) -> None:
        assert len(self.cache) == len(self.model) <= 8


TestCache = CacheTest.TestCase
```

`Bundle` retains generated keys for later operations, including reads of
evicted or never-written keys. `@rule` declares actions; `@invariant` checks
after steps; `Class.TestCase` exposes the machine to pytest. The model checks
returned values and retention, not just capacity. Its list-based recency rule
differs from a typical linked-map implementation but still requires review
against the stated contract.

Do not inspect every key through `get` inside an invariant: those observations
would themselves change LRU state. Keep the model's observation effects aligned
with the public API.

## Boundary histories

Retain a named history in addition to generated sequences:

1. Insert keys `0` through `7` with distinct values.
2. Read key `0`, making it most recent.
3. Insert key `8`.
4. Check key `1` is missing, key `0` remains, and the retained size is eight.

A first-in-first-out (FIFO) implementation would evict key `0` and must fail.
Also challenge stale values and replacement of an existing key. Do not filter
out histories that reach capacity to make a bad reference model pass.

For another API, identify relevant retries, duplicate requests, reset/restore,
close/reopen, and partial failure/recovery histories. State-machine guards
restrict the generated domain. Use guards for genuinely inapplicable internal
operations, but generate invalid public requests separately when their
rejection is part of the contract. A skipped command does not test rejection.

## Reading a failure

The runner produces a reproduction programme, for example:

```python
state = CacheTest()
key = state.add_key(k="a")
state.set_value(k=key, v=0)
state.set_value(k=key, v=1)
state.get_value(k=key)
state.retained_size_agrees()
```

Reproduce the disagreement, then decide whether the implementation, model, or
stated requirement is wrong. The trace is evidence, not the specification.
Promote a confirmed defect to a named regression with the intended behaviour.

Use a targeted mutation when the model's adequacy is uncertain. A wrong
eviction policy or stale returned value must fail the relevant assertion; an
import error or unrelated exception does not demonstrate sensitivity. The cache
example's tests exercise both a conforming implementation and these defects.

## Isolation and scope

Create fresh state per generated sequence. For external resources, provide the
corresponding per-sequence cleanup; for ordinary `@given` tests, reset state
inside each example. Function-scoped pytest fixtures alone do not reset between
generated examples.

A cheap fake or model can support many histories, but it does not establish
production serialization, resource ownership, concurrent scheduling, or crash
behaviour. Keep selected tests through the real public boundary, and report
them as sampled bridge evidence. A source path or hash does not show that the
model and implementation have equivalent transitions.

Use a plain `@given` test for stateless behaviour or when a generated list
already expresses the required history. Budget real-service operations
explicitly; shrinking can repeat them many times.

## Common mistakes

- Leaving eviction, error behaviour, or observation side effects out of the
  model while claiming to check the complete API.
- Copying the production algorithm into the oracle, or treating every model
  disagreement as a production defect without reviewing the requirement.
- Leaving a bundle empty by omitting its producer `target`.
- Restricting guards until significant histories disappear.
- Checking invariants only at the end, allowing transient violations to hide.
- Suppressing fixture or executor health checks instead of isolating state.

## Sources

- [Hypothesis stateful testing](https://hypothesis.readthedocs.io/en/latest/stateful.html).
- [Fixture health checks](https://hypothesis.readthedocs.io/en/latest/reference/api.html#hypothesis.HealthCheck.function_scoped_fixture).
- [HACL* specification and wrapper lessons](https://pereq.eu/blog/strengths-and-limitations/).
- [Raft model/implementation boundaries](https://antithesis.com/blog/2026/finding-bugs-in-raft-implementations/).
