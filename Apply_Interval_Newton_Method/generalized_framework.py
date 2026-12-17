"""Button entry point: Algorithm 4.2 on extracted critical/branch equations."""
import time

from .certified_system import apply_recorded_system
from ExecutionTracing.analysis_limits import (
    NEWTON_SEARCH_SECONDS, NEWTON_SEARCH_SUBDIVISIONS,
    NEWTON_SEARCH_ITERATIONS, NEWTON_SEARCH_SWEEPS,
)

SIMULTANEOUS_SYSTEM_VERSION = 7


def apply_generalized_interval_newton(records, graph, input_domains, *, tolerance=1e-8,
        max_iterations=NEWTON_SEARCH_ITERATIONS, max_subdivisions=NEWTON_SEARCH_SUBDIVISIONS,
        max_seconds=NEWTON_SEARCH_SECONDS, precision_limit=80,
        differentiation_method='Symbolic Differentiation', hard_timeout=True,
        contraction_factor=0.5, max_sweeps=NEWTON_SEARCH_SWEEPS, nominal_only=False):
    """Solve all extracted equations simultaneously, preserving unresolved coverage."""
    started = time.monotonic()
    search = apply_recorded_system(records, graph, input_domains, tolerance=tolerance,
        max_iterations=max_iterations, max_subdivisions=max_subdivisions,
        max_seconds=max_seconds, precision_limit=precision_limit,
        differentiation_method=differentiation_method, hard_timeout=hard_timeout, algorithm_only=True,
        contraction_factor=contraction_factor, max_sweeps=max_sweeps, nominal_only=nominal_only)
    selected_boundaries = [dict(operation=record['operation_expression'],
        equation=branch.get('nominal_equation', branch['equation']),
        conditions=branch['conditions'], nominal_parameters=branch.get('nominal_parameters', {}))
        for record in records for boundary in record.get('boundaries', [])
        for branch in boundary.get('all_branch_combinations', []) if branch.get('on_nominal_path') is True]
    search['equation_selection'] = 'nominal_path' if nominal_only else 'all_branches'
    if nominal_only:
        search['selected_boundary_equations'] = selected_boundaries
    search.setdefault('R', search.get('certified_boxes', []))
    search.setdefault('U', search.get('unresolved_boxes', []))
    search.setdefault('R_iso', [r for r in search['R'] if r.get('unique')])
    search.setdefault('R_man', [r for r in search['R'] if r.get('status') == 'VERIFIED_MANIFOLD'])
    search.setdefault('R_cand', [r for r in search['R'] if not r.get('root_verified')])
    search.setdefault('status', 'INCOMPLETE')
    search.setdefault('diagnostics', [])
    search.update(mode='coupled_boundary_roots', algorithm='4.2', equation_semantics='simultaneous',
        scope=('Common zeros of the selected nominal-branch algebraic equations. Branch conditions are stored separately; roots of these formulas are not automatically admissible for the original program.'
               if nominal_only else
               'Common zeros of all extracted critical/branch equations. This is not a union of unsafe boundaries.'))
    names = list(graph['nominal_inputs'])
    vectors = [dict(box=r['box'], status=r.get('status', 'BOUNDARY_ENCLOSURE'), root_verified=r.get('root_verified', False),
                    uniqueness_scope=r.get('uniqueness_scope'),
                    equation='simultaneous F = 0', root_variables=names) for r in search['R']]
    vectors += [dict(box=u['box'], status='UNRESOLVED', root_verified=False,
                     equation='simultaneous F = 0', root_variables=names) for u in search['U']]
    search['root_vectors'] = vectors
    coverage = dict(mode='vector_boundary_roots', variables=names,
        differentiation_method=differentiation_method,
        initial_box=search.get('initial_box', input_domains), root_vectors=vectors,
        incomplete=search['status'] != 'COMPLETE', equations=search.get('equations', []),
        boundary_errors=search['diagnostics'], boundary_semantics='simultaneous_common_zeros',
        newton_checks=search.get('newton_checks', []), subdivisions=search.get('subdivisions', 0),
        simultaneous_root_results=search)
    from Find_Cont_Diff_Interval.box_exclusion import final_boundary_hull
    coverage['final_boundary_matrix'] = final_boundary_hull(coverage)
    search['final_boundary_matrix'] = coverage['final_boundary_matrix']
    search['incomplete'] = coverage['incomplete']
    return dict(boundary_coverage_results=coverage, newton_results=search,
        differentiation_method=differentiation_method,
        newton_elapsed_seconds=time.monotonic() - started)
