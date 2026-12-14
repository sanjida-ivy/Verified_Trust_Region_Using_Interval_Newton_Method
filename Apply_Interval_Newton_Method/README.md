# Interval Newton for square and rectangular systems

## Application workflow

The button calls `apply_generalized_interval_newton`, the common entry point
for the generalized vector framework. Its result includes `newton_framework`,
which records the output Jacobian shape, selected route, operators actually
used, and certification limits. The UI displays this summary above the worked
calculations. This entry point orchestrates the shape-specific solvers below;
it does not apply a square inverse to a rectangular Jacobian.

**Apply Interval Newton Method** searches every distinct recorded critical
boundary separately. The displayed boxes cover the union of possible boundary
sets; they are labeled as conservative coverage, not existence certificates.
For `1/x + 1/(x-1)`, this displays both `x=0` and `x=1`, even though the
simultaneous equations have no common zero.

The same button also solves the program output-zero equations automatically,
including when critical operations or branches are present. Vector outputs
form a simultaneous output system; independent critical and branch boundaries
are searched separately. The UI shows boundary coverage and program output
root enclosures in distinct sections. There is no root-analysis selector and
no common-boundary-root action. Output zeros are not automatically unsafe and
are not excluded from the verified region merely because they are zeros.

The lower-level `apply_coupled_boundary_newton` API remains available for
compatibility; the application calls it only with `equation_source='program_outputs'`.

Step 5 forms joint candidates outside epsilon-expanded critical/branch root
enclosures from the completed search. No coordinate is fixed nominally.
Step 6 checks defined outputs, C1 smoothness and the recorded nominal path.
Output zeros alone are not exclusions.

## Algorithm in brief

1. Evaluate every equation on the current box. If one excludes zero, discard
   the box. Apply componentwise interval Newton contractions to rectangular systems.
2. Select a route according to the shape:
   - **m = n:** use the square matrix interval Newton calculation below.
   - **m < n:** choose `m` dependent variables using midpoint rank and interval
     pivot quality; keep the other `n-m` variables as interval parameters.
     With `Y` dependent and `P` parameters, compute
     `N_Y = mid(Y) - V_Y * F(mid(Y), P)`, where `V_Y` encloses inverses of
     every dependent-variable Jacobian in the box. Verified regularity and
     `N_Y subset Y` prove one dependent-variable root for every parameter
     value. Report `VERIFIED_PATCH`, not a unique point in the full space.
   - **m > n:** select `n` independent equation rows and contract with their
     square interval Newton operator. Keep checking all remaining equations.
     Certify a common root only with an exactly verified common midpoint, or
     subsystem inclusion plus exact identities expressing all extra equations
     in terms of the selected equations. Constant linear identities support
     analytic functions; polynomial division with zero remainder also supplies
     a valid identity. This is a conservative certificate, not a complete
     implementation of general polynomial/RUR certification.
3. If exclusion or existence cannot be proved, bisect the widest coordinate
   and retry. Preserve every unfinished box when a width, subdivision or time
   limit is reached. Singular or unsupported cases remain `UNRESOLVED`.

Small residuals, a pseudoinverse step, zero-containing residual intervals and
intersections of subsystem root boxes never prove a common root exists.
For example, `F(x) = (x, x-1)` has no common root: the exact identity
`F_1-F_2=1` excludes the entire domain, even though each selected scalar
equation has its own root. When full-system compatibility cannot be proved
or disproved, the framework retains the box as unresolved. Subdivision can
improve bounds but cannot guarantee certification of every nonlinear system.
`search_complete` means no unclassified boxes remain; it does not mean every
root has been computed as an exact number or every patch narrowed to tolerance.

For `sin(x)-p=0`, `x in [-10,10]`, `p in [-2,2]`, select `p` as dependent:
`dF/dp=-1`, so Newton contracts `p` to `[-1,1]` and certifies a root patch
parameterized by the full `x` interval. The result encloses the curve
`p=sin(x)`; not every point of the rectangle is a zero.

The app divides the selected time equally between critical/branch boundary
coverage and program output root solving. Each phase has the selected subdivision cap. Incomplete root coverage is reported, but the full-domain
path-region search independently proves every retained box and does not
require that root coverage be complete.
Boundary coverage subdivides regular surface boxes that still cover a nominal
point proved off the boundary. This makes the complement useful for curved
surfaces without dropping any possible roots. Refinement remains budgeted.

