"""Select symbolic differentiation or a genuine interval AD accumulation."""
import sympy as sp

METHODS = ('Forward Mode AD', 'Reverse Mode AD', 'Symbolic Differentiation')


def prepare_derivative(expression, variable, method):
    if method not in METHODS:
        raise ValueError(f'Unsupported derivative method: {method}')
    # Differentiating Min/Max directly introduces Heaviside terms. Retain
    # explicit guards so all backends establish a smooth selection on X.
    original = expression
    expression = expression.replace(
        lambda node: node.func in (sp.Min, sp.Max),
        lambda node: node.rewrite(sp.Piecewise))
    if method == 'Symbolic Differentiation':
        from .interval_newton import evaluate
        derivative = sp.diff(expression, variable)
        def slope_at(box):
            if original != expression:
                evaluate(original, variable, box)
            return evaluate(derivative, variable, box)
        return str(derivative), slope_at
    if method == 'Forward Mode AD':
        from .forward_ad import derivative_interval
    else:
        from .reverse_ad import derivative_interval
    def slope_at(box):
        from .interval_newton import evaluate
        if original != expression:
            evaluate(original, variable, box)
        return derivative_interval(expression, variable, box)
    return f'd/d{variable} [{method}]', slope_at
