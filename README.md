# Verified Trust Region for Numerical Simulations

1. **Build computation graph:** parse a supported Python simulation into a static graph.
2. **Execute nominal path:** record the operations, branches and finite loop occurrences for the nominal inputs.
3. **Identify critical operations:** construct equations for domain limits, nonsmooth operations and switching boundaries on that path.
4. **Apply Interval Newton Method:** solve all extracted critical/branch equations simultaneously as F=0. Use safe row contractors, interval Gauss-Seidel and Krawczyk certificates, retaining certified root records R separately from unresolved possible-root boxes U. COMPLETE means no unresolved coverage remains.
5. **Form Candidate Input Intervals:** combine the completed common-root enclosures into one final interval hull, expand that matrix by a positive margin ε, and retain the remaining joint input boxes. This step does not certify safety, smoothness or the nominal path.
6. **Verify:** independently replay the original program on each candidate box and report definedness, C1 smoothness and nominal-path agreement separately. A verified region requires all three.

Square and rectangular root systems use interval Newton with a preconditioned Krawczyk fallback and adaptive subdivision. Underdetermined roots may form parameterized curves or surfaces. Singular, unsupported or unfinished boxes remain unresolved; the methods do not promise to certify every possible problem.

Finite loops replay every recorded occurrence, guard and range bound; this is not a general loop-invariant or termination prover. Certificates use enclosing real arithmetic, not Python floating-point/libm error analysis. A finite union of boxes conservatively approximates curved boundaries, and may include disconnected components of the same path.

See [Newton methods](Apply_Interval_Newton_Method/README.md), [region search](Find_Cont_Diff_Interval/README.md) and [independent verification](Verify/README.md).

The button uses simultaneous common-root semantics. For `1/x + 1/(x-1)`,
F=(x,x-1) has no common zero even though individual unsafe boundaries exist.
Candidate formation is geometric only; Verify independently checks every
retained box. Common-root exclusion alone is not a safety certificate.
See `Apply_Interval_Newton_Method/SIMULTANEOUS_SEARCH.md` for the algorithm,
certificate scope, precision policy and limits.
