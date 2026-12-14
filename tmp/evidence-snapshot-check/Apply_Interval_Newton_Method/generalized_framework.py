"""One application action over the existing verified, shape-specific solvers.

Boundary zero sets are a union; output equations are a simultaneous system.
This orchestration does not upgrade coverage or unresolved boxes to certificates.
"""
import math
import time

from .joint_newton import apply_joint_interval_newton
from .coupled_boundaries import apply_coupled_boundary_newton


def _summary(coverage, outputs):
    n = len(outputs.get('variables', coverage.get('variables', [])))
    q = len(outputs.get('equations', []))
    shape = outputs.get('system_type', 'unclassified')
    route = {
        'square': 'Matrix Interval Newton',
        'underdetermined': 'Selected square-block Interval Newton with interval parameters',
        'overdetermined': 'Selected square subsystem with full-system compatibility verification',
    }.get(shape, 'Unresolved equation extraction or classification')
    operators = sorted({h.get('operator', 'INTERVAL_NEWTON')
        for check in outputs.get('newton_checks', []) for h in check.get('history', [])})
    return dict(name='Generalized vector Interval Newton framework',
        boundary_method='Componentwise Interval Newton; each boundary searched separately',
        output_method=route, jacobian_shape=[q, n], operators_observed=operators,
        output_status=outputs.get('status', 'UNRESOLVED'),
        boundary_complete=not coverage.get('incomplete', True),
        output_complete=outputs.get('search_complete', False),
        compatibility_policy=('A subsystem certificate alone is insufficient. A common-root '
            'certificate requires verified regularity and either an exact common-point zero '
            'or inclusion plus exact identities for every extra equation.'),
        unresolved_policy=('Singular, unsupported, or budget-limited boxes remain unresolved; '
            'a small box or residual is not an existence proof.'))


def apply_generalized_interval_newton(records, graph, input_domains, *, tolerance=1e-8,
        max_iterations=50, max_subdivisions=256, max_seconds=60,
        differentiation_method='Symbolic Differentiation', hard_timeout=True):
    """Run both button phases, retaining their independent semantics and budgets.

    Each public phase is supervised by its existing worker and receives half
    the selected time and its own subdivision cap. Candidate formation and
    program-region verification remain subsequent actions.
    """
    seconds = float(max_seconds)
    if not math.isfinite(seconds) or seconds <= 0:
        raise ValueError('Total search time must be finite and positive.')
    started = time.monotonic()
    options = dict(tolerance=tolerance, max_iterations=max_iterations,
        max_subdivisions=max_subdivisions, max_seconds=seconds / 2,
        differentiation_method=differentiation_method, hard_timeout=hard_timeout)
    coverage = apply_joint_interval_newton(records, graph, input_domains,
        roots_only=True, refine_around_nominal=True, **options)
    outputs = apply_coupled_boundary_newton(records, graph, input_domains,
        equation_source='program_outputs', **options)
    return dict(boundary_coverage_results=coverage, newton_results=coverage,
        output_root_results=outputs, differentiation_method=differentiation_method,
        newton_framework=_summary(coverage, outputs),
        newton_elapsed_seconds=time.monotonic() - started)
