"""Deterministic experiments and independent exhaustive oracles."""

import argparse
from copy import deepcopy
from itertools import combinations, product
import json
from pathlib import Path
from random import Random

from critical import PartialBlock
from nae_equality import (
    detect, detect_private, expand_certificate, negate, role_candidates, verify,
    verify_private,
)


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


def role_key(certificate):
    return tuple(sorted(abs(v) for v in certificate["signed_internals"]))


def attached_trial(t, rng):
    triples = factorization(t)
    # Keep seed selection honest by stripping many edges from a single internal.
    removed = {p for p in triples if 1 in p[1:]}
    omitted = set(sorted(removed)[:t // 2 - 2])
    retained = [p for p in triples if p not in omitted]
    ports = list(range(t + 1, 2 * t))
    external = [
        (ports[0], ports[1], 2 * t),
        (ports[0], -ports[1], ports[2]),
        (ports[0], ports[1], -ports[2]),
    ]
    base = to_clauses(retained + external)
    base.extend([(ports[3], 2 * t + 1), (ports[4], 2 * t + 1, 2 * t + 2),
                 (-(2 * t + 2),)])
    n = 2 * t + 2
    labels = rng.sample(range(1_000, 1_000 + 7 * n), n)
    phase = {v: k * rng.choice((-1, 1)) for v, k in enumerate(labels, 1)}

    def switch(row):
        return tuple(phase[v] if v > 0 else -phase[-v] for v in row)

    rows = [switch(row) for row in base]
    rng.shuffle(rows)
    assert not detect(rows)
    found = detect_private(rows)
    expected = tuple(sorted(abs(phase[i]) for i in range(1, t + 1)))
    selected = [c for c in found if role_key(c) == expected]
    assert len(selected) == 1 and all(verify_private(rows, c) for c in found)
    cert, = selected
    expected_ports = {phase[i] for i in ports}
    assert set(cert["signed_ports"]) in (expected_ports, {-l for l in expected_ports})

    # Ordinary equality survives adding premises. Privacy must fail.
    invaded = rows + [switch((1, 2 * t + 1))]
    assert verify(invaded, cert) and not verify_private(invaded, cert)
    assert all(role_key(c) != expected for c in detect_private(invaded))

    # Changing only one relative sign leaves every support unchanged.
    p, a, b = retained[0]
    original = set(to_clauses([switch((p, a, b))]))
    inconsistent = ([row for row in rows if row not in original] +
                    to_clauses([switch((p, -a, b))]))
    assert not verify_private(inconsistent, cert)
    assert all(role_key(c) != expected for c in detect_private(inconsistent))
    return {
        "internal_sites": t,
        "removed_triples_at_one_internal": len(omitted),
        "exterior_clauses": len(base) - 2 * len(retained),
        "isolated_detector_missed": True,
        "private_detector_found": True,
        "rejected_additional_internal_clause": True,
        "rejected_inconsistent_relative_signs": True,
    }


def projective_role_trial(m):
    sites = set(range(1, 1 << m))
    supports = sorted({tuple(sorted((a, b, a ^ b))) for a, b in combinations(sites, 2)})
    parity_one = {
        f: tuple(v for v in sorted(sites) if count_bits(f & v) % 2)
        for f in sites
    }
    t = 1 << (m - 1)
    for seed in sorted(sites):
        expected = {part for part in parity_one.values() if seed in part}
        actual = set(role_candidates(sites, seed, supports, t))
        assert actual == expected and len(actual) == t
    rows = to_clauses(supports)
    certificates = detect_private(rows)
    assert not detect(rows)
    assert {role_key(c) for c in certificates} == set(parity_one.values())
    assert len(certificates) == len(sites)
    assert all(verify_private(rows, c) for c in certificates)
    return {
        "dimension": m,
        "nonzero_sites": len(sites),
        "supports": len(supports),
        "roles_per_seed": t,
        "distinct_verified_private_blocks": len(certificates),
    }


def shared_terminal_projection_trial():
    """Exhaustively compare the global projection when two blocks share terminals."""
    first = (-1, 2, -3, 4, -9, 10, -11)
    second = (5, -6, 7, -8, -9, 10, -11)
    blocks = [to_clauses(tuple(labels[v - 1] for v in row) for row in factorization(4))
              for labels in (first, second)]
    outside = to_clauses([(9, 12, 13)]) + [(-10, 12), (11, 13)]
    rows = blocks[0] + blocks[1] + outside
    assert not detect(rows)
    certificates = detect_private(rows)
    expected_roles = {(1, 2, 3, 4), (5, 6, 7, 8)}
    assert {role_key(cert) for cert in certificates} == expected_roles
    assert all(verify_private(rows, cert) for cert in certificates)

    projection = set()
    for word in product((0, 1), repeat=13):
        if satisfies(rows, dict(enumerate(word, 1))):
            projection.add(word[8:])
    reduced = set()
    for word in product((0, 1), repeat=5):
        p, q, r = word[:3]
        if p == r and p != q and satisfies(outside, dict(enumerate(word, 9))):
            reduced.add(word)
    assert projection == reduced and len(projection) == 4
    return {"detected_blocks": len(certificates), "global_assignments_checked": 1 << 13,
            "exterior_assignments_preserved": len(projection)}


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
        "attached_trials": [attached_trial(t, rng) for t in (8, 16, 64)],
        "sharp_role_ambiguity": projective_role_trial(4),
        "shared_terminal_projection": shared_terminal_projection_trial(),
    }
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()