If the boundary phase stops between equations or during extraction, every
unprocessed known equation retains the full input domain as unresolved.
Extraction failures and interrupted extraction also add full-domain unresolved
coverage. Such records are displayed with the final matrices and make the
search incomplete; they are never replaced with an empty root set.

## Constants, C1 checks and deadlines

The **Derivative method** selector supports Symbolic Differentiation, Forward
Mode AD and Reverse Mode AD for square, rectangular and componentwise boundary
Newton calculations. AD treats every input symbol as a tape leaf and retains
all input intervals while seeding/accumulating the selected partial derivative.
It does not substitute other inputs at nominal values. Changing the selector
invalidates stored root and region results; scalar legacy APIs retain the same
three backends.

- Graph-derived equations preserve the exact constants used by execution.
  Point constants use their stored rational bounds; mathematical `pi`, `e`
  and `tau` remain symbolic. Other non-point constants stay unresolved rather
  than being replaced by rounded display values. Thus a Python literal `0.1`
  uses the same exact binary-float rational in execution and its root equation.
- C1 verification strictly excludes switching surfaces, including scalar and
  negated truth guards. Modulo and floor division require the entire quotient
  strictly inside one open integer cell. A jump at a closed endpoint is not
  accepted merely because its floor value is constant on the box.
- The public square, rectangular, coupled and joint/vector workflow APIs use
  a supervised worker. The deadline includes worker startup, equation
  extraction, simplification and numerical search. Long symbolic operations
  can be interrupted. `elapsed_seconds` reports the entire call. Process
  termination/cleanup adds a small bounded OS overhead after the deadline.
- Nested calls share their worker's budget. `hard_timeout=False` is intended
  for callers already supervised by a bounded worker, and for in-process
  diagnostics: it has cooperative checkpoints, not interruptible SymPy calls.
  Such calls still include preprocessing in their reported elapsed time.
- A hard timeout returns the original domain as unresolved. Progress not
  returned before termination is conservatively discarded, never turned into
  a no-root or differentiability claim. Only completed certificates are shown.

The legacy scalar APIs below retain their existing cooperative runtime limits;
the app's two Newton search phases use the supervised APIs described above.

## Preconditioned Krawczyk fallback

If interval inverse enclosure fails, use an exact rational midpoint-Jacobian
inverse C as a preconditioner and evaluate
`K(X) = mid(X) - C F(mid(X)) + (I - C J(X)) (X - mid(X))`.
All products are enclosed. An empty intersection excludes roots. Closed
inclusion together with `||I-C J(X)||_infinity < 1` proves a unique root;
a nonsingular midpoint or small residual alone proves nothing. Histories
record `operator`, `preconditioner` and `contraction_norm`; a preconditioner
is never labeled an inverse enclosure. Rectangular searches apply the same
fallback to their selected square block, retaining interval parameters and
requiring exact compatibility for extra equations. Singular cases can remain
unresolved. This is not a universal solver or a Gauss-Newton least-squares
existence test.

## Square matrix update

Each iteration computes:

1. The current interval vector X and midpoint vector m = mid(X).
2. The whole function vector F(m).
3. The full interval Jacobian J(X).
4. An inverse enclosure V(X) containing every inverse of a matrix in J(X).
5. The matrix product V(X) F(m) and N(X) = m - V(X) F(m).
6. One updated vector X_new = X intersect N(X).

For one input, V is the interval reciprocal. For two inputs, the explicit
adjugate/determinant formula reproduces the handwritten calculation. The
interval determinant must exclude zero. For larger systems, verified interval
elimination solves against each identity column to enclose the inverse.
An ordinary floating-point inverse is never used as an interval certificate.
Matrices, substitutions, Newton images and updated vectors print to the terminal;
calculation history stores F(m), J(X) and V(X).

