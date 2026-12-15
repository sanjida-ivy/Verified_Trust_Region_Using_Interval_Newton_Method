# Algorithm 1 search used by the button

The button selects `algorithm_only=True` in `apply_recorded_system`, which
calls `algorithm42.solve_algorithm42` (version 3). The internal algorithm identifier
`4.2` is retained for compatibility. It implements report Algorithm 1, including
parametric verification of underdetermined solution manifolds.

| Guide step | Implementation |
| --- | --- |
| 1 | Validate the finite initial box and positive tolerance. |
| 2–3 | Compute midpoint values and exclude a box if any equation interval misses zero. |
| 4 | Enclose the full m-by-n Jacobian using the selected derivative backend. |
| 5A | For square systems, attempt a verified inverse enclosure of every matrix in J(X). Use N=c−V F(c) only when this succeeds. |
| 5B | Otherwise compute the exact rational midpoint pseudoinverse C=M†, B=C J(X), and b=−C F(c). Run GIGS on the stacked original and preconditioned rows, starting at D=X−c. Use N=c+D. |
| 5C | For m<n, keep free variables as interval parameters. Require strict parametric Krawczyk inclusion and an enclosing infinity-norm bound below one. |
| 6 | Compute the componentwise intersection X_new=X∩N. |
| 7 | Discard an empty intersection; certify isolated uniqueness only for strict Case A inclusion; accept verified Case C manifolds; accept narrow boxes as candidates; continue when w(X_new)≤ρ w(X). |
| 8 | Otherwise bisect X_new along its widest coordinate. |
| 9 | Process both child boxes until each is excluded, accepted, or retained as unfinished coverage at a resource limit. |

R contains verified Case A roots, verified Case C manifolds and width-accepted candidate enclosures; U
contains unfinished boxes. COMPLETE means every box was excluded or accepted;
individual record labels state which enclosures have existence and uniqueness
proofs. Case B never infers uniqueness from its constrained correction image.
Regularity failure selects Case B, rather than silently inverting a singular
interval matrix. Case C uses a parametric Krawczyk certificate over every
parameter value, never a fixed-parameter slice. `R_iso`, `R_man` and `R_cand`
expose distinct accepted records; `R` remains their combined list. A manifold
certificate proves a unique dependent solution per parameter, not a unique
isolated root. Certificate domains and full parameter boxes are retained.
The stored enclosure also intersects the dependent coordinates with the
verified parametric image, which retains every root from the original box.
For sin(x)-p this gives the useful hull [-10,10] x [-1,1], rather than
retaining the full starting box.
Up to 32 dependent-coordinate partitions are attempted per box. Singular
crossings and graphs touching dependent-box faces can remain unresolved.
Compatibility proofs, exact-witness searches and certified-region subtraction
are not used.

Equation extraction and the final hull are the app's input/output adapters.
Time, subdivision, precision, Newton iteration and GIGS sweep limits remain
operational safeguards. The default contraction factor is ρ=0.5. Both ρ and
the sweep limit can be set under Search settings; changing them invalidates
stored results. The trace records inverse enclosures or C, B, b, stacked rows,
corrections, intersections, contraction decisions and bisection axes.

Step 4's extended defaults are seven days (604800 seconds), 10 billion
subdivisions, 10000 Newton iterations per box and 1000 GIGS sweeps. The four
budget fields have no application-specific upper cap: Streamlit permits
integers up to 2^53−1. Larger settings can be entered without changing the
1e-8 tolerance. Existing old default values are upgraded once; custom
values are preserved. These budgets do not guarantee completion or increase
available memory. A new search is required after increasing a budget.

## Legacy certified API (not executed by the button)

Without `algorithm_only=True`, `apply_recorded_system`
extracts every recorded critical/branch equation into one simultaneous F=0
system. Extraction and numerical work share a supervised time budget.
`solve_certified_system` is also available for explicitly supplied equations.
Program outputs are not used as equations.

The separate legacy certified API implements this sequence:

1. Validate variables, finite bounds, settings, and extension interfaces.
2. Queue D. Subtract already certified full-box uniqueness regions from each
   popped box using a safe closed-box difference (shared faces may remain).
