"""Canonical graph operations for scalar selectors and activations."""
import ast

CALL_OPERATIONS = {
    'abs': 'abs',
    'min': 'min',
    'max': 'max',
    'relu': 'relu',
    'ReLU': 'relu',
}


def identify_scalar_operation(call):
    """Recognize direct scalar calls; attributes require library semantics."""
    if isinstance(call.func, ast.Name):
        return CALL_OPERATIONS.get(call.func.id)
    return None


def evaluate_scalar_operation(operation, values):
    """Evaluate a supported operation without discarding any operand."""
    if operation == 'fabs':
        if len(values) != 1:
            raise ValueError('fabs requires exactly one scalar argument.')
        return abs(values[0])
    if operation in ('abs', 'relu'):
        if len(values) != 1:
            raise ValueError(f'{operation} requires exactly one scalar argument.')
        return abs(values[0]) if operation == 'abs' else max(0, values[0])
    if len(values) < 2:
        raise ValueError(f'{operation} requires at least two scalar arguments.')
    return min(values) if operation == 'min' else max(values)
