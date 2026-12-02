# Exact Deletion Thresholds for Equality in 1-Factorized Not-All-Equal Gadgets

Audit draft v0.3, December 2, 2026. This English-language manuscript gives proofs of the exact violation count, the sharp deletion threshold, the first destructive deletion patterns, and a feasibility algorithm at the critical budget. It also gives polynomial-time recognition for signed gadgets with private internal variables and terminals that may occur in arbitrary external clauses.

- [Paper](paper.pdf)
- [LaTeX source](paper.tex)
- [Executable audit](auditoria/README.md)
- [Version 0.3 release](https://github.com/robertomontegu/nae-equality-gadgets/releases/tag/v0.3)
- [Open a review issue](https://github.com/robertomontegu/nae-equality-gadgets/issues/new)

To rebuild the PDF with a standard LaTeX installation, run `pdflatex paper.tex` twice from this directory. The source uses `geometry`, the AMS packages, and `hyperref`.

## Reproduce the audit

Requires Python 3 and its standard library. From this directory, run:

```sh
cd auditoria
python3 -B audit.py > reproduced.json
diff -u results.json reproduced.json
python3 -B nae_equality.py verify example.cnf.json example.certificate.json
python3 -B nae_equality.py detect-private example.cnf.json
```

The commands compare small cases with exhaustive counts, check the signed certificates, and independently verify a certificate against its CNF. The paper contains the argument for arbitrary sizes.

## Report a finding

Open one issue per finding and identify the release tag or commit. For a proof issue, include the theorem or equation number and the precise step. For a counterexample, attach the internal matching lists, retained triples, terminal word, and the expected and observed outcomes. For a reproducibility issue, include the command, Python version, and error output. A reference to prior work with a theorem or page number is also useful.

Roberto Montegu directed the investigation. The manuscript credits OpenAI Codex for the English draft and its work on derivations, proof checks, and the computational audit. Human review of the proofs is pending.

## Licenses

The manuscript (`paper.tex` and `paper.pdf`) is licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The Python audit and its accompanying files in `auditoria/` are distributed under the [MIT License](auditoria/LICENSE).
