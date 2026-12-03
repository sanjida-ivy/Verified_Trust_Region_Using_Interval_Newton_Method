# Interval Newton boundary roots and verified coordinate intervals

The UI order is **Identify Critical Operations**, **Apply Interval Newton Method**,
then **Find Cont. Differentiable Interval**. Every discovered input is searched
automatically; during each search the other inputs remain fixed at nominal values.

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
that other inputs may execute. Loop certification remains unsupported.

For rational boundary expressions `n/d`, root isolation searches the numerator
equation and accepts a root only after proving the denominator nonzero and the
original expression smooth on its enclosure. Search records retain the original
function, the transformed search equation, and the denominator condition.
This avoids false unresolved zero searches around reciprocal poles. It does
not certify those poles as valid program inputs: denominator boundaries are
still isolated separately. A numerator root whose denominator may vanish
remains unresolved.
