"""Solve recorded boundary equations without executing their source text."""
import sympy as sp
from CriticalOperationDetection.symbolic_expression import _expression, _graph_resolver


def find_boundary_points(critical_operations, input_domains, nominal_graph=None, *,
                         include_plot_data=False):
    """Collect boundary roots by input variable within D.

    For each input, hold the other inputs at their nominal values. Intermediate
    expressions are expanded before substitution.
    """
    symbols = {name: sp.Symbol(name, real=True) for name in input_domains}
    expand = _graph_resolver(nominal_graph, symbols) if nominal_graph is not None else None
    nominal_values = {
        symbols[node['label']]: sp.Rational(str(node['value']))
        for node in (nominal_graph or {}).get('nodes', ())
        if node['kind'] == 'input' and node['label'] in symbols
    }
    domains = {}
    for name, (lower, upper) in input_domains.items():
        lower, upper = sp.Rational(str(lower)), sp.Rational(str(upper))
        if lower > upper:
            raise ValueError(f'D[{name}] lower bound exceeds its upper bound.')
        domains[name] = sp.Interval(lower, upper)

    points = {name: sp.S.EmptySet for name in symbols}
    unresolved = set()
    for record in critical_operations:
        boundaries = record.get('b_i', ())
        if isinstance(boundaries, str):
            boundaries = (boundaries,)
        metadata = record.get('boundaries', ())
        for index, boundary in enumerate(boundaries):
            affected = set(symbols)
            try:
                expression = (expand(metadata[index]['expression'])
                              if expand is not None and index < len(metadata)
                              else _expression(boundary, symbols))
                variables = expression.free_symbols
                affected = {str(variable) for variable in variables} or set(symbols)
                if not variables:
                    if expression == 0:
                        for name in points:
                            points[name] = domains[name]
                else:
                    for variable in variables:
                        name = str(variable)
                        substitutions = {other: value for other, value in nominal_values.items()
                                         if other != variable}
                        equation = expression.subs(substitutions)
                        if equation.free_symbols - {variable}:
                            unresolved.add(name)
                            continue
                        roots = sp.solveset(equation, variable, domain=domains[name])
                        if roots.has(sp.ConditionSet):
                            unresolved.add(name)
                        else:
                            points[name] = sp.Union(points[name], roots)
            except (ValueError, TypeError, SyntaxError, NotImplementedError, ZeroDivisionError, KeyError):
                unresolved.update(affected)

    def decimal_points(roots):
        if isinstance(roots, sp.FiniteSet):
            values = sorted(roots, key=lambda value: value.evalf(17))
            return '{' + ', '.join(format(float(value.evalf(17)), '.12g')
                                   for value in values) + '}'
        return str(roots.evalf(12))

    labels = {name: (f'{decimal_points(roots)} (unresolved boundaries remain)'
                   if name in unresolved else decimal_points(roots))
            for name, roots in points.items()}
    if not include_plot_data:
        return labels
    plot_data = {
        name: {'points': sorted(float(value.evalf(17)) for value in roots)
               if isinstance(roots, sp.FiniteSet) else [],
               'unresolved': name in unresolved,
               'continuous': roots != sp.S.EmptySet and not isinstance(roots, sp.FiniteSet)}
        for name, roots in points.items()
    }
    return labels, plot_data
