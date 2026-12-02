"""Check NAE equality certificates and detect coherently signed blocks.

This standalone implementation adapts the certificate checks developed in
outputs/certificado_trece/emparejamientos.py. The executable uses Python's
standard library.
"""

import argparse
from collections import defaultdict
import json
from pathlib import Path


def normalized_rows(rows):
    """Normalize an iterable of DIMACS-style signed integer clauses."""
    result = set()
    for row in rows:
        literals = tuple(row)
        if any(type(v) is not int or v == 0 for v in literals):
            raise ValueError("every literal must be a nonzero integer")
        values = set(literals)
        if not any(-v in values for v in values):
            result.add(tuple(sorted(values, key=abs)))
    return result


def negate(row):
    return tuple(-v for v in row)


def expand_certificate(certificate):
    """Validate the combinatorial hypotheses and return the required clauses."""
    internals = certificate["signed_internals"]
    ports = certificate["signed_ports"]
    matches = certificate["matches"]
    if not all(isinstance(group, (tuple, list)) for group in (internals, ports, matches)):
        raise ValueError("expected three arrays")
    t = len(internals)
    if t < 4 or t % 2 or len(ports) != t - 1 or len(matches) != t - 1:
        raise ValueError("expected even t >= 4 and t - 1 ports and matchings")
    literals = tuple(internals) + tuple(ports)
    if any(type(v) is not int or v == 0 for v in literals):
        raise ValueError("every signed site must be a nonzero integer")
    if len({abs(v) for v in literals}) != len(literals):
        raise ValueError("sites must be distinct, regardless of sign")
    edges = set()
    required = set()
    for port, matching in zip(ports, matches):
        occupied = set()
        for pair in matching:
            if (len(pair) != 2 or
                    any(type(i) is not int or not 0 <= i < t for i in pair)):
                raise ValueError("bad internal index")
            i, j = sorted(pair)
            if i == j or i in occupied or j in occupied or (i, j) in edges:
                raise ValueError("the prescribed sets must be disjoint matchings")
            edges.add((i, j))
            occupied.update((i, j))
            row = tuple(sorted((port, internals[i], internals[j]), key=abs))
            required.update((row, negate(row)))
    missing = t * (t - 1) // 2 - len(edges)
    if missing > t // 2 - 2:
        raise ValueError("the certificate exceeds the universal deletion budget")
    return required


def verify(rows, certificate):
    """Check an annotated equality certificate against the supplied CNF."""
    try:
        required = expand_certificate(certificate)
        return required <= normalized_rows(rows)
    except (KeyError, TypeError, ValueError):
        return False


def verify_private(rows, certificate):
    """Check the certificate and that no additional normalized clause uses its internals."""
    try:
        required = expand_certificate(certificate)
        internals = {abs(v) for v in certificate["signed_internals"]}
        touching = {row for row in normalized_rows(rows)
                    if any(abs(v) in internals for v in row)}
        return required == touching
    except (KeyError, TypeError, ValueError):
        return False


def components(neighbors):
    seen = set()
    for root in sorted(neighbors):
        if root in seen:
            continue
        queue = [root]
        seen.add(root)
        for node in queue:
            for other in sorted(neighbors[node]):
                if other not in seen:
                    seen.add(other)
                    queue.append(other)
        yield queue


def opposite_index(clauses):
    signs_by_support = defaultdict(list)
    neighbors = defaultdict(set)
    incident = defaultdict(list)
    for row in sorted(clauses):
        if len(row) != 3 or row[0] < 0 or negate(row) not in clauses:
            continue
        support = tuple(map(abs, row))
        if support not in signs_by_support:
            for node in support:
                neighbors[node].update(support)
                incident[node].append(support)
        signs_by_support[support].append(row)
    return signs_by_support, neighbors, incident


def signed_certificate(clauses, internals, ports, supports, signs_by_support):
    """Check the selected supports, matchings, deficit, and coherent signs."""
    index = {v: i for i, v in enumerate(internals)}
    matches = {v: [] for v in ports}
    sign_graph = defaultdict(list)
    for support in supports:
        outside = [v for v in support if v not in index]
        if (len(outside) != 1 or outside[0] not in matches or
                len(signs_by_support[support]) != 1):
            return None
        local_signs = signs_by_support[support][0]
        matches[outside[0]].append([index[v] for v in support if v in index])
        for v, signed in zip(support[1:], local_signs[1:]):
            relative = int(signed < 0)
            sign_graph[support[0]].append((v, relative))
            sign_graph[v].append((support[0], relative))
    phase = {}
    for root in sorted([*internals, *ports]):
        if root in phase:
            continue
        phase[root] = 0
        queue = [root]
        for u in queue:
            for v, relative in sign_graph[u]:
                required = phase[u] ^ relative
                if v not in phase:
                    phase[v] = required
                    queue.append(v)
                elif phase[v] != required:
                    return None
    certificate = {
        "signed_internals": [-v if phase[v] else v for v in internals],
        "signed_ports": [-v if phase[v] else v for v in ports],
        "matches": [matches[v] for v in ports],
    }
    try:
        required = expand_certificate(certificate)
    except ValueError:
        return None
    return certificate if required <= clauses else None


