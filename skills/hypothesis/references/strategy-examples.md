# Strategy examples

Start with the smallest strategy that describes the domain. The examples move
from lightweight properties to structured and dependent data; later sections
are escalation tools, not a checklist for every test.

## Contents

- [Lightweight round trip](#lightweight-round-trip)
- [Several independent fields](#several-independent-fields)
- [Building structured values](#building-structured-values)
- [Dependent values](#dependent-values-justify-stcomposite)
- [The filtering trap](#the-filtering-trap-before-and-after)
- [Oracle comparison](#oracle-comparison)
- [Property adequacy](#property-adequacy)
- [Registered strategies](#registered-strategies)
- [Targeted property generation](#targeted-property-generation)
- [Isolation and observed exploration](#isolation-and-observed-exploration)
- [Common mistakes](#common-mistakes)
- [Sources](#sources)

## Lightweight round trip

```python
from hypothesis import example, given, strategies as st


@example(value=0)
@given(value=st.integers(min_value=0, max_value=2**64 - 1))
def test_varint_roundtrips(value: int) -> None:
    assert decode_varint(encode_varint(value)) == value
```

This is the default shape: one built-in strategy, one invariant, and an
explicit boundary worth preserving. No custom strategy or settings override is
needed.

## Several independent fields

Keep independent fields independent. Hypothesis will explore their combinations:

```python
@given(
    width=st.integers(min_value=1, max_value=4096),
    height=st.integers(min_value=1, max_value=4096),
)
def test_area_is_symmetric(width: int, height: int) -> None:
    assert area(width, height) == area(height, width)
```

Do not build a tuple or composite strategy merely to make the decorator shorter.

## Building structured values

```python
from dataclasses import dataclass


@dataclass(frozen=True)
class Order:
    pence: int
    customer_id: str


orders = st.builds(
    Order,
    pence=st.integers(min_value=0, max_value=1_000_000),
    customer_id=st.text(min_size=1, max_size=32),
)


@given(order=orders)
def test_order_roundtrips(order: Order) -> None:
    assert decode_order(encode_order(order)) == order
```

`st.builds` constructs the value directly. `st.from_type(Order)` can infer a
default strategy from type annotations when the inferred domain is suitable.

## Dependent values justify `@st.composite`

Use a composite strategy when one generated field genuinely constrains another:

```python
@st.composite
def intervals(draw) -> tuple[int, int]:
    start = draw(st.integers(min_value=-1_000_000, max_value=1_000_000))
    length = draw(st.integers(min_value=0, max_value=10_000))
    return start, start + length


@given(interval=intervals())
def test_interval_normalization_is_idempotent(
    interval: tuple[int, int],
) -> None:
    assert normalize_interval(normalize_interval(interval)) == (
        normalize_interval(interval)
    )
```

The dependency is the reason for the abstraction. If fields are independent,
keep them as separate `@given` arguments or use `st.builds`.

## The filtering trap, before and after

```python
# Rejection sampling: shrinks badly and can exhaust the budget.
@given(n=st.integers().filter(lambda n: n % 2 == 0))
def test_even_property_old(n: int) -> None:
    assert (n * n) % 4 == 0


# Construct only valid values.
@given(half=st.integers())
def test_even_property(half: int) -> None:
    n = half * 2
    assert (n * n) % 4 == 0
```

```python
# Two draws plus assume: shrinking loses information.
@given(a=st.integers(), b=st.integers())
def test_order_old(a: int, b: int) -> None:
    assume(a < b)
    assert relation(a, b)
```

Construct the same domain, including negative and mixed-sign pairs:

<!-- tested-example: hypothesis-ordered-pair -->
```python
@st.composite
def ordered_pair(draw) -> tuple[int, int]:
    a = draw(st.integers())
    gap = draw(st.integers(min_value=1))
    return a, a + gap


@example(pair=(-2, -1))
@example(pair=(-1, 0))
@given(pair=ordered_pair())
def test_order(pair: tuple[int, int]) -> None:
    a, b = pair
    assert relation(a, b)
```

The old assertion should test real behaviour rather than `assert a < b`; the
latter merely repeats the assumption. The example keeps `relation(...)`
abstract to emphasize that distinction.

For every integer pair with `a < b`, the positive gap `b - a` can construct
that pair. Replacing the strategy with non-negative or smaller bounded values
would change the domain. Justify performance bounds explicitly and keep tests
for omitted significant boundaries. A few explicit examples demonstrate those
cases, not equality of the complete generator domain.

## Oracle comparison

<!-- tested-example: hypothesis-sort-oracle -->
```python
@given(values=st.lists(st.integers(), max_size=128))
def test_sort_matches_python(values: list[int]) -> None:
    expected = sorted(values)
    actual = custom_sort(values.copy())
    assert actual == expected
```

A structurally different oracle catches semantic disagreement. Here the
built-in sort has a different implementation and a much broader test history
than `custom_sort`.

Compute the expected value before calling the system under test (SUT).
Otherwise a sorter that clears its argument can contaminate the reference input
and pass. Use independent snapshots appropriate to the ownership contract for
richer objects; separately assert input preservation if the API promises it.
Audit shared mutable state and shared helpers as well as duplicated algorithms.

## Property adequacy

A round trip can pass when both halves implement the same wrong format. For an
API specified to encode an unsigned 16-bit integer in network byte order, pair
the generated relation with an independent known-answer example:

<!-- tested-example: hypothesis-u16-roundtrip -->
```python
@given(value=st.integers(min_value=0, max_value=65_535))
def test_u16_roundtrips(value: int) -> None:
    assert decode_u16(encode_u16(value)) == value
```

<!-- tested-example: hypothesis-u16-network-order -->
```python
def test_u16_network_order() -> None:
    assert encode_u16(0x0102) == b"\x01\x02"
    assert decode_u16(b"\x01\x02") == 0x0102
```

A mutually little-endian encoder/decoder passes the round trip and fails the
format example. Keep malformed/truncated-input checks when rejection is part of
the API. The known-answer vector complements the relation; it is not an
exhaustive format proof.

Similarly, a constant normalizer can satisfy idempotence, and a transaction can
conserve total value while assigning it to the wrong owner. Choose the semantic
property or independent example that rejects the relevant wrong behaviour.
Require the intended assertion to fail under a mutation; setup failures and
unrelated exceptions are not evidence of property sensitivity. A surviving
mutation may expose a weak property or an equivalent change; investigate it.

## Registered strategies

For a domain type used across many tests, register a default strategy:

```python
st.register_type_strategy(UserId, st.integers(min_value=1).map(UserId))


@given(user_id=st.from_type(UserId))
def test_user_id_roundtrips(user_id: UserId) -> None:
    assert UserId.parse(str(user_id)) == user_id
```

Registration is worthwhile when several tests share the same domain rule. A
single test does not need a strategy registry.

## Targeted property generation

`hypothesis.target(value)` maximizes finite numeric observations. It has no
separate minimization mode; for a minimum search, negate the score with
`target(-score)`. Use it for a specific search objective such as longest
output, deepest tree, or greatest memory estimate. Do not add targets to an
ordinary invariant without evidence that useful cases are otherwise rare.

## Isolation and observed exploration

Function-scoped pytest fixtures run once per test function, not once per
Hypothesis example. Create or reset state inside the test, usually with a
context manager, or use the state-machine lifecycle. Treat
`function_scoped_fixture` and `differing_executors` health checks as
correctness concerns. Diagnose flakiness before suppressing a health check.

For complex domains, inspect `--hypothesis-show-statistics` and optional
`event(...)` labels for meaningful input classes and transitions. Counts show
observed exploration, not domain completeness. Preserve mandatory boundary
examples explicitly; do not add event infrastructure to every small property.
Record effective settings and backend when reporting material assurance.

Constructing valid internal state is useful. It does not test the public
boundary's rejection of malformed or invalid requests. If a model or fake
replaces an expensive dependency, retain selected tests of the actual wrapper,
serialization, and state transitions. Those bridge tests remain sampled
evidence rather than a refinement proof.

## Common mistakes

- Writing `@st.composite` before trying built-in strategies, `st.builds`, or
  `st.from_type`.
- Rejecting most draws with `.filter` or `assume` instead of constructing valid
  data.
- Hiding the property beneath a reusable strategy framework that has only one
  caller.
- Using an oracle that calls or copies the function under test.
- Adding a state machine when a normal `@given` test can generate the relevant
  sequence as a list.
- Applying `@given` to an `async def` test without an async-compatible runner.
  Use the project's pytest async plugin and keep fixture lifetime in mind.

## Sources

- [Domain and distribution](https://hypothesis.readthedocs.io/en/latest/explanation/domain.html).
- [Health checks, events, and settings](https://hypothesis.readthedocs.io/en/latest/reference/api.html).
- [Flaky failures](https://hypothesis.readthedocs.io/en/latest/tutorial/flaky.html).
- [HACL* specification and wrapper lessons](https://pereq.eu/blog/strengths-and-limitations/)
  motivate independent normative examples and production-boundary checks.
- [Silo's excluded-input assumption](https://medium.com/certora/silo-finance-post-mortem-3b690fffeb08)
  motivates reviewing restrictions instead of merely increasing run counts.
