# Step 5: form candidate input intervals with epsilon margin

The **Form Candidate Input Intervals** button calls
`form_candidate_input_intervals(graph, input_domains, boundary_coverage, epsilon=...)`.
The UI has one **Boundary exclusion ε (input units)** control. Path-region
resolution is no longer part of the application workflow.

Use the completed critical/branch boundary-root search in the same input domain D.
For each one-dimensional root enclosure R = [r_lo, r_hi], exclude its
ε-neighborhood and retain closed pieces ending at r_lo - ε or starting at
r_hi + ε. For D = [-2, 2], R = [0, 0] and ε = 0.1, the candidates are
[-2, -0.1] and [0.1, 2]. For several roots, subtract the union of their
expanded enclosures, keeping all remaining pieces of D.

For several inputs, expand every enclosure coordinate by ε, then subtract
the union of these joint boxes from D. Use a slab decomposition of the joint
complement; independently removing all coordinate projections would discard
valid combinations. Retained points are at least ε from every stored root box
in the infinity norm. Broad enclosures can conservatively remove more than
the true boundary neighborhood. Input domains themselves are never expanded.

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
API also supports legacy nominal-box selection when explicitly requested;
the application retains all joint candidates.

`find_nominal_path_region` remains a separate programmatic interval-paving
API for existing clients. Its resolution parameter is not a Step 5 UI control.
