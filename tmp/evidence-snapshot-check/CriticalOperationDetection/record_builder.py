"""Instantiate symbolic critical records without evaluating interval conditions."""
import ast
import re
from itertools import combinations


def readable_expression(expression, nodes):
    """Replace internal node references with their runtime expression labels.

    Assignment names stay readable; occurrence-specific node references remain
    in the boundary metadata so repeated assignments are not conflated.
    """
    class References(ast.NodeTransformer):
        def visit_Name(self, node):
            reference = nodes.get(node.id)
            if reference is None:
                return node
            if reference['kind'] in ('input', 'assignment'):
                return ast.Name(id=reference['label'], ctx=ast.Load())
            source = reference.get('expression')
            if source is None:
                source = repr(reference['value'])
            # Do not revisit source names: they can resemble internal node IDs.
            return ast.parse(source, mode='eval').body

    try:
        tree = References().visit(ast.parse(expression, mode='eval'))
        return ast.unparse(tree)
    except SyntaxError:
        # Integer-indexed boundary families carry explanatory mathematical text.
        return expression


def _at(expression, point):
    """Symbolic evaluation on a box X or at the nominal point m."""
    if expression.isidentifier():
        return f'{expression}({point})'
    return f'({expression})({point})'


def instantiate_record(operation, rule, node, operands, boundaries, nodes):
    """Return the four-part C_i and named fields for one executed occurrence."""
    functions = [readable_expression(boundary['expression'], nodes)
                 for boundary in boundaries]
    arguments = [readable_expression(operand, nodes) for operand in operands]
    replacements = {
        f'{name}({point})': _at(argument, point)
        for name, argument in zip(('a', 'b'), arguments)
        for point in ('X', 'm')
    }
    # Replace complete template terms atomically, so an input named a or b
    # cannot be accidentally substituted twice.
    condition = re.sub(r'\b[ab]\([Xm]\)',
                       lambda match: replacements.get(match[0], match[0]),
                       rule.valid_condition)
    if operation in ('min', 'max') and len(arguments) > 2:
        condition = ' and '.join(
            f'0 not in ({_at(a, "X")} - {_at(b, "X")})'
            for a, b in combinations(arguments, 2)
        )
    if operation == 'log' and len(arguments) == 2:
        base = _at(arguments[1], 'X')
        condition += f' and inf({base}) > 0 and 0 not in ({base} - 1)'
    expression = node.get('expression') or operation
    try:
        expression = ast.unparse(ast.parse(expression, mode='eval'))
    except SyntaxError:
        pass
    boundary_function = functions[0] if len(functions) == 1 else tuple(functions)
    return {
        'operation_expression': expression,
        'b_i': boundary_function,
        'V_i': condition,
        'C_i': (expression, rule.operation_type, boundary_function, condition),
    }


def instantiate_truth_record(node_id, nodes):
    expression = readable_expression(node_id, nodes)
    condition = f'sgn({_at(expression, "X")}) = sgn({_at(expression, "m")})'
    return {
        'operation_expression': f'bool({expression})',
        'b_i': expression, 'V_i': condition,
        'C_i': (f'bool({expression})', 'Branch', expression, condition),
    }
