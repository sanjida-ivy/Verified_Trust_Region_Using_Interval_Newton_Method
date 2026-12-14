> Current button semantics: Step 4 solves simultaneous common roots.
> Step 5 uses the stored hull only when U is empty. Common-root exclusion
> does not remove every individual unsafe boundary; Verify must check the
> actual program. Underdetermined slice certificates leave the surrounding
> full-domain coverage unresolved and therefore defer candidate formation.

# Step 5: form candidate input intervals with epsilon margin

The **Form Candidate Input Intervals** button calls
`form_candidate_input_intervals(graph, input_domains, boundary_coverage, epsilon=...)`.
The UI has one **Boundary exclusion ε (input units)** control. Path-region
resolution is no longer part of the application workflow.

Use the completed critical/branch boundary search in the same input domain D.
First take the coordinatewise interval hull of all boundary boxes to obtain
one final matrix. Expand this matrix by epsilon and subtract it from D.
For D = [-2, 2], final enclosure R = [0, 0] and epsilon = 0.1, the
candidates are [-2, -0.1] and [0.1, 2]. For several boundary boxes,
their gaps are included in the hull and are excluded as well.

For several inputs, subtract the expanded joint hull using a slab
decomposition; separation in one coordinate is sufficient. The result
can contain several candidates. The hull can conservatively remove the
nominal input even when that point is off the true boundary.

For conditional sine with x,p in [-10,10], the final matrix is
x in [-10,10], p in [-1,1]. With epsilon = 0.05, Step 5 returns exactly
x in [-10,10], p in [-10,-1.05] and x in [-10,10], p in [1.05,10].
The nominal point (2,0.5) is absent. Verify certifies the first candidate
for the nominal branch and identifies the second as a different branch.

Step 5 never repeats root searches, executes the program or substitutes other
inputs nominally. Output-zero enclosures are not critical-boundary exclusions.
Incomplete or failed critical-boundary coverage produces no candidates and
retains D as unresolved. A deadline also produces no candidate certificate.
Changing ε invalidates candidates and Verify results while preserving the
stored Newton searches.

These are **candidates only** (`status='CANDIDATE'`, `c1_certified=False`).
Avoiding known boundaries does not prove that the program is defined, smooth
or on the nominal path. **Verify** independently checks all three conditions;
only passing boxes form the verified trust region.

The compatibility API `determine_verified_trust_region` now delegates to the
same epsilon candidate formation. The lower-level `interval_boxes_from_roots`
API retains per-box subtraction and legacy nominal-box selection for
explicit programmatic use; the application uses the single final hull.

`find_nominal_path_region` remains a separate programmatic interval-paving
API for existing clients. Its resolution parameter is not a Step 5 UI control.
