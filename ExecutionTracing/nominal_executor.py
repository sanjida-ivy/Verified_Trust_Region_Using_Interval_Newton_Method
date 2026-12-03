"""Execute the supported scalar Python subset at nominal inputs.

Uses the controlled interpreter: uploaded files are never imported or exec'd.
The result contains the internal graph and a chronological execution_trace.
"""
import ast
from pathlib import Path
import tokenize


def execute_with_nominal_inputs(source, nominal_inputs, entry_point=None, max_steps=10000, max_nodes=2000):
    """Build a nominal executed-path DAG. None entry_point selects a script.

    Integral nominal values are accepted as range bounds. Imported math and
    supported scalar operations are evaluated; arbitrary Python is rejected.
    """
    if max_steps < 1 or max_nodes < 1:
        raise ValueError('Budgets must be positive.')
    from PythonToComputationGraph.graph_builder import (
        ComputationGraphBuilder, GraphConstructionError,
        _FunctionReturn, _LoopBreak, _LoopContinue,
    )
    if len(source)>1000000:
        raise GraphConstructionError('Source exceeds resource limit (1000000 characters).')
    tree = ast.parse(source)
    builder = ComputationGraphBuilder(source, max_steps, max_nodes)
    for name, numeric_value in nominal_inputs.items():
        builder.variable_nodes[name] = builder.create_graph_node('input', name, numeric_value)
    outputs = []
    try:
        if entry_point is None:
            builder.execute_statements(tree.body, nominal_inputs, set())
            consumed_nodes = {edge['source'] for edge in builder.edges if edge['kind'] == 'data'}
            for name, dependency in list(builder.variable_nodes.items()):
                if dependency in consumed_nodes:
                    continue
                outputs.append(builder.create_graph_node('output', name, builder.get_node_value(dependency), (dependency,)))
        else:
            definitions = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == entry_point]
            if len(definitions) != 1:
                raise GraphConstructionError('Select one unambiguous function.')
            function = definitions[0]
            if function.decorator_list or function.args.vararg or function.args.kwarg:
                raise GraphConstructionError('Decorators and variadic functions are unsupported.')
            expected = {a.arg for a in function.args.posonlyargs + function.args.args + function.args.kwonlyargs}
            if expected != set(nominal_inputs):
                raise GraphConstructionError('Provide nominal values for every function parameter.')
            for node in tree.body:
                if isinstance(node, (ast.Import, ast.ImportFrom)):
                    builder.register_math_import(node)
            builder.execute_statements(function.body)
            raise GraphConstructionError('Function must return a scalar value or a nonempty flat tuple of scalars.')
    except _FunctionReturn as result:
        if entry_point is None:
            raise GraphConstructionError('Return outside a function.')
        outputs = result.nodes
    except (_LoopBreak, _LoopContinue):
        raise GraphConstructionError('Break or continue outside a loop.') from None
    except (ArithmeticError, TypeError) as error:
        raise GraphConstructionError(f'Nominal evaluation failed: {error}') from error
    except ValueError as error:
        if getattr(error, 'failed_operation', None):
            error.failed_operation['partial_graph'] = {
                'source': source, 'entry_point': entry_point,
                'nodes': builder.nodes, 'edges': builder.edges, 'outputs': [],
                'execution_trace': builder.recorder.snapshot(),
            }
        if isinstance(error, GraphConstructionError):
            raise
        raise GraphConstructionError(f'Nominal evaluation failed: {error}') from error
    from PythonToComputationGraph.internal_graphs import with_operation_internals
    return with_operation_internals({
        'representation': 'internal_nominal_trace',
        'source': source,
        'nodes': builder.nodes,
        'edges': builder.edges,
        'outputs': outputs,
        'execution_path': builder.execution_path,
        'execution_trace': builder.recorder.snapshot(),
        'execution_steps': builder.steps,
        'nominal_inputs': dict(nominal_inputs),
        'entry_point': entry_point,
        'scope': 'Nominal real-arithmetic scalar path; not a safety certificate.',
        'arithmetic': 'Exact binary-rational inputs/literals and rigorous interval elementary functions',
    })


def execute_python_file(path, nominal_inputs, entry_point=None, **budgets):
    """Read a Python file using its encoding declaration and trace it."""
    with tokenize.open(Path(path)) as source_file:
        source = source_file.read()
    return execute_with_nominal_inputs(source, nominal_inputs, entry_point, **budgets)


def get_recorded_execution(graph):
    """Read the existing execution path and trace without executing again."""
    from .execution_overlay import build_execution_overlay
    trace = graph['execution_trace']
    return {'execution_path': graph['execution_path'],
            'execution_trace': trace,
            'execution_overlay': build_execution_overlay(graph, trace)}
