"""Deterministic experiments and independent exhaustive oracles."""

import argparse
from copy import deepcopy
from itertools import combinations
import json
from pathlib import Path
from random import Random

from critical import PartialBlock
from nae_equality import detect, expand_certificate, negate, verify


def factorization(t):
    """Circular one-factorization of K_t with one fixed vertex."""
    b = t - 1
    triples = []
    for j in range(b):
        port = t + 1 + j
        triples.append((port, t, 1 + j))
        for d in range(1, t // 2):
            triples.append((port, 1 + (j + d) % b, 1 + (j - d) % b))
    assert len({tuple(sorted(pair)) for _, *pair in triples}) == t * (t - 1) // 2
    return triples


def to_clauses(triples):
    return [row for t in triples for row in (t, negate(t))]


def satisfies(rows, bits):
    return all(any(bits[abs(v)] == (v > 0) for v in row) for row in rows)


def count_bits(word):
    return bin(word).count("1")


def exhaustive_assignments(t, triples):
    """Pairs (port word, internal word, monochromatic support mask)."""
    p = [(1 << (a - 1)) | (1 << (b - 1)) | (1 << (c - 1)) for a, b, c in triples]
    for word in range(1 << (2 * t - 1)):
        bad = 0
        for i, row in enumerate(p):
            f = word & row
            if f == 0 or f == row:
                bad |= 1 << i
        yield word >> t, word & ((1 << t) - 1), bad


def deletion_masks(size, r):
    return (sum(1 << i for i in omitted) for omitted in combinations(range(size), r))


def classified_masks(t, triples):
    """Deletion patterns in Proposition 4, generated without using assignments."""
    matchings = {p: {} for p in range(t + 1, 2 * t)}
    edge_mask = {}
    for i, (p, u, v) in enumerate(triples):
        edge = tuple(sorted((u, v)))
        matchings[p][edge] = edge_mask[edge] = 1 << i
    result = set()
    for matching in matchings.values():
        full = sum(matching.values())
        result.update(full ^ bit for bit in matching.values())
        for first, second in combinations(matching, 2):
            base = full ^ matching[first] ^ matching[second]
            for u in first:
                for v in second:
                    result.add(base | edge_mask[tuple(sorted((u, v)))])
    return result


def exhaustive(t):
    triples = factorization(t)
    assignments = list(exhaustive_assignments(t, triples))
    b = t - 1
    minima = {}
    critical_by_q = {q: [] for q in range(1, b)}
    near_unanimity = []
    for word, inside, bad in assignments:
        q = b - count_bits(word)
        a = count_bits(inside)
        u = count_bits(bad)
        assert 2 * u == q * (b - q) + (a - q) * (a - q - 1)
        minima[word] = min(minima.get(word, u), u)
        if 0 < q < b and u == q * (b - q) // 2:
            critical_by_q[q].append((word, bad))
        if u <= t // 2 - 2:
            near_unanimity.append((word, bad))
    for word, u in minima.items():
        q = b - count_bits(word)
        assert u == q * (b - q) // 2
    first_destructive = {bad for _, bad in critical_by_q[1]}
    assert classified_masks(t, triples) == first_destructive

    safe_deletions = 0
    for r in range(t // 2 - 1):
        for mask in deletion_masks(len(triples), r):
            ports = {word for word, bad in near_unanimity if bad & ~mask == 0}
            assert ports == {0, (1 << b) - 1}
            safe_deletions += 1

    partial_assignments = 0
    sample_removals = range(0, len(triples), max(1, len(triples) // 4))
    for r in {0, t // 2 - 2, t // 2 - 1}:
        removed = list(sample_removals)[:r]
        mask = sum(1 << i for i in removed)
        block = PartialBlock(t, (p for j, p in enumerate(triples) if j not in removed))
        assert len(block.unused) == r * 3
        for word, inside, bad in assignments:
            x = word << t | inside
            s = sum((x >> (u - 1) ^ x >> (v - 1)) & 1 for u, v in block.unused)
            q = b - count_bits(word)
            a = count_bits(inside)
            u = count_bits(bad & ~mask)
            assert 2 * u == q * (b - q) + (a - q) * (a - q - 1) - 2 * r + s
            partial_assignments += 1

    fixed_queries = 0
    unspecified_queries = 0
    excess_queries = 0
    if t <= 6:
        for q, entries in critical_by_q.items():
            r = q * (b - q) // 2
            words = [w for w in minima if b - count_bits(w) == q]
            for mask in deletion_masks(len(triples), r):
                block = PartialBlock(t, (p for j, p in enumerate(triples) if not (mask >> j) & 1))
                feasible = {word for word, bad in entries if bad & ~mask == 0}
                for word in words:
                    negatives = [t + 1 + j for j in range(b) if not (word >> j) & 1]
                    assert block.supports_fixed(negatives) == (word in feasible)
                    fixed_queries += 1
                assert block.supports_some(q) == bool(feasible)
                unspecified_queries += 1
        q = 1
        r = (b - 1) // 2 + 1
        entries = [(word, bad) for word, _, bad in assignments
                   if b - count_bits(word) == q and count_bits(bad) <= r]
        words = [word for word in minima if b - count_bits(word) == q]
        masks = list(deletion_masks(len(triples), r))
        for mask in masks[::max(1, len(masks) // 24)]:
            block = PartialBlock(t, (p for j, p in enumerate(triples) if not (mask >> j) & 1))
            feasible = {word for word, bad in entries if bad & ~mask == 0}
            assert block.supports_some(q, max_excess=1) == bool(feasible)
            for word in words:
                negatives = [t + 1 + j for j in range(b) if not (word >> j) & 1]
                assert block.supports_fixed(negatives, max_excess=1) == (word in feasible)
            excess_queries += len(words) + 1
    return {
        "internal_sites": t,
        "complete_assignments": len(assignments),
        "all_deletion_sets_up_to_universal_bound": safe_deletions,
        "partial_identity_assignments": partial_assignments,
        "critical_fixed_queries": fixed_queries,
        "critical_unspecified_queries": unspecified_queries,
        "first_destructive_deletion_sets": len(first_destructive),
        "one_extra_deletion_queries": excess_queries,
    }


def signed_trial(t, rng):
    triples = factorization(t)
    n = 2 * t - 1
    removed = set(rng.sample(range(len(triples)), t // 2 - 2))
    labels = rng.sample(range(1_000, 1_000 + 7 * n), n)
    renaming = {i + 1: v * rng.choice((-1, 1)) for i, v in enumerate(labels)}
    rows = to_clauses(tuple(renaming[v] for v in p) for j, p in enumerate(triples) if j not in removed)
    rng.shuffle(rows)
    found = detect(rows)
    assert len(found) == 1 and verify(rows, found[0])
    cert = found[0]
    expected = {renaming[i] for i in range(t + 1, 2 * t)}
    assert set(cert["signed_ports"]) in (expected, {-l for l in expected})
    assert set(map(abs, cert["signed_internals"])) == {abs(renaming[i]) for i in range(1, t + 1)}
    damaged = deepcopy(cert)
    damaged["matches"][0].append(damaged["matches"][0][0])
    assert not verify(rows, damaged)
    required = sorted(expand_certificate(cert))
    edited_input = [row for row in rows if tuple(sorted(row, key=abs)) != required[0]]
    assert not verify(edited_input, cert)
    for port_value in (0, 1):
        bits = {abs(v): port_value ^ (v < 0) for v in cert["signed_ports"]}
        bits.update({abs(v): (1 - port_value) ^ (v < 0) for v in cert["signed_internals"]})
        assert satisfies(rows, bits)
    return {
        "internal_sites": t,
        "ports": t - 1,
        "removed_triples": len(removed),
        "retained_clauses": len(rows),
        "detected": True,
        "rejected_edited_certificate_and_missing_clause": True,
    }, rows, cert


def sharpness(t):
    triples = factorization(t)
    b = t - 1
    result = []
    for q in sorted({1, b // 2}):
        bits = {v: int(v <= q or v > t + q) for v in range(1, 2 * t)}
        assert sum(bits[v] == 0 for v in range(t + 1, 2 * t)) == q
        bad = {p for p in triples if len({bits[v] for v in p}) == 1}
        minimum = q * (b - q) // 2
        assert len(bad) == minimum
        remaining = [p for p in triples if p not in bad]
        assert satisfies(to_clauses(remaining), bits)
        rows = to_clauses(triples)
        satisfied_rows = [row for row in rows if satisfies([row], bits)]
        assert len(rows) - len(satisfied_rows) == minimum
        assert satisfies(satisfied_rows, bits)
        block = PartialBlock(t, remaining)
        assert block.supports_fixed(range(t + 1, t + q + 1))
        assert block.supports_some(q)
        result.append({
            "internal_sites": t,
            "negative_ports": q,
            "monochromatic_triples_at_optimum": minimum,
            "single_clauses_removed_at_optimum": minimum,
        })
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write-example", type=Path, help="write the signed t=8 input and certificate")
    arguments = parser.parse_args()
    seed = 20261201
    rng = Random(seed)
    sizes = (4, 6, 8, 16, 32, 64)
    signed = []
    for t in sizes:
        result, rows, cert = signed_trial(t, rng)
        signed.append(result)
        if t == 8 and arguments.write_example is not None:
            path = arguments.write_example
            path.mkdir(parents=True, exist_ok=True)
            for name, data in (("example.cnf.json", rows), ("example.certificate.json", cert)):
                (path / name).write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    output = {
        "seed": seed,
        "signed_trials": signed,
        "sharpness_witnesses": [w for t in sizes for w in sharpness(t)],
        "exhaustive_controls": [exhaustive(t) for t in (4, 6, 8)],
    }
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()
