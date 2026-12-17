"""Attach portable input-space equations to the detected boundary records."""
import ast

import sympy as sp

from .symbolic_expression import _expression, _graph_resolver
from .boundary_simplification import simplify_boundary, SUPPORTED_OPERATIONS
from .critical_registry import CRITICAL_OPERATIONS
from .branch_expansion import expand_boundary_combinations


def arithmetic_zero_boundary(expression):
    """Collapse branches only when they have the same zero equation."""
    expression = sp.piecewise_fold(expression)
    if not isinstance(expression, sp.Piecewise):
        return expression, []
    branches, zero_functions, prior = [], [], []
    for function, condition in expression.args:
        guard = sp.And(condition, sp.Not(sp.Or(*prior)))
        branches.append({'function': sp.sstr(function), 'condition': sp.sstr(guard),
                         'equation': f'{sp.sstr(function)} = 0'})
        prior.append(condition)
        coefficient, remainder = sp.factor_terms(function).as_coeff_Mul()
        zero_functions.append(remainder if coefficient.is_nonzero else function)
    # Multiplying an equation by a nonzero numerical constant preserves its
    # roots. Never discard guards when the branch zero sets differ.
    if expression.args[-1][1] == sp.true and all(item == zero_functions[0] for item in zero_functions):
        return zero_functions[0], branches
    return expression, branches


def _dependency_domains(boundary, graph, expand):
    """Retain executed operand domains even when SymPy cancels an operation."""
    nodes = {node['id']: node for node in graph['nodes']}
    incoming = {}
    for edge in graph['edges']:
        if edge['kind'] == 'data':
            incoming.setdefault(edge['target'], []).append((edge['operand'], edge['source']))
    seen, conditions = set(), []

    def visit(reference):
        if reference in seen or reference not in nodes:
            return
        seen.add(reference)
        node = nodes[reference]
        operands = node.get('operands')
        if operands is None:
            operands = [source for _, source in sorted(incoming.get(reference, []))]
        for operand in operands:
            visit(operand)
        if node['kind'] not in ('operation', 'comparison'):
            return
        operation = node.get('operation', node['label'])
        if operation not in ('/', '//', '%', 'sqrt', 'log', 'log10', 'tan',
                             'asin', 'acos', '**', 'pow'):
            return
        arguments = [expand(operand) for operand in operands]
        if operation in ('/', '//', '%'):
            conditions.append(sp.Ne(arguments[1], 0))
        elif operation == 'sqrt':
            conditions.append(arguments[0] >= 0)
        elif operation in ('log', 'log10'):
            conditions.append(arguments[0] > 0)
            if len(arguments) == 2:
                conditions.extend((arguments[1] > 0, sp.Ne(arguments[1], 1)))
        elif operation == 'tan':
            conditions.append(sp.Ne(sp.cos(arguments[0]), 0))
        elif operation in ('asin', 'acos'):
            conditions.extend((arguments[0] >= -1, arguments[0] <= 1))
        elif arguments[1].is_integer is not True:
            conditions.append(arguments[0] > 0)
        elif arguments[1].is_negative is True:
            conditions.append(sp.Ne(arguments[0], 0))
        elif arguments[1].is_nonnegative is not True:
            conditions.append(sp.Or(arguments[1] >= 0, sp.Ne(arguments[0], 0)))

    for reference in boundary.get('operand_node_ids', []):
        visit(reference)
    return conditions


