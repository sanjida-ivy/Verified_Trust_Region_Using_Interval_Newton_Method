"""Graph execution and detection actions, with an optional verification backend."""
from ExecutionTracing import get_recorded_execution
from CriticalOperationDetection import identify_critical_operations
from fractions import Fraction
from pprint import pformat

from Find_Non_Differentiable_Points.boundary_points import find_boundary_points
VERIFICATION_AVAILABLE = True


def get_execution_path(source, nominal_inputs, entry_point=None, *, graph):
    if graph.get('representation') == 'static_program':
        from PythonToComputationGraph import build_graph
        from ExecutionTracing.program_overlay import build_program_overlay
        if source != graph['source'] or entry_point != graph['entry_point']:
            raise ValueError('Source does not match the program graph. Rebuild it first.')
        nominal_graph = build_graph(source, nominal_inputs, entry_point, hard_timeout=True)
        return dict(execution_path=nominal_graph['execution_path'],
                    execution_trace=nominal_graph['execution_trace'],
                    execution_overlay=build_program_overlay(graph, nominal_graph),
                    nominal_graph=nominal_graph)
    if (source != graph['source'] or dict(nominal_inputs) != graph['nominal_inputs']
            or entry_point != graph['entry_point']):
        raise ValueError('Inputs do not match the existing graph. Rebuild it first.')
    execution = get_recorded_execution(graph)
    print('Execute Nominal Path — recorded execution:', flush=True)
    print(pformat(execution, sort_dicts=False), flush=True)
    return execution


def find_critical_operations(graph, execution_trace):
    records = identify_critical_operations(graph, execution_trace)
    print(f'Identify Critical Operations — {len(records)} records:', flush=True)
    print(pformat(list(records), sort_dicts=False), flush=True)
    return records


def validate_domains(nominal, domains):
    if domains is None or set(domains) != set(nominal):
        raise ValueError('Provide a finite domain interval D for every input.')
    for name, value in nominal.items():
        bounds = domains[name]
        if not isinstance(bounds, (tuple, list)) or len(bounds) != 2:
            raise ValueError(f'D[{name}] must contain a lower and upper domain bound.')
        lower, upper = (Fraction(bound) for bound in bounds)
        if not lower <= Fraction(value) <= upper:
            raise ValueError(f'Require D[{name}].lower <= m[{name}] <= D[{name}].upper.')


def prepare_trust_region(critical_operations, *, nominal_graph, input_domains,
                         differentiation_method='Forward Mode AD'):
    """Prepare boundary data for candidate construction and plotting."""
    points, plot = find_boundary_points(critical_operations, input_domains,
                                      nominal_graph=nominal_graph, include_plot_data=True)
    print('Boundary points:', flush=True)
    for name, values in points.items():
        print(f'{name}: {values}', flush=True)
    return {'boundary_points': points, 'boundary_plot': plot,
            'operation_regions': [], 'differentiation_method': differentiation_method,
            'certified': False}


def prepare_operation_regions(*args, **kwargs):
    result = prepare_trust_region(*args, **kwargs)
    return {'operation_regions': result.get('operation_regions', []),
            'differentiation_method': result.get('differentiation_method', 'Forward Mode AD')}
