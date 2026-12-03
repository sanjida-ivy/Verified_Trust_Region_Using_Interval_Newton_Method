# Trust-region verifier handoff

`prepare_trust_region` accepts critical-operation records, domain interval D,
and the derivative method:

```python
from Find_Non_Differentiable_Points.trust_region_verifier import prepare_trust_region

result = prepare_trust_region(
    records,
    nominal_graph=graph,
    input_domains={'x': ('-100', '100')},
    differentiation_method='Reverse Mode AD',
)
```

The implementation solves single-input boundary equations within D using SymPy.
Points are combined per input variable and returned in `boundary_points`, for
example `{'x': '{-1, 2}'}`. Terminal output is simply:

```text
Boundary points:
x: {-1, 2}
```

Intermediate variables are expanded using occurrence-specific dependencies in
the nominal graph. For each input variable, other inputs are fixed at their
nominal values before solving within D. These are coordinate slices through the
nominal point, not the complete multi-input boundary surface. Unsupported operations
and integer-indexed families add an unresolved note. These boundaries do not prove
that the full program output is non-differentiable.
The verifier still
returns `status='UNAVAILABLE'`, `certified=False`, and `region=None`.
The verification implementation was removed; no region or safety certificate
is computed. The sidebar retains domain interval D and the derivative method
for the handoff. Historical mathematical search tests refer to the removed backend.

After building the graph, executing the nominal path, and identifying critical
operations, click **Find Non Differentiable point** to calculate boundaries and display
interactive final-output curves. The horizontal axis is the varied input within D;
the vertical axis is the program's final output. Other inputs remain nominal.
Red dashed lines mark boundaries and a blue point marks the nominal output.
The controlled interpreter samples each curve, including branch changes, with
invalid evaluations omitted and breaks at known boundaries. Sampling is cached
and limited to eight seconds per input; partial plots are identified. These sampled
curves are approximations. Plots support hover values, zoom, and pan;
changing the source, nominal inputs, or domain clears old results.

The **Find Continuously Differentiable Interval** button uses
`Find_Cont_Diff_Interval` to compute the coordinate
interval containing each nominal input between the nearest known boundaries,
clipped to D. Boundary endpoints are excluded; domain caps are included when not
boundaries. Other inputs remain nominal. Results are candidates, not C1 proofs
or a joint safe box. Incomplete/non-isolated boundaries or a nominal boundary
return unresolved instead of an interval.
Resolved intervals are shaded green on the final-output plots.
