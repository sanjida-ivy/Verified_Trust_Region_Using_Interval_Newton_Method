These text files preserve tests written for the removed directional trust-region
solver and obsolete mocked UI. They are historical references, not skipped tests.
Their supported requirements have been migrated to executable tests for the
current root-search -> boundary exclusion -> C1 certification -> Verify workflow.
Old assertions accepting sqrt(0), branch jump endpoints or isolated coordinate
slices as joint C1 proofs were intentionally replaced by conservative checks.
