"""Button entry point: simultaneous critical/branch root certification."""
import time

from .certified_system import apply_recorded_system

SIMULTANEOUS_SYSTEM_VERSION = 1


def apply_generalized_interval_newton(records, graph, input_domains, *, tolerance=1e-8,
        max_iterations=50, max_subdivisions=256, max_seconds=60, precision_limit=80,
        differentiation_method='Symbolic Differentiation', hard_timeout=True):
    """Solve all extracted equations simultaneously, preserving unresolved coverage."""
    started = time.monotonic()
    search = apply_recorded_system(records, graph, input_domains, tolerance=tolerance,
        max_iterations=max_iterations, max_subdivisions=max_subdivisions,
        max_seconds=max_seconds, precision_limit=precision_limit,
        differentiation_method=differentiation_method, hard_timeout=hard_timeout)
    search.setdefault('R', search.get('certified_boxes', []))
    search.setdefault('U', search.get('unresolved_boxes', []))
    search.setdefault('status', 'INCOMPLETE')
    search.setdefault('diagnostics', [])
    search.update(mode='coupled_boundary_roots', equation_semantics='simultaneous',
        scope='Common zeros of all extracted critical/branch equations. This is not a union of unsafe boundaries.')
    names = list(graph['nominal_inputs'])
    vectors = [dict(box=r['box'], status='BOUNDARY_ENCLOSURE', root_verified=False,
                    equation='simultaneous F = 0', root_variables=names) for r in search['R']]
    vectors += [dict(box=u['box'], status='UNRESOLVED', root_verified=False,
                     equation='simultaneous F = 0', root_variables=names) for u in search['U']]
    coverage = dict(mode='vector_boundary_roots', variables=names,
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
