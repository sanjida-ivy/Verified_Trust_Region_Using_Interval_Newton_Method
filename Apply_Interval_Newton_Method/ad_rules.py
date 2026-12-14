"""Interval primal values and local partials for the scalar expression graph."""
import sympy as sp
from fractions import Fraction
from ExecutionTracing.runtime import Interval, monotone_function, elementary, checkpoint, _outward_grid

ZERO = Interval.point(0)
ONE = Interval.point(1)


def rounded(value):
    return _outward_grid(value, digits=60)


def build_tape(expression, variable, box):
    from .interval_newton import evaluate, _branch_condition
    tape, indices = [], {}

    def visit(node):
        checkpoint('interval_ad.build')
        if node in indices:
            return indices[node]
        if isinstance(node, sp.Piecewise):
            for function, condition in node.args:
                decision = _branch_condition(condition, box if isinstance(box, dict) else variable,
                                             None if isinstance(box, dict) else box)
                if decision is None:
                    raise ValueError('An internal arithmetic branch can switch on X; restrict the interval before applying scalar Interval Newton.')
                if decision:
                    index = visit(function)
                    indices[node] = index
                    return index
            raise ValueError('No smooth arithmetic branch is defined on X.')
        children = [] if node.is_Symbol or not node.free_symbols else list(node.args)
        refs = [visit(child) for child in children]
        values = [tape[index][1] for index in refs]
        value = evaluate(node, box if isinstance(box, dict) else variable, None if isinstance(box, dict) else box)
        partials = []
        if refs:
            if node.func == sp.Add:
                partials = [ONE]*len(refs)
            elif node.func == sp.Mul:
                for i in range(len(refs)):
                    product = ONE
                    for j, other in enumerate(values):
                        if i != j:
                            product = rounded(product*other)
                    partials.append(product)
            elif node.func == sp.Pow:
                base, exponent = values
                if not node.args[1].free_symbols:
                    power = node.args[1]
                    if power == 0:
                        partial = ZERO
                    elif power.is_Integer:
                        partial = exponent*base.power(int(power)-1)
                    else:
                        if base.lo <= 0:
                            raise ValueError('Noninteger power derivative requires a positive base.')
                        partial = exponent*value/base
                    partials = [partial, ZERO]
                else:
                    if base.lo <= 0:
                        raise ValueError('Variable power derivative requires a positive base.')
                    partials = [exponent*value/base, value*monotone_function('log', base)]
            elif len(values) == 1:
                a = values[0]
                name = node.func.__name__
                if name == 'sin': partial = elementary('cos', a)
                elif name == 'cos': partial = -elementary('sin', a)
                elif name == 'tan': partial = ONE/elementary('cos', a).power(2)
                elif name == 'exp': partial = value
                elif name == 'log': partial = ONE/a
                elif name in ('asin', 'acos'):
                    radicand = ONE-a.power(2)
                    if radicand.lo <= 0:
                        raise ValueError('Inverse trig derivative requires arguments strictly inside (-1, 1).')
                    root = monotone_function('exp', Interval.point(Fraction(1, 2))*monotone_function('log', radicand))
                    partial = ONE/root if name == 'asin' else -ONE/root
                elif name == 'atan': partial = ONE/(ONE+a.power(2))
                elif name == 'sinh': partial = elementary('cosh', a)
                elif name == 'cosh': partial = elementary('sinh', a)
                elif name == 'tanh': partial = ONE/elementary('cosh', a).power(2)
                elif node.func == sp.Abs:
                    if a.contains_zero(): raise ValueError('Absolute value is not C1 across zero.')
                    partial = ONE if a.lo > 0 else -ONE
                elif node.func == sp.sign:
                    if a.contains_zero(): raise ValueError('Sign is discontinuous across zero.')
                    partial = ZERO
                else: raise ValueError(f'Unsupported AD primitive: {name}')
                partials = [partial]
            else:
                raise ValueError(f'Unsupported AD primitive: {node.func}')
        index = len(tape)
        indices[node] = index
        tape.append((node, value, refs, [rounded(partial) for partial in partials]))
        return index

    output = visit(expression)
    return tape, output
