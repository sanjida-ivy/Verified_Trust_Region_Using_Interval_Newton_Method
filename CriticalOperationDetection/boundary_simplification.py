"""Guarded zero-set reductions for every registered critical primitive.

Integer cells are symbolic families, never the cell at the nominal input.
Smooth domain-restricted formulas can remain when algebraic inversion is
unavailable; this is reported, rather than claiming global smoothness.
"""
import sympy as sp

MAX_BRANCHES = 128
MAX_STEPS = 64

# Explicit coverage contract: adding a registry entry requires a rule here.
SUPPORTED_OPERATIONS = frozenset((
    '/', '//', '%', 'sqrt', 'log', 'log10', 'abs', 'fabs', 'relu', 'min',
    'max', '**', 'pow', 'asin', 'acos', 'tan', 'floor', 'trunc', 'ceil',
    '<', '<=', '>', '>=', '==', '!='))


def domain_conditions(expression):
    """Real-domain conditions, including points lost by denominator clearing."""
    conditions = []
    for node in sp.preorder_traversal(expression):
        if node.func == sp.log:
            conditions.append(node.args[0] > 0)
        elif node.func in (sp.asin, sp.acos):
            conditions.extend((node.args[0] >= -1, node.args[0] <= 1))
        elif node.func == sp.tan:
            conditions.append(sp.Ne(sp.cos(node.args[0]), 0))
        elif node.is_Pow:
            base, exponent = node.args
            if exponent.is_integer is True:
                if exponent.is_negative is True:
                    conditions.append(sp.Ne(base, 0))
                elif exponent.is_nonnegative is not True:
                    conditions.append(sp.Or(exponent >= 0, sp.Ne(base, 0)))
            elif exponent == sp.Rational(1, 2):
                conditions.append(base >= 0)
            else:
                # This matches the runtime's real noninteger/variable powers.
                conditions.append(base > 0)
    return sp.And(*conditions)


