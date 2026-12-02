"""Critical-budget feasibility for unsigned blocks with explicit roles."""

from itertools import combinations, product

from nae_equality import components


class PartialBlock:
    """Internal sites 1,...,t; ports t+1,...,2t-1; triples have the port first."""

    def __init__(self, t, triples):
        if type(t) is not int or t < 4 or t % 2:
            raise ValueError("expected even t >= 4")
        self.internals = set(range(1, t + 1))
        self.ports = set(range(t + 1, 2 * t))
        self.triples = tuple(map(tuple, triples))
        all_pairs = {tuple(sorted(pair)) for pair in combinations(self.internals, 2)}
        all_pairs.update(product(self.internals, self.ports))
        unused = set(all_pairs)
        for p, a, b in self.triples:
            if (any(type(v) is not int for v in (p, a, b)) or
                    p not in self.ports or a not in self.internals or b not in self.internals):
                raise ValueError("every triple must have roles (port, internal, internal)")
            for x, y in combinations((p, a, b), 2):
                edge = tuple(sorted((x, y)))
                if edge not in unused:
                    raise ValueError("all three pairs must be distinct and previously unused")
                unused.remove(edge)
        self.missing = t * (t - 1) // 2 - len(self.triples)
        self.unused = tuple(sorted(unused))
        self.components = self._components(set())

    def _components(self, ignored):
        neighbors = {v: [] for v in self.internals | self.ports}
        for a, b in self.unused:
            if (a, b) not in ignored:
                neighbors[a].append(b)
                neighbors[b].append(a)
        return [set(component) for component in components(neighbors)]

    def _choices(self, q, max_excess):
        b = len(self.ports)
        if type(q) is not int or not 0 <= q <= b:
            raise ValueError("q must count negative ports")
        if type(max_excess) is not int or max_excess < 0:
            raise ValueError("max_excess must be a nonnegative integer")
        excess = self.missing - q * (b - q) // 2
        if excess > max_excess:
            raise ValueError("deficit exceeds the allowed excess over the critical budget")
        for size in range(min(2 * excess, len(self.unused)) + 1):
            weights = {a for a in range(len(self.internals) + 1)
                       if (a - q) * (a - q - 1) + size <= 2 * excess}
            if weights:
                for ignored in combinations(self.unused, size):
                    yield weights, self._components(set(ignored)) if ignored else self.components

    def supports_fixed(self, negative_ports, *, max_excess=0):
        """Test the fixed port word by subset sum over untagged components."""
        negative_ports = set(negative_ports)
        if not negative_ports <= self.ports:
            raise ValueError("the negative ports must belong to the given block")
        q = len(negative_ports)
        positive_ports = self.ports - negative_ports
        for weights, parts in self._choices(q, max_excess):
            required_positive = 0
            optional = []
            for component in parts:
                count = len(component & self.internals)
                contains_negative = bool(component & negative_ports)
                contains_positive = bool(component & positive_ports)
                if contains_negative and contains_positive:
                    break
                if contains_positive:
                    required_positive += count
                elif not contains_negative:
                    optional.append(count)
            else:
                attainable = 1 << required_positive
                for count in optional:
                    attainable |= attainable << count
                if any(attainable & (1 << weight) for weight in weights):
                    return True
        return False

    def supports_some(self, q, *, max_excess=0):
        """Test whether some port assignment with q negative ports exists."""
        for weights, parts in self._choices(q, max_excess):
            states = {(0, 0)}
            top = max(weights)
            for component in parts:
                x = len(component & self.ports)
                y = len(component & self.internals)
                states = (
                    {(p + x, i) for p, i in states if p + x <= q} |
                    {(p, i + y) for p, i in states if i + y <= top}
                )
            if any((q, weight) in states for weight in weights):
                return True
        return False
