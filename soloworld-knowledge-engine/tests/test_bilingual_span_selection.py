"""Characterize the existing inclusive containment and strict nesting predicates."""
from itertools import combinations, permutations

from knowledge_engine.structured_probe_v2 import _containment_lookup, _maximal_spans


def test_containment_indexes_agree_with_original_predicates():
    # Exhaustive small endpoint sets include touching, overlapping, identical
    # starts/ends, disjoint and nested spans, in adversarial input orders.
    spans = tuple(combinations(range(5), 2))
    for size in range(5):
        for subset in combinations(spans, size):
            expected_maximal = {
                (a, z) for a, z in subset
                if not any((x, y) != (a, z) and x <= a and z <= y for x, y in subset)
            }
            for order in permutations(subset):
                rows = [{"char_start": a, "char_end": z} for a, z in order]
                assert _maximal_spans(rows) == expected_maximal
                contains = _containment_lookup(iter(rows))
                for a, z in spans:
                    assert contains(a, z) == any(x <= a and z <= y for x, y in order)
                if rows:
                    # Cross-category lookups receive all emitted rows, duplicates included.
                    contains = _containment_lookup([*rows, rows[0]])
                    for a, z in spans:
                        assert contains(a, z) == any(x <= a and z <= y for x, y in order)
