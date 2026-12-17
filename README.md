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

Identify Critical Operations recursively expands nested boundary equations for every operation in the critical registry. The table shows one equation per branch combination, its accumulated conditions and whether it is a candidate or provably infeasible. Infeasible combinations and duplicate equations remain visible; even nested branches that contradict one another are retained. For example, `1/(1+abs(w+x))` displays `1+w+x=0` under `w+x>=0` and `1-w-x=0` under `w+x<0`, both marked infeasible. Absolute values, ReLU, selectors and comparisons use guarded branches. Division keeps nonzero-denominator restrictions. Roots, logarithms, inverse trig functions and rational powers use inverse equations where possible, retaining their domain and principal-value conditions; tangent uses sine and cosine with its pole restriction. Floor, ceiling, truncation, floor division and remainder display integer-indexed cell families. Shared computed occurrences keep consistent branch choices. If complete expansion exceeds the resource limit, the table explicitly reports unresolved expansion rather than showing a partial set.

The table marks each equation's originating execution branch as `Nominal path: Yes/No`, independently of whether that equation has a feasible root. `Newton equation` shows the selected formula with nested integer cells fixed to their recorded nominal values. Apply Interval Newton Method receives those Yes-row formulas directly as algebraic equations, without wrapping them in `Piecewise` expressions or adding a default value of 1. Their conditions remain separate table/result metadata. A root of a selected formula can lie outside its branch conditions; it is not automatically a valid boundary of the original program. Integer boundary-family indices such as `k` remain families and are enumerated outward over the supplied domain. Uncertain nominal selection remains unresolved rather than defaulting to all branches. The API can still request all-branch extraction with `nominal_only=False`. Original equations, the full display expansion and the selected solver equations remain separately recorded.

This is not a universal algebraic elimination algorithm. For example, a variable power such as `x**x - 2` can remain a domain-restricted equation, explicitly marked `DOMAIN_GUARDED`. An integer family that is unbounded on the supplied domain, or exceeds the branch/enumeration limits, remains unresolved. Simplification alone does not certify that Interval Newton will solve an equation, especially a plateau or singular root.

The button uses simultaneous common-root semantics. For `1/x + 1/(x-1)`,
F=(x,x-1) has no common zero even though individual unsafe boundaries exist.
Candidate formation is geometric only; Verify independently checks every
retained box. Common-root exclusion alone is not a safety certificate.
See `Apply_Interval_Newton_Method/SIMULTANEOUS_SEARCH.md` for the algorithm,
certificate scope, precision policy and limits.