def detect(rows):
    """Find certificates in isolated components of opposite ternary clauses.

    The detector requires a unique opposite clause pair on each support, and a
    consistent choice of signs. The verifier also accepts explicitly annotated
    certificates inside larger formulas.
    """
    clauses = normalized_rows(rows)
    signs_by_support, neighbors, incident = opposite_index(clauses)

    certificates = []
    for component in components(neighbors):
        s = len(component)
        t = (s + 1) // 2
        if s != 2 * t - 1 or t < 4 or t % 2:
            continue
        internals = sorted(v for v in component if len(incident[v]) > t // 2)
        if len(internals) != t:
            continue
        ports = sorted(set(component) - set(internals))
        supports = sorted({row for v in component for row in incident[v]})
        certificate = signed_certificate(clauses, internals, ports, supports, signs_by_support)
        if certificate is not None:
            certificates.append(certificate)
    return certificates


def role_candidates(sites, seed, supports, t):
    """Solve the anchored support equations and enumerate at most t solutions."""
    ordered = sorted(sites)
    bits = {v: 1 << i for i, v in enumerate(ordered)}
    equations = [(bits[seed], 1)]
    equations.extend((sum(bits[v] for v in support), 0) for support in supports)
    pivots = {}
    for row, rhs in equations:
        while row:
            i = row.bit_length() - 1
            if i not in pivots:
                pivots[i] = row, rhs
                break
            previous, assigned = pivots[i]
            row ^= previous
            rhs ^= assigned
        if not row and rhs:
            return
    free = [i for i in range(len(ordered)) if i not in pivots]
    if len(free) >= t.bit_length():
        return
    reduced = sorted(pivots.items())
    for assignment in range(1 << len(free)):
        word = sum(((assignment >> j) & 1) << i for j, i in enumerate(free))
        for i, (row, rhs) in reduced:
            if bin(word & row).count("1") % 2 != rhs:
                word |= 1 << i
        yield tuple(v for i, v in enumerate(ordered) if (word >> i) & 1)


def detect_private(rows):
    """Find all private-internal certificates within the universal deletion bound."""
    clauses = normalized_rows(rows)
    signs_by_support, neighbors, incident = opposite_index(clauses)
    rows_by_site = defaultdict(set)
    for row in clauses:
        for literal in row:
            rows_by_site[abs(literal)].add(row)

    found = {}
    for seed, sites in sorted(neighbors.items()):
        t = (len(sites) + 1) // 2
        if (t < 4 or t % 2 or len(sites) != 2 * t - 1 or
                len(incident[seed]) != t - 1):
            continue
        # The t-1 incident supports cover exactly 2(t-1) other sites, so
        # their induced pairs partition the seed's remaining neighborhood.
        supports = sorted({support for v in sites for support in incident[v]
                           if all(w in sites for w in support)})
        for internals in role_candidates(sites, seed, supports, t):
            if len(internals) != t or internals in found:
                continue
            internal_set = set(internals)
            ports = sorted(sites - internal_set)
            touching_supports = sorted({support for v in internals for support in incident[v]})
            if any(not sites.issuperset(support) for support in touching_supports):
                continue
            certificate = signed_certificate(clauses, internals, ports,
                                             touching_supports, signs_by_support)
            if certificate is None:
                continue
            touching_rows = set().union(*(rows_by_site[v] for v in internals))
            if touching_rows == expand_certificate(certificate):
                found[internals] = certificate
    return [found[role] for role in sorted(found)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("detect", "verify", "detect-private", "verify-private"))
    parser.add_argument("cnf", type=Path, help="JSON array of integer clauses")
    parser.add_argument("certificate", type=Path, nargs="?")
    arguments = parser.parse_args()
    clauses = json.loads(arguments.cnf.read_text(encoding="utf-8"))
    if arguments.mode in ("detect", "detect-private"):
        detector = detect if arguments.mode == "detect" else detect_private
        print(json.dumps(detector(clauses), indent=2))
        return 0
    if arguments.certificate is None:
        parser.error("verify requires a certificate file")
    certificate = json.loads(arguments.certificate.read_text(encoding="utf-8"))
    checker = verify if arguments.mode == "verify" else verify_private
    valid = checker(clauses, certificate)
    print(json.dumps({"valid": valid}))
    return 0 if valid else 1


if __name__ == "__main__":
    raise SystemExit(main())
