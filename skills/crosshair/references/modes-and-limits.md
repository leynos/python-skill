# CrossHair modes and limits

Use this reference to distinguish a completed analysis from an unresolved,
vacuous, or unselected check.

## Contents

- [Check targets and outcomes](#check-targets-and-outcomes)
- [Assumptions and assertion placement](#assumptions-and-assertion-placement)
- [Coverage inputs](#coverage-inputs)
- [Behavioural comparison](#behavioural-comparison)
- [Model boundaries and budgets](#model-boundaries-and-budgets)
- [Acceptance controls](#acceptance-controls)
- [Sources and lessons](#sources-and-lessons)

## Check targets and outcomes

Check the pinned version's supported flags before using this sequence:

```bash
uv run crosshair check mypkg.parse --list_targets --json
uv run crosshair check mypkg.parse --report_all --per_condition_timeout 30
```

The first command lists potential targets, whether they would be checked, and
skip reasons; it performs no solving. Reconcile the list with the intended
functions and contracts. The second command runs analysis and includes
informative outcomes.

Targets can be directories, files, file/line locations, modules, classes, or
functions. Select the contract kinds explicitly when the defaults do not fit:
`--analysis_kind=asserts,PEP316,icontract,deal` uses case-sensitive names.
Source directives can override higher-level settings; inspect
`# crosshair: off` and local `analysis_kind` changes.

The CLI distinguishes exit 0 (no counter-examples), 1 (counter-examples), and 2
(other errors). **Exit 0 is not a confirmation verdict.** In the reviewed
implementation, default reporting hides `CONFIRMED`, `CANNOT_CONFIRM`, and
`PRE_UNSAT`; all can return zero. A target set without checkable functions can
also warn on stderr and return zero.

| Outcome                               | Evidence and next action                                                                                  |
| ------------------------------------- | --------------------------------------------------------------------------------------------------------- |
| `CONFIRMED`                           | Condition confirmed over the analysed paths/model; retain preconditions and semantic limits in the claim. |
| `CANNOT_CONFIRM`                      | No counter-example found, but the condition remains unresolved.                                           |
| `PRE_UNSAT`                           | Preconditions could not be met; investigate vacuity and the declared domain.                              |
| No checkable or disabled target       | Intended analysis did not run; repair selection or contracts.                                             |
| `POST_FAIL` / `EXEC_ERR` / `POST_ERR` | Contract failure, execution exception, or contract-evaluation error; triage the specific result.          |
| Import, syntax, or tool error         | Setup failed; preserve the diagnostic and status.                                                         |

_Table 1: CrossHair outcomes and the claims they support._

Keep stdout, stderr, and process status. If a wrapper interprets messages, pin
its expectations to the tool version; the symbolic engine's internal status
names need not appear verbatim in every output format. Do not convert an
unresolved check into success merely because it produced no failure text.

## Assumptions and assertion placement

In `asserts` mode, the leading assertion block restricts inputs. Assertions
after the operation are checked obligations. The stand-in keeps the snippet
runnable when copied into a module; import the production function instead when
checking a real package:

<!-- tested-example: crosshair-withdraw -->
```python
# Stand-in for the production operation under check.
def withdraw(balance: int, amount: int) -> int:
    return balance - amount


def check_withdraw(balance: int, amount: int) -> None:
    assert amount >= 0
    assert balance >= amount
    actual = withdraw(balance, amount)
    assert actual == balance - amount
```

Run this target with `--analysis_kind=asserts`. The first two assertions are
assumptions; the last is the property. With no preconditions, begin with
`assert True`, then call the production function and assert the result.
Consecutive leading assertions remain assumptions even after `assert True`.

For each restriction, identify a verified caller guarantee, an actual runtime
check, or an explicit limit on the claim. Check the public API's invalid-input
behaviour separately. Do not add a precondition that merely removes a failing
input and call the original claim proved.

Provide an admissible witness for important precondition families and outcomes.
A witness establishes nonemptiness, not adequacy of the domain. Review the
excluded values and paths as well. Contradictory preconditions, an always-true
postcondition, and an assertion about the wrong field require different fixes;
more solver time fixes none of those specification defects.

## Coverage inputs

```bash
uv run crosshair cover mypkg.parse --coverage_type opcode
```

Measure which suggested inputs add useful tests. A parser smoke test may assert
that admitted inputs do not raise when that is the contract; otherwise also
check the semantic result or specified rejection.

With pytest-cov installed, use `pytest --cov=mypkg --cov-branch` to measure
branch coverage of the ordinary test run. It does not measure CrossHair's
opcode reachability, and neither metric establishes semantic correctness.
Preserve significant generated inputs as named regressions with their intended
behaviour.

## Behavioural comparison

```bash
uv run crosshair diffbehavior mypkg.parse_old mypkg.parse_new
```

The comparison observes return values, mutable argument effects, and exceptions
under the selected `--exception_equivalence` policy. Review the chosen
equality: custom `__eq__` can ignore a field whose change matters. Arguments
must support the copying and comparison the mode requires.

Keep the old implementation independently pinned. Importing two versions that
both call a newly changed helper can compare the same defect. A disagreement is
a useful candidate regression; determine which behaviour the requirement
actually permits before fixing either side.

No disagreement found is a search outcome, not equivalence. It does not
establish timing, resource, I/O, protocol, or concurrent behaviour. A known
implementation defect shared by both versions also remains invisible; keep
independent normative examples.

## Model boundaries and budgets

CrossHair runs Python with symbolic proxies and models/intercepts some native
behaviour. Do not assume every C extension is supported, or that calling a
native function necessarily prevents all useful analysis. Identify unsupported
calls, plugin models, concretization, and assumptions for the selected path.

Review identity-sensitive code and contracts that consume iterators/generators.
Arithmetic may use an approximation, including documented float modelling.
CrossHair replays candidate counter-examples concretely in current versions;
still retain ordinary-Python regressions against the production interpreter,
dependencies, and wrapper.

A model that substitutes for an impure dependency needs a stated relationship
to the real operation. Tests through the production boundary can detect drift,
but remain sampled evidence. A source path/hash is provenance, not equivalence.

Set `per_path_timeout`, `per_condition_timeout`, and
`max_uninteresting_iterations` through supported CLI options or source
directives. Time limits are CPU budgets, not reliable wall-clock guarantees.
Increase them for a stated unresolved obligation, not to make an unselected
target appear more thoroughly checked. CrossHair does not read
`[tool.crosshair]` from `pyproject.toml`.

Deep loops, recursion, strings, and floats may exhaust the search budget.
Thread schedules, live external effects, resource exhaustion, and general
termination require other evidence. Keep symbolic targets deterministic and
isolate any code that may cause external effects.

The Hypothesis `crosshair` backend changes how examples are sought. Use it for
targeted properties alongside ordinary generated tests; it does not remove
domain restrictions or validate the oracle.

## Acceptance controls

When adding or changing a result wrapper or a material contract, exercise the
smallest relevant controls:

- A false reachable postcondition must fail for the intended assertion.
- Contradictory preconditions must be reported as unmet, not confirmation.
- A target without a usable contract must remain visibly unanalysed.
- A simple supported true condition must preserve `CONFIRMED` when obtained.
- An unresolved result must remain unresolved; use a deterministic recorded
  outcome to test a reporter rather than a timing-sensitive solver test.

For the withdrawal example, cover ordinary and zero-amount inputs, then insert
a wrong returned balance and confirm failure of the final assertion. A
compilation/import error or unrelated exception does not kill that semantic
mutant. Keep a small record of source revision, tool/plugin versions, selected
targets, effective budgets, assumptions, outcomes, and remaining scope in the
existing PR or proof notes.

## Sources and lessons

- [Contract targeting, output, and exit codes](https://crosshair.readthedocs.io/en/latest/contracts.html).
- [Leading-assert semantics](https://crosshair.readthedocs.io/en/latest/kinds_of_contracts.html).
- [Comparison semantics](https://crosshair.readthedocs.io/en/latest/diff_behavior.html).
- [Limitations](https://crosshair.readthedocs.io/en/latest/limitations.html) and
  [symbolic modelling](https://crosshair.readthedocs.io/en/latest/how_does_it_work.html).
- [Reviewed reporting implementation](https://github.com/pschanely/CrossHair/blob/2029f0bd3bab375bec68a6ee81110596803ddf8d/crosshair/main.py).
- [Silo's excluded-input assumption](https://medium.com/certora/silo-finance-post-mortem-3b690fffeb08)
  illustrates why input restrictions need production evidence.
- [Notional's incorrect verification rule](https://www.certora.com/blog/post-mortem-analysis-of-the-notional-finance-vulnerability)
  illustrates why a passing check must also challenge the intended property.
