# Intervals from Newton roots

`candidates_from_newton(result, domains, epsilon=1e-6)` converts stored
Interval Newton root enclosures into closed coordinate intervals within D.
It expands each root enclosure by epsilon and retains the remaining pieces.
Unresolved boundary searches return no intervals for the affected input.

The **Find Cont. Differentiable Interval** button only performs this conversion.
It does not rerun Newton, execute the program, verify operations or branches,
or subdivide candidates. These intervals are root-exclusion results, not C1 proofs.
