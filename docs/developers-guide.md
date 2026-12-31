# Developers' guide

This guide covers working on this repository: the Markdown skill catalogue
itself, its Python test suite, and the `Makefile` gates that tie the two
together. It does not cover using the skills; see
[Users' guide](users-guide.md) for that.

## Prerequisites

- `uv`, for resolving and running the pinned `dev` dependency group.
- `markdownlint` (markdownlint-cli2), `nixie`, and `mdtablefix` on
  `PATH`. These are external tools, not Python dependencies, and the lint gates
  call them directly.

`pyproject.toml` sets `requires-python = ">=3.14"` and
`[tool.uv] package = false`: the repository is not an installable package, only
a source of test tooling for the catalogue's build process.

## Getting started

`uv.lock` is committed, so `uv run --group dev <tool>` resolves the pinned
versions of every `dev` dependency without a separate installation step. The
`dev` group supplies seven packages:

- `pytest` — the test runner.
- `cmd-mox` — stubs external commands, so the Makefile tests do not invoke
  the Markdown tools. The one exception is `mdtablefix` in the end-to-end tests
  (see "What the tests cover").
- `mypy` — strict-mode type-checking of `tests/`.
- `hypothesis` — property-based testing, used for the tracked-filename
  property and the verification examples' generated integers and lists. It also
  supplies the state-machine model whose named history the cache tests replay.
- `pyyaml` — parses `SKILL.md` frontmatter in the manifest tests, so
  the assertions inspect YAML values rather than raw text.
- `skills-ref` — validates a skill directory against the Agent Skills
  schema. It is pinned to a commit of the `agentskills` repository rather than
  to a release.
- `yamllint` — lints the YAML frontmatter of each `SKILL.md`.

## The gates

`.DEFAULT_GOAL := check`, so a bare `make` runs the full commit gate.
`make check` must pass before committing.

| Target                         | What it does                             |
| ------------------------------ | ---------------------------------------- |
| `make help`                    | Show the target list and descriptions    |
| `make fmt`                     | Reflow tables, then markdownlint fixes   |
| `make markdownlint`            | Lint every Markdown file                 |
| `make nixie`                   | Validate every Mermaid diagram           |
| `make lint`                    | Run every lint gate, including manifests |
| `make skill-manifest-check`    | Aggregate manifest gate; runs both below |
| `make skill-frontmatter-lint`  | Lint each manifest's YAML frontmatter    |
| `make skill-manifest-validate` | Validate manifests against the schema    |
| `make check-fmt`               | Formatting gate; re-runs `markdownlint`  |
| `make typecheck`               | Run `mypy` via `uv`                      |
| `make test`                    | Run `pytest` via `uv`                    |
| `make check`                   | Default goal; runs every gate above      |

`make lint` also runs `yamllint --strict` over every Git-tracked YAML file and
`actionlint` (with `shellcheck`) over the workflows; install yamllint 1.38.0,
actionlint 1.7.12 and shellcheck 0.11.0 locally. CI installs them through the
shared `install-yaml-lint` action and runs `make lint` with markdownlint and
nixie stubbed.

`make fmt` rewrites Markdown with
`mdtablefix --in-place --git
--include-untracked --wrap --renumber --breaks --ellipsis --fences`
and then applies markdownlint's own fixes; it is deliberately not part of
`check` because it rewrites files, and a commit gate should not mutate the
working tree as a side effect. `check-fmt` runs the same `mdtablefix` command
with `--check` in place of `--in-place`, which reports formatting drift and
fails without rewriting any file, after the markdownlint gate. Install
mdtablefix 0.6.1 or later with `cargo binstall --no-confirm mdtablefix@0.6.1` or
`cargo install --locked mdtablefix@0.6.1`.

The `Makefile` sets `SHELL := /bin/bash` and
`.SHELLFLAGS := -eu -o pipefail -c`, so a failure anywhere in a recipe's
pipeline propagates instead of being masked by the exit status of the
pipeline's last command. The manifest loops set `-e` for the same reason:
`skill-frontmatter-lint` sets `-euo pipefail` inline, `skill-manifest-validate`
sets `-eu` and takes `pipefail` from `.SHELLFLAGS`, and a `for` loop without
`-e` returns the status of its final iteration, so a conformant trailing skill
would hide a malformed earlier one.

## The skill manifest contract

Every `skills/<name>/SKILL.md` carries YAML frontmatter with a `name` and a
`description`; `name` must equal the directory name, because a strict loader
discovers a skill by its directory and identifies it by its manifest.
`make skill-frontmatter-lint` extracts the frontmatter block with `awk` and
pipes it through `yamllint`, so a parse error is reported as a lint failure
rather than surfacing later as a silently unloadable skill.
`make skill-manifest-validate` runs `skills-ref validate` over the whole
directory, which checks the fields against the Agent Skills schema.

Both tools come from the `dev` group and run through `uv run --group dev`, so
the checks use the pinned versions in `uv.lock`. The schema admits only the
documented top-level fields, so a catalogue-specific hint such as `globs`
belongs under `metadata`, and `metadata` values should be strings: `skills-ref`
coerces each value with `str()`, so a list would validate but reach a consumer
as a Python representation rather than as YAML. `tests/test_skill_manifests.py`
guards both properties.

Both targets iterate `SKILL_DIRS`, which defaults to every shipped skill.
Override it to check one skill or a test fixture:

```bash
make skill-manifest-check SKILL_DIRS=skills/ruff-016/
```

## What the tests cover

The test suite lives in `tests/`. It runs `make` against a scratch git
repository so the real `Makefile` is exercised end to end, and stubs the
external Markdown tools with `cmd-mox`, so no third-party tool actually runs
during a unit test. A `hypothesis` property test drives the file-selection
logic over arbitrary tracked Markdown filenames.

`tests/test_mdtablefix_end_to_end.py` runs the real `make fmt` and
`make check-fmt` with the real `mdtablefix` (0.6.1 or later, on `PATH`) in a
scratch repository holding a tracked, an untracked and a Git-ignored unwrapped
document. It asserts that `fmt` wraps the first two and leaves the ignored one
alone, and that `check-fmt` fails until `fmt` has run. The linter is replaced by
`true` (`MDLINT=true`). The tests fail, not skip, when `mdtablefix` is
missing, and the tests workflow installs it.

The manifest tests are the exception: they run `make` in the checkout itself
rather than in a scratch repository, because both targets resolve their tools
through `uv run --group dev` and so need the project's `pyproject.toml` and
`uv.lock`. Most pass `SKILL_DIRS` to pin the run to fixture directories, while
the tests that exercise the default deliberately omit the override so the
default itself stays covered. They stub the Markdown tools with `cmd-mox` so
that only the manifest targets under test execute.

`tests/test_verification_examples.py` loads selected Python fences directly
from the CrossHair and Hypothesis references. Each fence has an immediately
preceding `<!-- tested-example: identifier -->` marker; the loader requires
exactly one matching example. Tests exercise the corrected integer domain,
independent sort and codec oracles, and the cache model's eviction and value
semantics. Conforming fixtures pass, while targeted wrong behaviour fails the
intended assertion. The CrossHair example runs in ordinary Python: these tests
do not invoke its solver or validate symbolic result classification.

`mypy` runs in strict mode over `tests/` only. It does not type-check Markdown
code fences; the selected examples above are executed by the tests.

## Testing catalogue boundary

The testing hierarchy is also a routing boundary. Start with named pytest
examples or a finite semantic table in `python-testing`; route a cheap,
repeatable invariant directly to `hypothesis`. Stay with Hypothesis for
dependent, recursive, or stateful generated data, and use CrossHair for bounded
path scrutiny of small pure functions. `mutmut` is orthogonal: it audits
whether the configured test runner notices plausible defects, including only
symbolic checks that runner explicitly invokes. Standalone CrossHair commands
need their own run.

`python-router` owns the first route. `python-verification` is the escalation
selector when the required evidence is unclear; it is not a prerequisite for an
obvious lightweight property. Integration, concurrency, load, performance,
resource, and native-fault questions remain outside this hierarchy and need
their specialist tests or tools.

## Adding Python

Any new Python added to this repository, including test helpers, follows
[Scripting standards](scripting-standards.md). That document sets the local
baseline at Python 3.14, ahead of its own upstream default, and records the
other deliberate divergences kept when re-importing it.

## Running uv through the helper

Every `uv` call in the Makefile goes through `scripts/uv_gate.py`, a copy of
the helper in
[shared-actions](https://github.com/leynos/shared-actions/tree/main/uv_gate).
It cleans the environment, uses the global uv cache, runs offline first, and
goes online at most once, only when uv proves a cache entry, a managed Python
or a Git source is missing. The copy is vendored byte for byte and is never
edited in place: the concordat `uv-gate-baseline` rule audits its digest, so
the repository's file-length and scripting-stack conventions do not apply to
it, and Ruff excludes it. `make prepare` installs the locked environment, and
every gate that runs the project depends on it. A caller's `UV=/path/to/uv` is
honoured by putting that uv's directory on `PATH`, so the executable must be
named `uv`. A Git-sourced tool that is not cached yet needs uv 0.11.28 or
newer; with an older uv, running the tool once with `uvx` warms the cache.
`uv.lock` changes only through a manual `uv lock`; the gates never change it.
