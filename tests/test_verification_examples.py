"""Exercise verification examples and semantic controls from the shipped text.

These tests check domain preservation, oracle independence, and an LRU model.
They do not invoke CrossHair or claim to verify its symbolic outcome handling.
"""

from __future__ import annotations

import re
import traceback
from collections import OrderedDict
from collections.abc import Callable
from pathlib import Path
from types import ModuleType

import pytest
from hypothesis import example, find, given, settings
from hypothesis import strategies as st

HYPOTHESIS_REFS = Path("skills/hypothesis/references")
STRATEGIES = HYPOTHESIS_REFS / "strategy-examples.md"
STATEFUL = HYPOTHESIS_REFS / "stateful-testing.md"
CROSSHAIR = Path("skills/crosshair/references/modes-and-limits.md")


def _example(
    repo_root: Path, document: Path, marker: str, **bindings: object
) -> ModuleType:
    """Load exactly one marked Python fence with its documented context."""
    path = repo_root / document
    pattern = re.compile(
        rf"<!-- tested-example: {re.escape(marker)} -->\n"
        r"```python\n(?P<source>.*?)^```$",
        re.MULTILINE | re.DOTALL,
    )
    text = path.read_text(encoding="utf-8")
    matches = list(pattern.finditer(text))
    assert len(matches) == 1, f"{path}: expected one example named {marker}"
    match = matches[0]
    module = ModuleType(marker.replace("-", "_"))
    module.__dict__.update(example=example, given=given, st=st, **bindings)
    # Preserve documented line numbers in tracebacks from executed fences.
    first_line = text.count("\n", 0, match.start("source")) + 1
    source = "\n" * (first_line - 1) + match.group("source")
    exec(compile(source, str(path), "exec"), module.__dict__)
    return module


@pytest.mark.parametrize(
    "partition",
    [
        pytest.param(lambda pair: pair[0] < pair[1] < 0, id="negative"),
        pytest.param(lambda pair: pair[0] < 0 < pair[1], id="mixed-sign"),
        pytest.param(lambda pair: 0 <= pair[0] < pair[1], id="nonnegative"),
    ],
)
def test_ordered_pair_retains_input_partitions(
    repo_root: Path, partition: Callable[[tuple[int, int]], bool]
) -> None:
    """The constructive rewrite can still reach each important sign family."""
    module = _example(repo_root, STRATEGIES, "hypothesis-ordered-pair")

    witness = find(
        module.ordered_pair(),
        partition,
        settings=settings(max_examples=1000, derandomize=True, database=None),
    )

    assert partition(witness), f"the generator lost the requested family: {witness}"
    assert witness[0] < witness[1], f"the witness is not ordered: {witness}"


def _clear_sort(values: list[int]) -> list[int]:
    """Model a faulty sorter that contaminates its caller's input."""
    values.clear()
    return values


def test_sort_oracle_accepts_a_correct_sorter(repo_root: Path) -> None:
    """The documented property accepts the independent conforming oracle."""
    module = _example(
        repo_root, STRATEGIES, "hypothesis-sort-oracle", custom_sort=sorted
    )

    module.test_sort_matches_python()


def test_sort_oracle_rejects_input_erasure(repo_root: Path) -> None:
    """Clearing the input must fail the result assertion, not contaminate it."""
    module = _example(
        repo_root, STRATEGIES, "hypothesis-sort-oracle", custom_sort=_clear_sort
    )

    with pytest.raises(AssertionError):
        module.test_sort_matches_python.hypothesis.inner_test([2, 1, 2])


def _encode_big_endian(value: int) -> bytes:
    """Encode an unsigned 16-bit value in network byte order."""
    return value.to_bytes(2, "big")


def _decode_big_endian(payload: bytes) -> int:
    """Decode an unsigned 16-bit value in network byte order."""
    return int.from_bytes(payload, "big")


def _encode_little_endian(value: int) -> bytes:
    """Encode with the wrong byte order for the documented contract."""
    return value.to_bytes(2, "little")


def _decode_little_endian(payload: bytes) -> int:
    """Decode with the wrong byte order for the documented contract."""
    return int.from_bytes(payload, "little")


def _codec_bindings(
    encoder: Callable[[int], bytes], decoder: Callable[[bytes], int]
) -> dict[str, object]:
    """Bind the documented codec names to the supplied functions."""
    return {"encode_u16": encoder, "decode_u16": decoder}


def test_u16_documented_assertions_accept_conforming_codec(
    repo_root: Path,
) -> None:
    """A network-order codec satisfies both the round trip and the vector."""
    bindings = _codec_bindings(_encode_big_endian, _decode_big_endian)
    roundtrip = _example(
        repo_root, STRATEGIES, "hypothesis-u16-roundtrip", **bindings
    )
    normative = _example(
        repo_root, STRATEGIES, "hypothesis-u16-network-order", **bindings
    )

    roundtrip.test_u16_roundtrips()
    normative.test_u16_network_order()


def test_shared_codec_error_needs_independent_vector(repo_root: Path) -> None:
    """A mutually wrong little-endian codec passes only the round-trip claim."""
    bindings = _codec_bindings(_encode_little_endian, _decode_little_endian)
    roundtrip = _example(
        repo_root, STRATEGIES, "hypothesis-u16-roundtrip", **bindings
    )
    normative = _example(
        repo_root, STRATEGIES, "hypothesis-u16-network-order", **bindings
    )

    roundtrip.test_u16_roundtrips()
    with pytest.raises(AssertionError):
        normative.test_u16_network_order()


