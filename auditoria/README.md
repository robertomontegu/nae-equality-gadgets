# Computational audit for the NAE equality manuscript

The artifact uses Python's standard library. It was run with Python 3.9.6. The
mathematical proof in the manuscript establishes the general claims for the
matching construction. The experiments exercise cases of the theorem and
compare the implemented algorithms with a finite exhaustive oracle.

## Reproduce the results

From this directory, run the following commands using Python without the
optimization flag. The audit uses assertions.

~~~sh
python3 -B audit.py > reproduced.json
diff -u results.json reproduced.json
python3 -B nae_equality.py verify example.cnf.json example.certificate.json
python3 -B nae_equality.py detect example.cnf.json
~~~

The verifier prints **{"valid": true}** for the supplied example. The detector
returns a list containing one certificate for the example. The following
command writes the two example JSON files into **regenerated** and prints the
results to standard output.

~~~sh
python3 -B audit.py --write-example regenerated
~~~

## What the checks cover

- **audit.py** checks the complete-block identity and every port-word minimum
  on all 34,944 assignments to the circular one-factorizations with 4, 6 or 8
  internal vertices. It tests every deletion set up to the universal bound for
  these sizes. There are 424 such sets across the three factorizations.
- The same oracle tests the partial identity on 104,704 assignments to
  selected blocks. For 4 and 6 internal vertices it compares the two
  critical-budget dynamic programs with direct satisfiability of the
  remaining triples on **every** deletion set of each relevant size. This
  gives 10,186 fixed-word comparisons and 1,132 comparisons with a specified
  number of negative ports. The oracle also checks 216 queries one deletion
  above the critical budget. The two forms in the destructive-set
  classification give exactly 6, 45 and 196 deletion sets for 4, 6 and 8
  internal vertices, respectively, as confirmed by the assignment oracle.
- **sharpness_witnesses** records the number of monochromatic triples for
  explicit assignments attaining the minimum for their port word. Each
  assignment is checked after deleting those triples and again after removing
  just its falsified CNF clauses. The single-negative-port witnesses attain
  the first budget at which unanimity can fail.
- **signed_trials** checks the detector and verifier on signed, permuted
  instances with 4 to 64 internal vertices, deleting a set of triples of size
  \(t/2-2\) in each case. Each trial checks that the detected signs are correct
  up to global complement, that both unanimous port values extend in the
  selected block, and that a malformed certificate or a missing premise
  is rejected.

The algorithms are defined in **nae_equality.py** and **critical.py**.
**nae_equality.py** verifies the existence of the specified NAE premises in a
CNF. Its discovery routine considers isolated components of the graph of
opposite ternary clause pairs with a unique sign pattern per support and a
coherent signing. **critical.py** assumes the roles of the sites are given. It
tests existence at the critical budget or within a supplied maximum excess.
It accepts either a fixed port word or a specified number of negative ports.

## Certificate schema

The CNF JSON is an array of clauses. Each clause is an array of nonzero signed
integers, with negative integers denoting negation. The certificate is an object
with the following required fields.

- **signed_internals** is an array of an even number \(t\ge 4\) of signed literals.
- **signed_ports** has \(t-1\) signed literals. Every variable occurs in just one
  of these two arrays and each array has distinct variables.
- **matches[j]** is the partial matching for **signed_ports[j]**. Each edge is
  written as two zero-based indices into **signed_internals**.

For an edge, the corresponding signed port and signed internal pair form a
triple. The verifier requires the disjunction of the three literals, as well
as the disjunction of all three complements, in the input. Together these
clauses express the NAE constraint. The verifier also checks the matching
conditions and the universal deletion bound. A validated certificate proves
that the specified signed port literals must be equal in every satisfying
assignment of the input CNF. For the selected block alone, each of the two
unanimous assignments has an extension.

This standalone artifact adapts the matching-system checks from earlier work
in the same project. It adds the critical-budget tests and uses the Python
standard library.