3. Exclude a box if any equation's interval value excludes zero. Apply
   root-preserving row contractors to every equation. Apply generalized
   row-wise interval Gauss-Seidel for every matrix shape, using the latest
   coordinate bounds. Square systems additionally use midpoint-inverse
   preconditioning when available; singular midpoints retain the original
   rows. Zero-containing coefficients use relational division, intersecting
   both quotient branches with the current correction interval before taking
   their hull. Ordinary interval division is used only for nonzero pivots.
4. Attempt Krawczyk certification. It requires the enclosed image to be
   included in its certificate domain and an infinity-norm contraction bound
   strictly below one. Earlier enclosing boxes from contraction may provide
   the uniqueness region W; the contracted root enclosure B remains inside W.
5. For m>n, try square subsystems and require exact constant-multiple or
   polynomial identities for **every** omitted equation. Unsupported identities
   remain unproved. A subsystem root alone is not a common-root certificate.
6. For m<n, fix the other parameters at exact rational midpoints and try square
   pivot-variable Krawczyk certificates. Such a certificate is recorded as
   `VERIFIED_SLICE`, with uniqueness **on that slice only**. It does not remove
   a full-dimensional parameter box or establish a patch for all parameters.
7. An exact all-equation midpoint witness proves existence. Without a
   uniqueness proof it has no W, cannot delete surrounding coverage, and does
   not turn a non-point box into a completed search.
8. Retain small uncertified boxes in U. Otherwise bisect the widest coordinate
   by absolute interval width, subject to S and T. Preserve every active
   and queued box on timeout or unsupported operations. Remove from U only
   coverage justified by full-box uniqueness records.

Results contain `R`, `U`, `status`, certificate diagnostics and iteration
histories. `status` is `COMPLETE` iff U is empty, `INCOMPLETE` otherwise;
structural invalid input returns `INVALID_INPUT`. COMPLETE does not imply a
root exists. With no extracted equations the UI has no boundary-root task,
returns empty R/U, and permits the initial domain as an unverified candidate.

R records retain B, an existence certificate and its uniqueness scope. W is
present only when justified; exact witnesses do not fabricate one. A point
domain whose only point is an exact root can be completely classified without
asserting uniqueness in any surrounding neighbourhood. Parameter slices remain
distinguished from full-box certificates in both the API and UI.

The final display matrix encloses R and U. It is not a new existence or
uniqueness certificate. Candidate formation is deferred when U is nonempty.

## Validated arithmetic and P

The built-in extensions use the existing interval evaluator and the selected
symbolic/forward/reverse derivative backend. Explicit API callers can provide
both `function_extension` and `jacobian_extension` callbacks returning Interval
objects; their enclosure validity is the caller's mathematical obligation.
Shape/type checks cannot prove a user callback encloses a true function.

`precision_limit=P` bounds the outward decimal grids (80..4096 places). Exact
rational operations remain exact. The elementary-function backend uses fixed
grids up to 80 places, and some existing contractors round at 60 places.
P is not an adaptive arbitrary-precision transcendental solver; increasing P
does not promise sharper certificates. Unsupported precision/operations remain
invalid or unresolved, never certified merely because their residual is small.

## Consequences of simultaneous semantics

For `1/x + 1/(x-1)`, F=(x,x-1) has no common root, although the two denominator
boundaries individually exist. This was explicitly selected as the button's
new semantics. Step 5 cannot infer program safety from the absence of common
roots. Verify independently checks defined outputs, C1 and the nominal path.

For x*y=0, exact witnesses and slices can be certified, but the crossing zero
set generally leaves U nonempty. For sin(x)-p=0, a single parameter slice does
not classify the entire solution curve. Width, time and subdivision limits
never upgrade these unresolved sets into certified root records.

## Notes about the earlier Gauss–Seidel-only image (superseded by Guide 2)

An empty correction or Newton intersection excludes the box: it must be
discarded rather than bisected. The row-wise correction vector starts in
X-mid(X), so its translated image is already constrained to X. Strict
interiority of that constrained image alone is not used as an existence
proof. The independent Krawczyk calculation above supplies the certificate.
A width below tolerance supplies only possible-root coverage, retained in U.
For rectangular systems, contraction preserves all common roots but does not
by itself establish existence, uniqueness, or coverage of a solution manifold.

The current button takes the equations extracted from critical operations
and branches. To solve explicit symbolic equations directly, call
`solve_certified_system(equations, variables, bounds, ...)`; bounds must give
one finite interval per variable. Enclosures concern only that initial box.