def _failing_assertion(failure: pytest.ExceptionInfo[AssertionError]) -> str:
    """Return the documented source line that raised the assertion."""
    frames = traceback.extract_tb(failure.tb)
    return frames[-1].line or ""


@pytest.mark.parametrize(
    ("encoder", "decoder", "rejected_by"),
    [
        pytest.param(
            _encode_little_endian,
            _decode_big_endian,
            "encode_u16",
            id="encoder-only-defect",
        ),
        pytest.param(
            _encode_big_endian,
            _decode_little_endian,
            "decode_u16",
            id="decoder-only-defect",
        ),
    ],
)
def test_u16_network_order_rejects_each_defect(
    repo_root: Path,
    encoder: Callable[[int], bytes],
    decoder: Callable[[bytes], int],
    rejected_by: str,
) -> None:
    """Each documented vector assertion rejects its own endianness defect."""
    bindings = _codec_bindings(encoder, decoder)
    normative = _example(
        repo_root, STRATEGIES, "hypothesis-u16-network-order", **bindings
    )

    with pytest.raises(AssertionError) as failure:
        normative.test_u16_network_order()

    assert rejected_by in _failing_assertion(failure)


@pytest.mark.parametrize(
    ("encoder", "decoder"),
    [
        pytest.param(
            _encode_little_endian, _decode_big_endian, id="encoder-only-defect"
        ),
        pytest.param(
            _encode_big_endian, _decode_little_endian, id="decoder-only-defect"
        ),
    ],
)
def test_u16_roundtrip_rejects_each_defect(
    repo_root: Path,
    encoder: Callable[[int], bytes],
    decoder: Callable[[bytes], int],
) -> None:
    """A mixed-endian pair fails the generated round-trip relation."""
    bindings = _codec_bindings(encoder, decoder)
    roundtrip = _example(
        repo_root, STRATEGIES, "hypothesis-u16-roundtrip", **bindings
    )

    with pytest.raises(AssertionError):
        roundtrip.test_u16_roundtrips.hypothesis.inner_test(0x0102)


class LruCache:
    """Provide a conforming linked-map fixture for the list-based model."""

    def __init__(self, capacity: int) -> None:
        """Start an empty cache with a fixed retained-key limit."""
        self.capacity = capacity
        self.values: OrderedDict[str, int] = OrderedDict()

    def __setitem__(self, key: str, value: int) -> None:
        """Store a most-recent value and evict the oldest key when necessary."""
        self.values[key] = value
        self.values.move_to_end(key)
        if len(self.values) > self.capacity:
            self.values.popitem(last=False)

    def get(self, key: str) -> int | None:
        """Return a value and touch only successful reads."""
        if key in self.values:
            self.values.move_to_end(key)
        return self.values.get(key)

    def __len__(self) -> int:
        """Count retained keys."""
        return len(self.values)


class FifoCache(LruCache):
    """Introduce the defect of ignoring recency changes on reads."""

    def get(self, key: str) -> int | None:
        """Return without touching the key."""
        return self.values.get(key)


class StaleCache(LruCache):
    """Introduce the defect of retaining an old value after replacement."""

    def __setitem__(self, key: str, value: int) -> None:
        """Store only the first value written for a key."""
        if key not in self.values:
            super().__setitem__(key, value)


def _eviction_history(machine: object) -> None:
    """Replay the reference's named boundary history through its rules."""
    # The generated class is loaded from documentation rather than duplicated.
    state = machine
    set_value = getattr(state, "set_value")
    get_value = getattr(state, "get_value")
    check_size = getattr(state, "retained_size_agrees")
    for key in range(8):
        set_value(k=str(key), v=key)
        check_size()
    get_value(k="0")
    set_value(k="8", v=8)
    check_size()
    get_value(k="1")
    get_value(k="0")


def test_cache_model_accepts_lru_eviction(repo_root: Path) -> None:
    """A real eviction agrees with the model instead of producing a false alarm."""
    module = _example(
        repo_root, STATEFUL, "hypothesis-lru-state-machine", Cache=LruCache
    )

    _eviction_history(module.CacheTest())


def test_cache_model_rejects_fifo_eviction(repo_root: Path) -> None:
    """The named history distinguishes LRU behaviour from FIFO behaviour."""
    module = _example(
        repo_root, STATEFUL, "hypothesis-lru-state-machine", Cache=FifoCache
    )

    with pytest.raises(AssertionError):
        _eviction_history(module.CacheTest())


def test_cache_model_rejects_stale_values(repo_root: Path) -> None:
    """Checking values prevents a capacity-only model from missing stale reads."""
    module = _example(
        repo_root, STATEFUL, "hypothesis-lru-state-machine", Cache=StaleCache
    )
    machine = module.CacheTest()
    machine.set_value(k="a", v=1)
    machine.set_value(k="a", v=2)

    with pytest.raises(AssertionError):
        machine.get_value(k="a")


@pytest.mark.parametrize("balance,amount", [(0, 0), (10, 0), (10, 10), (10, 3)])
def test_crosshair_example_has_admissible_inputs(
    repo_root: Path, balance: int, amount: int
) -> None:
    """Concrete calls establish witnesses, without claiming symbolic coverage."""
    module = _example(repo_root, CROSSHAIR, "crosshair-withdraw")

    module.check_withdraw(balance, amount)


def test_crosshair_example_rejects_wrong_balance(repo_root: Path) -> None:
    """A reachable wrong result fails the final obligation in ordinary Python."""
    module = _example(repo_root, CROSSHAIR, "crosshair-withdraw")
    module.__dict__["withdraw"] = lambda balance, amount: balance - amount + 1

    with pytest.raises(AssertionError):
        module.check_withdraw(10, 3)