Iterations continue until the tolerance, stagnation or iteration limit.
An empty Newton intersection excludes roots. Closed Newton inclusion proves
existence; verified regularity establishes uniqueness. Exactly verified roots
also establish existence after regularity has been proved. A narrow box alone
is not a root certificate. Unresolved boxes are bisected along their widest
coordinate and retried under shared time/subdivision budgets. Unfinished boxes
are retained explicitly. Duplicate root certificates at shared split faces
may remain separate.

Enable **Use separate intervals for each input** to enter different bounds.
For F = (x1*x1+x2*x2-5, x1*x2-2) and X0 = [1.6,2] x [1,1.4],
the first Newton image is approximately [1.9386667,2.7066667] x
[0.2933333,1.0613333], and the first intersection is
[1.9386667,2] x [1,1.0613333]. Repeated updates certify (2,1).
The printed/stored bounds are rigorous rational enclosures, not these rounded
illustrative decimals. Theorem 9.6's unconditional convergence is not claimed.

**Form Candidate Input Intervals** uses completed individual boundary coverage
and the selected positive epsilon margin. It subtracts the union of expanded
boundary boxes from the initial domain and retains every remaining joint box.
It does not run root searches again or certify the candidates. Incomplete
boundary coverage remains unresolved and produces no candidates.
**Verify** proves definedness, C1 smoothness and nominal-path agreement for
these candidates. Only boxes satisfying all three are displayed as verified.
See `Find_Cont_Diff_Interval/README.md` for the epsilon exclusion algorithm.

## Programmatic APIs

`vector_interval_newton(equations, variables, bounds)` implements one square
system's repeated matrix updates. `apply_vector_interval_newton(...,
task='Coupled roots', equations=...)` adds subdivision and shared budgets.
`apply_coupled_boundary_newton` selects the app's simultaneous equations.
`apply_joint_interval_newton(..., roots_only=True)` remains available for
separate boundary-surface coverage used by differentiability analysis.
`rectangular_interval_newton(equations, variables, bounds)` in
`rectangular_newton.py` implements the rectangular branch-and-prune search.

## Research basis and scope

- A. Neumaier, *Interval Methods for Systems of Equations*, Cambridge University
  Press (1990): interval linear algebra and square Newton existence tests.
  https://www.cambridge.org/core/books/interval-methods-for-systems-of-equations/1BC3BDF16A2F4EC44EAFAD75051733DA
- B. J. Kubica, *Interval Methods for Solving Underdetermined Nonlinear Equations
  Systems*, Reliable Computing 15, 207–217 (2011): componentwise Newton,
  variable selection and branch-and-prune for solution manifolds. The present
  implementation uses a regular square-block inclusion certificate per
  parameter slice, rather than assuming coordinate contraction proves existence.
  https://www.reliable-computing.org/reliable-computing-15-pp-207-217.pdf
- P. Van Hentenryck, D. McAllester and D. Kapur, *Solving Polynomial Systems
  Using a Branch and Prune Approach*, SIAM J. Numer. Anal. 34(2), 797–827 (1997).
  https://doi.org/10.1137/S0036142995281504
- T. Duff, N. Hein and F. Sottile, *Certification for polynomial systems via
  square subsystems*, J. Symbolic Computation 109, 367–385 (2022): why a
  subsystem certificate needs additional compatibility information. The code
  uses exact identities where available, not the paper's full algebraic methods.
  https://doi.org/10.1016/j.jsc.2020.07.010
- L. Jaulin, M. Kieffer, O. Didrit and E. Walter, *Applied Interval Analysis*
  (2001): contractors and verified set computations.
  https://doi.org/10.1007/978-1-4471-0249-6

## Legacy scalar API

The following coordinate APIs remain for compatibility with existing clients
and tests. The application buttons no longer call these scalar searches.
Within these legacy APIs only, other inputs stay fixed at nominal values.

```python
from Apply_Interval_Newton_Method import apply_interval_newton

