# Verify

The Verify button checks **every supplied closed candidate interval**, including
intervals that do not contain the nominal input. Each input varies separately;
all other inputs stay nominal. **Joint combinations are not certified.**

`verify_candidate_intervals(graph, intervals)` returns one result per candidate
under `inputs[name]["intervals"]`, plus totals. `verify_nominal_intervals` remains
an import alias with the new result shape.

- **CERTIFIED:** rigorous enclosing arithmetic proves defined numerical outputs
  and all reachable branch decisions on every piece covering the candidate.
- **UNSAFE:** a diagnostic execution proves a domain violation at an exact input
  witness, included in `counterexample`.
- **UNKNOWN:** unresolved bounds, unsupported constructs, invalid bounds, or a
  resource limit prevent a complete proof. This does not mean unsafe.

Endpoint and midpoint samples help find witnesses and traces; passing samples
never certifies a candidate. The traced path is replayed with interval inputs,
then unresolved pieces are bisected without dropping endpoints. All pieces must
pass for the original candidate to be certified. Output bounds and unresolved
pieces are retained as evidence. A failed enclosure alone is not a counterexample.

Nominal-path agreement is reported separately as YES (proved throughout a
certified candidate), NO (an observed different path), or UNKNOWN. A different
branch can still be safe. Safety does not assert continuous differentiability,
output accuracy, conditioning, or the absence of selector kinks.

Nominal path includes the active internal selections in the existing operation
recipes (including abs/fabs, ReLU, min/max, and rounding recipes). Verify reads
these from the supplied graph without changing graph construction or candidates.
Only active alternatives are compared, with occurrence-specific loop selections
and the existing ordered tie rules. Interval proof and bounded subdivision are
required for YES; a different exact diagnostic input establishes NO. Safety is
retained independently if internal path proof is inconclusive. Results include
`nominal_path_reason`, `nominal_path_counterexample`, `path_certified_pieces`,
and `path_unresolved_pieces`; the UI displays separate safety and path reasons.

The proof uses the existing runtime's rational/enclosing **real-arithmetic**
model, including elementary-function bounds. It is not a formal proof-assistant
certificate or a guarantee about Python floating-point/libm execution.
Finite `while` executions are certified by replaying occurrence-specific state
updates and proving every guard, including the final false test or the decision
leading to `break`/`return`. Fixed-integer `range` loops, nested loops, `continue`,
`break`, and loop `else` use the same path proof. Range arguments are checked
even when the sampled range is empty. Input-dependent range bounds that cannot
be proved fixed integers remain UNKNOWN. Nonterminating sampled executions
stop at the runtime budget and remain UNKNOWN.

Short-circuit boolean operations fail closed; branch or iteration-count
transitions may remain UNKNOWN when closed subdivisions cannot establish a
constant path. This is finite unrolling, not a general loop-invariant prover.
High defaults per candidate: 3,600 seconds, 1,000,000 diagnostic executions,
10,000 bisections. Shared defaults live in
`ExecutionTracing/analysis_limits.py`. Boundary searches allow 3,600 seconds
and 10,000 subdivisions; Newton allows 1,000 iterations. These are finite
budgets, not termination proofs. A full multi-candidate run may take hours.

The UI shows one row per candidate with input, interval, nominal membership,
safety, nominal path, and the actual reason. Below the table, each input lists every certified interval on the nominal path,
regardless of whether it contains the nominal input.