def simplify_boundary(expression, *, guards=(), reserved=(), retain_infeasible=False):
    """Return a portable guarded expression whose zero set is unchanged.

    A value of 1 outside valid guards encodes 'no root', not an extension of
    the original function. Guards and original expressions remain metadata.
    retain_infeasible is a display-only mode: return every derivation in
    branches; its expression placeholder must not be used for root finding.
    """
    parameters, replacements, used, cells = [], {}, set(reserved), []
    guard = sp.And(domain_conditions(expression), *guards)

    def parameter(argument, rounding):
        index = 0
        while f'_cell{index}' in used:
            index += 1
        name = f'_cell{index}'
        used.add(name)
        symbol = sp.Symbol(name, integer=True)
        parameters.append(dict(name=name, domain='integers', exclude=[],
                               argument=sp.sstr(argument), rounding=rounding))
        return symbol

    def rewrite(node):
        if node in replacements:
            return replacements[node]
        if not node.args:
            return node
        args = tuple(rewrite(arg) for arg in node.args)
        value = node.func(*args)
        if node.func in (sp.floor, sp.ceiling):
            argument = args[0]
            cell = parameter(argument, 'floor' if node.func == sp.floor else 'ceil')
            condition = (sp.And(cell <= argument, argument < cell+1)
                         if node.func == sp.floor else
                         sp.And(cell-1 < argument, argument <= cell))
            cells.append(condition)
            value = cell
        elif node.func == sp.Mod:
            a, b = args
            quotient = a/b
            cell = parameter(quotient, 'floor')
            condition = sp.And(sp.Ne(b, 0), cell <= quotient, quotient < cell+1)
            cells.append(condition)
            value = a-b*cell
        elif node.func in (sp.Abs, sp.Min, sp.Max):
            value = value.rewrite(sp.Piecewise)
        elif node.func == sp.tan:
            value = sp.sin(args[0])/sp.cos(args[0])
        replacements[node] = value
        return value

    # Algebraic zero reductions before expansion avoid needless branch families.
    reduced = expression
    while reduced.func == sp.Abs or (reduced.is_Pow and reduced.exp.is_positive is True):
        reduced = reduced.args[0]
    rewritten = rewrite(reduced)
    # Rewrite domains using exactly the same integer cells as the expression.
    guard = rewrite(guard)
    guard = sp.And(guard, *cells)
    def branch_bound(node):
        if isinstance(node, sp.Piecewise):
            count = sum(branch_bound(function) for function, _ in node.args)
        else:
            count = 1
            for arg in node.args:
                count *= branch_bound(arg)
                if count > MAX_BRANCHES:
                    break
        if count > MAX_BRANCHES:
            raise ValueError(f'Boundary simplification exceeds {MAX_BRANCHES} guarded branches.')
        return count
    branch_bound(rewritten)
    branch_bound(guard)
    folded = (rewritten if retain_infeasible else
              sp.piecewise_fold(sp.Piecewise((rewritten, guard), (sp.nan, True))))
    initial = (((folded, guard),) if retain_infeasible else
               folded.args if isinstance(folded, sp.Piecewise) else ((folded, sp.true),))
    pending, results, prior = [], [], []
    for function, condition in initial:
        effective = sp.And(condition, sp.Not(sp.Or(*prior)))
        prior.append(condition)
        if function.has(sp.nan) or (effective == sp.false and not retain_infeasible):
            continue
        pending.append((function, effective, 0, sp.true))
    residual = set()
    while pending:
        if len(pending)+len(results) > MAX_BRANCHES:
            raise ValueError(f'Boundary simplification exceeds {MAX_BRANCHES} guarded branches.')
        function, condition, steps, selection = pending.pop(0)
        if function.has(sp.zoo, sp.oo, -sp.oo, sp.nan):
            continue
        numerator, denominator = sp.fraction(sp.together(function))
        condition = sp.And(condition, sp.Ne(denominator, 0))
        if not retain_infeasible and (condition == sp.false or numerator.is_nonzero is True):
            continue
        function = numerator
        if function.is_Pow and function.exp.is_positive is True:
            pending.append((function.base, condition, steps+1, selection))
            continue
        changed = False
        if steps < MAX_STEPS:
            candidates = [node for node in sp.preorder_traversal(function)
                          if node.func in (sp.log, sp.asin, sp.acos)
                          or (node.is_Pow and node.exp.is_Rational and not node.exp.is_Integer)]
            for node in candidates:
                dummy = sp.Dummy('boundary_value', real=True)
                replaced = function.xreplace({node: dummy})
                try:
                    polynomial = sp.Poly(replaced, dummy)
                except sp.PolynomialError:
                    continue
                if polynomial.degree() != 1:
                    continue
                scale, offset = polynomial.all_coeffs()
                target = -offset/scale
                valid = sp.And(condition, sp.Ne(scale, 0))
                if node.func == sp.log:
                    new = node.args[0]-sp.exp(target)
                elif node.func in (sp.asin, sp.acos):
                    lower, upper = ((-sp.pi/2, sp.pi/2) if node.func == sp.asin else (0, sp.pi))
                    valid = sp.And(valid, target >= lower, target <= upper)
                    new = node.args[0]-(sp.sin(target) if node.func == sp.asin else sp.cos(target))
                else:
                    base, exponent = node.args
                    p, q = int(exponent.p), int(exponent.q)
                    if abs(p)+q > 128:
                        continue
                    # The runtime uses the positive real branch (sqrt includes 0).
                    valid = sp.And(valid, target >= 0 if p > 0 else target > 0)
                    new = (base**p-target**q if p > 0 else 1-base**(-p)*target**q)
                pending.append((new, valid, steps+1, sp.And(selection, sp.Ne(scale, 0))))
                if scale.is_nonzero is not True:
                    pending.append((offset, sp.And(condition, sp.Eq(scale, 0)), steps+1,
                                    sp.And(selection, sp.Eq(scale, 0))))
                changed = True
                break
        if changed:
            continue
        for node in sp.preorder_traversal(function):
            if node.func in (sp.log, sp.asin, sp.acos) or (node.is_Pow and node.exp.is_integer is not True):
                residual.add(sp.sstr(node))
        results.append((function, condition, selection))
    if retain_infeasible:
        branches = []
        for function, condition, selection in results:
            infeasible = condition == sp.false or function.is_nonzero is True
            if not infeasible:
                for symbol in sorted(function.free_symbols, key=str):
                    if symbol.is_integer is True:
                        continue
                    try:
                        polynomial = sp.Poly(function, symbol)
                    except sp.PolynomialError:
                        continue
                    if polynomial.degree() == 1:
                        scale, offset = polynomial.all_coeffs()
                        if scale.is_nonzero is True:
                            infeasible = sp.simplify(condition.subs(symbol, -offset/scale)) == sp.false
                            break
            branches.append(dict(function=sp.sstr(function), condition=sp.sstr(condition),
                equation=f'{sp.sstr(function)} = 0',
                nominal_selection_condition=sp.sstr(selection),
                status='Infeasible' if infeasible else 'Candidate'))
        return dict(expression=sp.Integer(1), branches=branches,
                    display='; '.join(item['equation'] for item in branches),
                    parameters=parameters, residual=sorted(residual))
    # Coalesce identical equations, preserving the union of their valid guards.
    merged = {}
    for function, condition, _ in results:
        # Drop a guard only after proving that every zero of this equation
        # satisfies it. A constant nonzero linear coefficient gives a global
        # substitution proof, also for multivariate affine boundaries.
        for symbol in sorted(function.free_symbols, key=str):
            if symbol.is_integer is True:
                continue
            try:
                polynomial = sp.Poly(function, symbol)
            except sp.PolynomialError:
                continue
            if polynomial.degree() == 1:
                scale, offset = polynomial.all_coeffs()
                if scale.is_nonzero is True:
                    at_zero = sp.simplify(condition.subs(symbol, -offset/scale))
                    if at_zero == sp.true and len(results) == 1:
                        condition = sp.true
                    elif at_zero == sp.false:
                        condition = sp.false
                    break
        merged[function] = sp.Or(merged.get(function, sp.false), condition)
    branches = [dict(function=sp.sstr(function), condition=sp.sstr(condition),
                     equation=f'{sp.sstr(function)} = 0')
                for function, condition in merged.items() if condition != sp.false]
    if not branches:
        result, display = sp.Integer(1), 'No solution (boundary expression is nonzero on its domain)'
    else:
        pairs = [(function, condition) for function, condition in merged.items() if condition != sp.false]
        result = sp.Piecewise(*pairs, (1, True))
        display = '; '.join(item['equation'] + (f" when {item['condition']}" if item['condition'] != 'True' else '')
                            for item in branches)
    return dict(expression=result, branches=branches, display=display,
                parameters=parameters, residual=sorted(residual))