def resolve_record_boundaries(records, graph):
    if set(CRITICAL_OPERATIONS) - SUPPORTED_OPERATIONS:
        raise ValueError('Critical registry contains operations without boundary simplification rules.')
    symbols = {node['label']: sp.Symbol(node['label'], real=True)
               for node in graph['nodes'] if node['kind'] == 'input'}
    expand = _graph_resolver(graph, symbols)
    internal_expand = _graph_resolver(graph, symbols, internal_arithmetic=True)
    for record in records:
        functions, equations, variables = [], [], set()
        for boundary in record['boundaries']:
            boundary.update(boundary_function=None, boundary_equation=None,
                            variables=[], parameters=[], resolution_status='UNRESOLVED',
                            resolution_reason='')
            try:
                # Integer families are explicit equations, but require enumeration
                # before they can be sent to the scalar Interval Newton solver.
                family = 'k is any' in boundary.get('note', '')
                resolver = expand
                arithmetic_resolver = internal_expand
                if family:
                    if 'k' in symbols:
                        raise ValueError('Boundary parameter k conflicts with input k.')
                    resolver = _graph_resolver(graph, {**symbols, 'k': sp.Symbol('k', integer=True)})
                    arithmetic_resolver = _graph_resolver(graph, {**symbols, 'k': sp.Symbol('k', integer=True)},
                                                          internal_arithmetic=True)
                original = resolver(boundary['expression'])
                boundary['original_boundary_function'] = sp.sstr(original)
                boundary['original_boundary_equation'] = f"{sp.sstr(original)} {boundary['relation']}"
                try:
                    combinations = expand_boundary_combinations(boundary, graph, symbols)
                    boundary['all_branch_combinations'] = combinations
                    boundary['branch_expansion_status'] = 'COMPLETE'
                    boundary['nominal_selection_status'] = ('COMPLETE'
                        if any(branch.get('on_nominal_path') is True for branch in combinations)
                        and all(branch.get('on_nominal_path') is not None for branch in combinations)
                        else 'UNRESOLVED')
                except (ValueError, SyntaxError, KeyError, TypeError, ArithmeticError,
                        NotImplementedError, RecursionError) as error:
                    combinations = []
                    boundary['all_branch_combinations'] = []
                    boundary['branch_expansion_status'] = 'UNRESOLVED'
                    boundary['branch_expansion_reason'] = str(error)
                simplified = simplify_boundary(original, reserved=symbols,
                    guards=_dependency_domains(boundary, graph, resolver))
                branches = []
                if original.func == sp.Abs:
                    # Preserve the detailed abs recipe derivation for existing
                    # consumers, after the general reducer checks its limits.
                    _, branches = arithmetic_zero_boundary(arithmetic_resolver(boundary['expression']))
                expression = simplified['expression']
                boundary['boundary_display'] = simplified['display']
                boundary['solver_branches'] = simplified['branches']
                boundary['simplified_branches'] = combinations
                boundary['remaining_domain_operations'] = simplified['residual']
                boundary['simplification_status'] = ('DOMAIN_GUARDED' if simplified['residual'] else 'SIMPLIFIED')
                branches = branches or simplified['branches']
                if branches:
                    boundary['arithmetic_branches'] = branches
                    boundary['boundary_derivation'] = 'Derived from the internal arithmetic branches; guards are retained unless all branch zero equations coincide.'
                boundary['original_boundary_function'] = sp.sstr(original)
                boundary['original_boundary_equation'] = f"{sp.sstr(original)} {boundary['relation']}"
                source = sp.sstr(expression)
                arithmetic_source = sp.sstr(expression)
                # Only emit expressions supported by the portable parser.
                ast.parse(source, mode='eval')
                parameter_symbols = {item['name']: sp.Symbol(item['name'], integer=True)
                                     for item in simplified['parameters']}
                bindings = {**symbols, **parameter_symbols,
                            **({'k': sp.Symbol('k', integer=True)} if family else {})}
                _expression(source, bindings)
                _expression(arithmetic_source, bindings)
                if expression.has(sp.zoo, sp.oo, -sp.oo, sp.nan):
                    raise ValueError('Boundary expression is not finite.')
                names = sorted(str(symbol) for symbol in original.free_symbols
                               if str(symbol) in symbols)
                boundary.update(boundary_function=source,
                                boundary_equation=f"{source} {boundary['relation']}",
                                arithmetic_boundary_function=arithmetic_source,
                                arithmetic_boundary_equation=f"{arithmetic_source} {boundary['relation']}",
                                variables=names,
                                resolution_status='PARAMETERIZED' if family or parameter_symbols else 'RESOLVED')
                if family:
                    boundary['parameters'] = [{'name': 'k', 'domain': 'integers',
                        'exclude': [0] if 'nonzero integer' in boundary.get('note', '') else []}]
                    k = sp.Symbol('k', integer=True)
                    coefficient = sp.expand(original).coeff(k)
                    if coefficient != 0:
                        boundary['parameters'][0].update(
                            argument=sp.sstr(-original.subs(k, 0)/coefficient),
                            rounding='integer_values')
                    boundary['resolution_reason'] = 'Enumerate the integer boundary family within D before scalar root finding.'
                boundary['parameters'].extend(simplified['parameters'])
                boundary['parameters'] = [parameter for parameter in boundary['parameters']
                    if sp.Symbol(parameter['name'], integer=True) in expression.free_symbols]
                if not boundary['parameters']:
                    boundary['resolution_status'] = 'RESOLVED'
                    boundary['resolution_reason'] = ''
                if parameter_symbols:
                    if boundary['parameters']:
                        boundary['resolution_reason'] = 'Enumerate guarded integer cells within D before Interval Newton; never freeze the nominal cell.'
                if boundary['parameters'] and expression != 1:
                    boundary['boundary_display'] += ' (' + ', '.join(
                        parameter['name']+' integer' for parameter in boundary['parameters']) + ')'
                if simplified['residual']:
                    boundary['boundary_display'] += ' [domain-restricted equation]'
                boundary['solver_boundary_display'] = boundary['boundary_display']
                if combinations:
                    boundary['boundary_display'] = '; '.join(
                        branch['equation']+' when '+branch['condition']
                        for branch in combinations)
                functions.append(source)
                equations.append(boundary['boundary_equation'])
                variables.update(names)
            except (ValueError, SyntaxError, KeyError, TypeError, ArithmeticError,
                    NotImplementedError, RecursionError) as error:
                boundary['resolution_reason'] = str(error)
        # Lists preserve multiple boundary equations without inventing extra records.
        record['boundary_functions'] = functions
        record['boundary_equations'] = equations
        record['variables'] = sorted(variables)
        statuses = {boundary['resolution_status'] for boundary in record['boundaries']}
        record['boundary_resolution_status'] = ('UNRESOLVED' if 'UNRESOLVED' in statuses else
                                                 'PARAMETERIZED' if 'PARAMETERIZED' in statuses else 'RESOLVED')
