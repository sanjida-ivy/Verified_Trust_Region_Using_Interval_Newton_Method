# Current search procedure: independent left/right regions

The search now follows nominal certification -> optional seed -> split about the
nominal point -> independent incremental left/right growth -> Interval Newton
analysis at every increment -> complete side certification -> retain each side's
last SAFE region -> certify combined bounds -> return the last complete joint box.

New modules:

- `Find_Non_Differentiable_Points/directional_search.py`: separate side states/certificates,
  histories, independent steps/stops, and certified bound integration.
- `Find_Non_Differentiable_Points/boundary_analysis.py`: per-increment Newton analysis of all
  occurrence-specific boundaries, using the selected AD method and explicit
  interval parameters for other varying inputs.
- `UI/directional_regions.py`: independent left/right certificate display and
  warnings when their complete combination is not certified.
- `Find_Non_Differentiable_Points/test_directional_search.py`: direct coverage of the new
  procedure, ordering, independent limits, combination failures, and checkpoints.

Updated verifier orchestration, solver budget callbacks, checkpoint recovery,
UI invalidation/display, regression expectations, and API documentation.
The shared Newton budget is 4096 steps by default, with at most 32 steps per
individual root analysis. An exhausted shared budget retains complete certificates.

Each side is a full certified box from its explored bounds to the nominal point.
Independent side certificates do not prove the multivariate hull: mixed corners
must be certified too. Failed combinations retain both independent certificates
and the last jointly certified final box. `combination_status=PARTIAL` records
this distinction; timeout recovery can mark a pending combination INCOMPLETE.
The saved final box remains monotone and contains the nominal inputs.

`branch_boundary_simulation.md` and its exact JSON were regenerated for this
procedure. With the documented finite defaults, both independent sides finish
and their full combination is unaccepted; the final jointly certified box is
retained. The report includes every candidate's phase, Newton evidence status,
and whole-box result.

**Current validation: 51 tests passed in 60.789 seconds.**
The full numerical, Newton, both AD, independent-side, timeout-recovery, and
Streamlit integration output is in `test-results.txt`.
The original implementation record below describes the earlier delivery; its
39-test count is historical and superseded by the current result log.

---

# Implementation delivery

Implemented in `D:\Thesis\Verified_Trust_Region`.

## Changed files

- `Find_Non_Differentiable_Points/trust_region_verifier.py`: authoritative
  SAFE/UNSAFE/UNKNOWN whole-box certifier; covering subdivision; nominal-first,
  independent asymmetric face search; separate settings/budgets; artifact
  validation; explicit safety predicates; certificate retention and metadata.
- `Find_Non_Differentiable_Points/boundary_evaluator.py`: rigorous primal evaluator,
  trace completeness checks, forward and actual reverse AD, shared-node tapes,
  adjoint reset, occurrence bindings, full directional chain rule, and
  Boolean/conditional selector preservation.
- `Find_Non_Differentiable_Points/interval_ad_rules.py`: nonsmooth and integer
  discontinuity guards, and correct derivative of selected Boolean operands.
- `Find_Non_Differentiable_Points/interval_newton.py`: separate root-refinement
  tolerance; derivative-zero subdivision remains conservative.
- `Find_Non_Differentiable_Points/verification_worker.py`: AD/policy propagation,
  atomic complete-certificate checkpoints, and timeout/failure recovery.
- `Find_Non_Differentiable_Points/serialization.py`: exact rational and explicit infinity JSON.
- `Find_Non_Differentiable_Points/__init__.py`: updated package scope description.
- `CriticalOperationDetection/detection_result.py`: schema version and exact
  rational-compatible artifact fingerprinting.
- `ExecutionTracing/runtime.py`: distinguish proved domain violations from
  uncertainty; mathematical abs/relu validity and stable first-index selector ties.
- `UI/LeftSidePanel.py`: both AD choices, margin/tolerance, finite S labels.
- `UI/UI_body.py`: separate graph/configuration identities; asymmetric radii,
  proof scope, bounds, per-face reasons, and retained-certificate warnings.
- `UI/operation_regions.py`: joint-certificate evidence instead of obsolete
  independent-operation/intersection claims.
- `Find_Non_Differentiable_Points/test_region_verification.py`: mathematical, Newton,
  forward/reverse AD, asymmetric search, persistence, and worker recovery coverage.
- `Find_Non_Differentiable_Points/test_ui_integration.py`: existing UI handoff and graph
  reuse regressions, updated joint-search expectations, AD propagation, and
  settings invalidation.
- `README.md` and `Find_Non_Differentiable_Points/README.md`: current API and proof limitations.

## Validation

Executed the original regression suite during development. Its assertions for
unchecked empty-list domain returns, failed-seed certificate loss, fixed-step
endpoints, and per-operation intersections conflict with the requested behavior;
the regression tests now exercise the replacement joint-certification contract.

Final command:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s Find_Non_Differentiable_Points -t .
```

**39 tests passed in 16.773 seconds.** Full output: `test-results.txt`.
Worker and UI tests ran with Windows temporary-file access outside the sandbox;
the sandbox blocked the subprocess temporary files. Streamlit AppTest was used;
no UI server was started.

Tests cover strict/closed endpoints, abs asymmetry, comparison/equality paths,
multiple constraints, nonlinear operands, even roots, coupled boxes, forbidden
holes, unsupported semantics, loops, empty lists, unused operations, seed failure,
fixed inputs/caps, deterministic budgets, artifact mutation and JSON round trips,
nominal failure distinctions, shared-subexpression AD and directional derivatives,
selected backend propagation, nonsmooth rules, reverse-tape exhaustion,
short-circuit/conditional guards, and worker checkpoints. A deterministic timeout
simulation exercises parent recovery after growth with a partially written final
output; actual subprocess tests also cover the hard-deadline path.

## Actual proof scope and limitations

The scope is real-arithmetic domain validity plus nominal path/selector
preservation, rigorous output enclosures, and any supplied explicit safety
predicates. It does not establish physical safety or complete IEEE execution.

Supported operation rules and their hypotheses are detailed in
`Find_Non_Differentiable_Points/README.md`: scalar arithmetic and powers, logarithmic,
trigonometric/hyperbolic functions, sqrt, abs/relu, stable selectors, rounding,
comparisons, and Boolean/conditional selection. Unsupported or unresolved rules
produce UNKNOWN; nonsmooth derivatives are never fabricated.

The implementation supports finite closed search/domain boxes. Strict boundaries
use certified interior approximations. There is no unrestricted affine half-line
mode, open/unbounded interval arithmetic, infinite-tail theorem, extended Newton
division, global optimality proof, or positive-width variable-input loop proof.
All returned boxes have `maximal=false`. No infinite result is inferred from
finite exploration. Accepted certificates survive incomplete exploration.
