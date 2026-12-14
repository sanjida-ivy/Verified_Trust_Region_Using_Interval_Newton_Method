# Simultaneous certified search used by the button

`apply_generalized_interval_newton` calls `apply_recorded_system`, which
extracts every recorded critical/branch equation into one simultaneous F=0
system. Extraction and numerical work share a supervised time budget.
`solve_certified_system` is also available for explicitly supplied equations.
Program outputs are not used as equations.

The search implements the requested queue/contract/certify/branch sequence:

1. Validate variables, finite bounds, settings, and extension interfaces.
2. Queue D. Subtract already certified full-box uniqueness regions from each
   popped box using a safe closed-box difference (shared faces may remain).
3. Exclude a box if any equation's interval value excludes zero. Apply
   root-preserving row contractors to every equation. For square systems,
   apply preconditioned interval Gauss-Seidel. Never divide by an ordinary
   interval containing zero.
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
   normalized by its initial width, subject to S and T. Preserve every active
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
