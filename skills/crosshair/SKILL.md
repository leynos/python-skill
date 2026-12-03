---
name: crosshair
description: Run symbolic execution on Python functions with CrossHair to find counter-examples to contracts or assertions, fill coverage holes via `cover`, and detect behavioural drift via `diffbehavior`. Use after `python-verification` confirms CrossHair is the right adversary.
---

# CrossHair symbolic execution for Python

CrossHair runs Python with symbolic values backed by Z3. It searches reachable
paths within the configured budget and can report counter-examples, confirm a
condition under its supported semantics, or leave it unresolved. Hypothesis
generates examples and shrinks failures; neither tool's search strategy is
generally more thorough.

## When to apply

Apply to a small, deterministic function with a useful contract, a narrow
boundary that generated tests may miss, or an independent implementation to
compare. Keep example and Hypothesis tests alongside symbolic analysis.

Use other tools for thread scheduling, live I/O, wall time, or resource
exhaustion. String, float, recursive, and collection-heavy code can be
expensive; measure a bounded search before broadening it. Check support for
native calls and plugins rather than assuming all C code is either supported or
excluded.

## Installation and budgets

```bash
uv add --dev crosshair-tool
```

For the Hypothesis backend, also install `hypothesis-crosshair`. Record the
versions used. Set `--per_path_timeout`, `--per_condition_timeout`, or matching
`# crosshair:` directives. CrossHair does not read `[tool.crosshair]` from
`pyproject.toml`.

## State the claim

Name the intended behaviour, production entry point, and admitted input/state
domain. Justify assumptions through caller guarantees, runtime checks, or an
explicit conditional scope. A concrete admissible witness shows nonemptiness;
it does not establish that the domain includes every relevant case.

Treat a stronger precondition or weaker postcondition as a change to the claim.
Challenge an important contract with a plausible wrong result: the intended
semantic obligation must fail, not compilation, imports, or an unrelated check.
Keep this evidence in the existing test comment or PR description.

## Three modes

### `check` — check contracts and selected assertions

```bash
uv run crosshair check mypkg.parse --report_all --per_condition_timeout 30
```

The default contract kinds are `PEP316`, `deal`, and `icontract`. Add `asserts`
through `--analysis_kind` for assertion contracts. Targets need checkable
contracts; inspect the selected functions and disabled directives.

In `asserts` mode, the leading assertion block supplies **assumed
preconditions**. Assertions after the operation express obligations. An initial
`assert True` enables analysis without a domain restriction, but consecutive
leading assertions still remain preconditions.

PEP 316 makes the distinction explicit:

```python
def withdraw(balance: int, amount: int) -> int:
    """
    pre: amount >= 0
    pre: balance >= amount
    post: __return__ == balance - amount
    """
    return balance - amount
```

Zero exit status means no counter-example was reported. It can include
`CANNOT_CONFIRM`, `PRE_UNSAT`, or no checkable targets. Preserve `CONFIRMED` as
confirmation under the model and stated preconditions. Read the outcome table
and assertion example in
[`references/modes-and-limits.md`](references/modes-and-limits.md).

### `cover` — search for inputs reaching opcodes

```bash
uv run crosshair cover mypkg.parse
```

Measure whether suggested inputs add useful test coverage, then promote them to
named regressions. Opcode reachability is not a semantic correctness claim.

### `diffbehavior` — search for observable disagreement

```bash
uv run crosshair diffbehavior mypkg.parse_old mypkg.parse_new
```

Pin an independent old implementation and compare it with the rewritten one. No
disagreement found means exactly that under the search and observation model;
it does not establish equivalence. Review return equality, argument mutation,
and the selected exception-equivalence policy. Shared changed helpers or weak
equality methods can hide differences.

## Hypothesis backend

Use the CrossHair backend for a targeted property:

```python
from hypothesis import given, settings, strategies as st


@settings(backend="crosshair")
@given(x=st.integers())
def test_property(x: int) -> None:
    assert invariant(x)
```

Backend selection changes the search mechanism and limits. It does not validate
the property's specification or guarantee broader coverage.

## Project integration

- Inspect the expected target inventory and record actual per-contract
  outcomes. On versions supporting it, `--list_targets --json` reports targets
  and skip reasons without solving. Preserve stdout, stderr, and exit status.
- Record source revision, effective budgets, tool/plugin versions, assumptions,
  and remaining scope in the existing PR or proof notes.
- Run targeted checks on relevant PRs or a slower cadence according to cost.
  A timeout or omitted target is incomplete evidence, not a confirmed contract.
- Reproduce useful findings in ordinary Python with the real dependencies, and
  retain named regression tests.
- If extracting a pure model or replacing a dependency, retain selected tests
  through the production wrapper. A source hash/import establishes provenance,
  not semantic equivalence; a differential bridge test is sampled evidence.

## Model limits

CrossHair executes code with symbolic proxies and models some operations
approximately. Native calls, identity-sensitive logic, iterator-consuming
contracts, and arithmetic support need review for the target. Deterministic
symbolic behaviour does not establish concurrent, external-I/O, termination, or
resource guarantees.

Use the reference for per-mode outcomes, model boundaries, budget tuning, and
small acceptance controls. Keep the acceptance run tied to the actual claim.

## References

- [CrossHair documentation](https://crosshair.readthedocs.io/) and
  [repository](https://github.com/pschanely/CrossHair).
- [Contracts and targeting](https://crosshair.readthedocs.io/en/latest/contracts.html).
- [Assert semantics](https://crosshair.readthedocs.io/en/latest/kinds_of_contracts.html).
- [Limits](https://crosshair.readthedocs.io/en/latest/limitations.html).
- [Cover](https://crosshair.readthedocs.io/en/latest/cover.html) and
  [diffbehavior](https://crosshair.readthedocs.io/en/latest/diff_behavior.html).
- [Hypothesis-CrossHair backend](https://github.com/pschanely/hypothesis-crosshair).
- [Modes and limits](references/modes-and-limits.md) for detailed acceptance.
- [Python verification](../python-verification/SKILL.md) for tool selection.
