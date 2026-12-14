"""Solve all recorded boundary equations as one simultaneous system."""
from fractions import Fraction
import sympy as sp
from sympy.solvers.solveset import NonlinearError

from .boundary_equations import boundary_equations
from .vector_newton import box_intervals, exact_box
from .vector_workflow import apply_vector_interval_newton
from .bounded_analysis import bounded_analysis

RECTANGULAR_SYSTEM_VERSION = 2


@bounded_analysis('coupled_boundary_roots')
def apply_coupled_boundary_newton(records, graph, input_domains, *, tolerance=1e-8,
                                  max_iterations=50, max_subdivisions=256,
                                  max_seconds=60, differentiation_method='Symbolic Differentiation',
                                  equation_source='critical_boundaries'):
    if equation_source not in ('critical_boundaries', 'program_outputs'):
        raise ValueError('Choose critical_boundaries or explicitly choose program_outputs.')
    names = list(graph['nominal_inputs'])
    if not names or set(names) != set(input_domains):
        raise ValueError('Supply a domain interval for every input.')
    intervals = box_intervals(input_domains)
    if any(not intervals[name].lo <= Fraction(value) <= intervals[name].hi
           for name, value in graph['nominal_inputs'].items()):
        raise ValueError('The input domain must contain the complete nominal input vector.')
    if Fraction(str(tolerance)) <= 0 or type(max_iterations) is not int or max_iterations < 1:
        raise ValueError('Tolerance and maximum iterations must be positive.')
    if type(max_subdivisions) is not int or max_subdivisions < 0 or max_seconds <= 0:
        raise ValueError('Supply a nonnegative subdivision limit and a positive time limit.')
    initial = exact_box(intervals)
    symbols = {name: sp.Symbol(name, real=True) for name in names}
    # Repeated operations may supply the same equation. Keep each distinct
    # equation once, without discarding independent constraints.
    equations = (list(dict.fromkeys(sp.simplify(eq) for eq in
        boundary_equations(records, graph, symbols, internal_arithmetic=True)))
        if equation_source == 'critical_boundaries' else [])
    result = dict(mode='coupled_boundary_roots', variables=names,
                  equations=list(map(str, equations)), initial_box=initial,
                  certified_boxes=[], excluded_boxes=[], unresolved_boxes=[],
                  newton_checks=[], search_complete=False, subdivisions=0,
                  scope='Common zeros of all boundary equations simultaneously.')

    def stop(status, reason):
        result.update(status=status, reason=reason, search_complete=status == 'NO_ROOT')
        key = 'excluded_boxes' if status == 'NO_ROOT' else 'unresolved_boxes'
        result[key] = [dict(box=initial, reason=reason)]
        return result

    if equation_source == 'program_outputs':
        # Output zeros are a separate system, never common critical boundaries.
        result['equation_source'] = 'program_outputs'
        result['scope'] = 'Program output-zero equations on the recorded nominal path, separate from critical boundaries.'
        from CriticalOperationDetection.symbolic_expression import _graph_resolver
        try:
            expand = _graph_resolver(graph, symbols)
            equations = [expand(output) for output in graph['outputs']]
        except (ValueError, ArithmeticError, TypeError, NotImplementedError, RecursionError) as error:
            return stop('UNRESOLVED', 'Program output equations could not be enclosed: ' + str(error))
        result['equations'] = list(map(str, equations))
    else:
        result['equation_source'] = 'critical_boundaries'
        if not equations:
            return stop('NO_ROOT', 'No critical boundary equations were recorded; output zeros were not searched.')
    result['jacobian_shape'] = [len(equations), len(names)]
    result['system_type'] = ('square' if len(equations) == len(names) else
                             'underdetermined' if len(equations) < len(names) else 'overdetermined')
    # A constant nonzero linear combination is an exact inconsistency proof,
    # including dependent boundaries such as f2 = -2*f1 + 3.
    terms = sorted(set().union(*(eq.atoms(sp.Symbol, sp.Function) for eq in equations)), key=str)
    try:
        matrix, rhs = sp.linear_eq_to_matrix(equations, terms)
        for combination in matrix.T.nullspace():
            constant = sp.simplify((combination.T * rhs)[0])
            if constant.is_zero is False:
                return stop('NO_ROOT', 'The boundary equations are inconsistent: an exact linear combination gives a nonzero constant.')
    except (ValueError, NonlinearError):
        pass
    search = apply_vector_interval_newton(
        graph, input_domains, task='Coupled roots',
        equations=None if equation_source == 'program_outputs' else list(map(str, equations)),
        tolerance=tolerance, max_iterations=max_iterations,
        max_subdivisions=max_subdivisions, max_seconds=max_seconds,
        differentiation_method=differentiation_method)
    result.update(search)
    result['mode'] = 'coupled_boundary_roots'
    result['status'] = ('UNRESOLVED' if result['unresolved_boxes'] else
                        ('VERIFIED_PATCH' if len(equations) < len(names) else 'VERIFIED_ROOT')
                        if result['certified_boxes'] else 'NO_ROOT')
    result['reason'] = ('Some joint boxes remain unresolved; no root is certified there.'
                        if result['unresolved_boxes'] else
                        'Verified parameterized root patches of the complete system are enclosed.'
                        if result['certified_boxes'] and len(equations) < len(names) else
                        'Common roots of the complete boundary system are enclosed.'
                        if result['certified_boxes'] else 'No common root in the input domain.')
    return result