result = apply_interval_newton(
    records, graph, {'x': ('-100', '100')},
    roots_only=True,
    tolerance=1e-8, max_iterations=50, max_subdivisions=256, max_seconds=60,
)
```

Each input and recorded boundary has one `boundary_searches` entry, even
when different critical operations share its equation. Each entry contains:

- `source_boundary_equations`, the original boundary used for display.
- `function` and `fixed_inputs`, the scalar calculation and substitutions.
- `domain`, `roots`, and `unresolved_intervals`.
- `search_complete`, `subdivisions`, and `status`.
- `subdivision_limit`, `time_limit_seconds`, `elapsed_seconds`, and `stopping_reason`.
- `newton_checks`, including parent attempts and their final dispositions.
- `excluded_intervals`, recording value or Newton exclusion evidence.

The top-level `newton_checks` also lists all attempts for compatibility. Final
root decisions must use `boundary_searches`, not unresolved parent attempts.
The UI displays all roots together with their input and fixed-input context;
choosing calculation details does not change which inputs were searched.
The optional API-only `root_variable` argument remains available for callers
that explicitly need a single-coordinate calculation.

## Root isolation

`isolate_boundary_roots(expression, variable, bounds, tolerance=1e-8,
max_iterations=50, max_subdivisions=256, max_seconds=60)` searches the whole D.
It first discards intervals whose function enclosure excludes zero. Otherwise,
it applies the standard midpoint update `N = mid(X) - f(mid(X))/F'(X)` and
`X_next = X intersect N`. Newton intervals are rounded outward to a rational
decimal grid with 60 fractional digits to bound denominator growth. A narrow
interval alone never certifies existence.

If Newton cannot certify or exclude the roots in a box, that box is bisected
into closed halves. Shared endpoints are retained in both halves. Overlapping
root certificates are combined only if a derivative enclosure proves uniqueness
across both enclosures. The original boundary equations remain available
separately from their internal arithmetic forms. Value exclusion may use a hull
of possible arithmetic branches, but Newton differentiation requires an
established smooth branch on its interval.

For `x*(x-2)*(x+50)*(x-75)` on `[-100,100]`, this produces four separate proved
enclosures, near `-50`, `0`, `2`, and `75`. For `sin(x)-1/2` on `[0,4]`, it
isolates the two roots near `pi/6` and `5*pi/6`.

The subdivision limit and time budget preserve known roots and every unfinished
interval. The UI exposes both limits and displays their usage and the actual
stopping reason; 256 is an upper bound, not a required number of subdivisions.
`stop_reasons` distinguishes `TIME_LIMIT`, `SUBDIVISION_LIMIT`, `WIDTH_LIMIT`,
and `NON_ISOLATED`. Identically zero boundaries and multiple roots with zero derivative
are not incorrectly certified as isolated unique roots. A complete search means
all boxes were classified; individual root enclosures may still report that a
requested width tolerance was not reached before an iteration limit.

## Safe coordinate intervals

`candidates_from_newton(result, domains, epsilon)` excludes every final root
enclosure with the chosen positive margin. An incomplete search conservatively
produces no candidates for that input. Explicit API-only single-input searches
do not treat unselected inputs as safe.

Passing prepared candidates to `apply_interval_newton(...,
candidate_intervals=candidates)` independently verifies boundary exclusion,
primitive domains, continuous differentiability, and execution-path stability.
The default API without `roots_only` also uses the shared root-isolation search
when it must prepare its own candidates. Retained endpoints are rounded inward;
root enclosures are formatted outward.

These certificates concern real-arithmetic scalar coordinate slices, not their
multidimensional Cartesian product or IEEE floating-point execution. Unsupported
operations and incomplete exploration remain unresolved.

Literal truth conditions such as `while True` do not create input-space
switching boundaries. Nested `Min`/`Max` expressions use strict interval
selection for smooth Newton steps and guarded branches for differentiation
with all three backends. Exclusion-only value evaluation may enclose both
selections; a tie or possible switch is never a smooth-root certificate.

For `conditional_sine` at `(2, 0.5)`, the nominal trace covers two iterations.
Root searches over that trace do not cover additional iterations or branches
that other inputs may execute. Region and Verify checks certify finite loops
only after proving all occurrence-specific guards and fixed integer range bounds.

For rational boundary expressions `n/d`, root isolation searches the numerator
equation and accepts a root only after proving the denominator nonzero and the
original expression smooth on its enclosure. Search records retain the original
function, the transformed search equation, and the denominator condition.
This avoids false unresolved zero searches around reciprocal poles. It does
not certify those poles as valid program inputs: denominator boundaries are
still isolated separately. A numerator root whose denominator may vanish
remains unresolved.
