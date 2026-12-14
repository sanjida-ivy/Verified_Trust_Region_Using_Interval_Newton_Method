"""Cover a scalar domain with certified root searches and explicit unknowns."""
from collections import deque
from fractions import Fraction
import time

import sympy as sp
from ExecutionTracing.analysis_limits import ANALYSIS_SECONDS, MAX_SUBDIVISIONS, MAX_NEWTON_ITERATIONS

from ExecutionTracing.runtime import Interval, RuntimeLimits, runtime_budget, checkpoint, BudgetExceeded
from .interval_newton import evaluate, interval_newton, interval_text


def isolate_boundary_roots(expression, variable, bounds, tolerance=1e-8,
                           max_iterations=MAX_NEWTON_ITERATIONS, max_subdivisions=MAX_SUBDIVISIONS, *, max_seconds=ANALYSIS_SECONDS, differentiation_method='Symbolic Differentiation'):
    """Search all of D without treating intermediate Newton failures as final.

    Closed children retain roots at split points. Every terminal box is either
    excluded, covered by a unique-root certificate, or returned as unresolved.
    """
    tolerance = Fraction(str(tolerance))
    if tolerance <= 0 or type(max_iterations) is not int or max_iterations < 1:
        raise ValueError('Tolerance and maximum iterations must be positive.')
    if type(max_subdivisions) is not int or max_subdivisions < 0:
        raise ValueError('Maximum subdivisions must be a nonnegative integer.')
    if expression.free_symbols - {variable}:
        raise ValueError('Fix all other inputs at their nominal values first.')
    original = expression
    numerator, denominator = sp.fraction(sp.together(expression))
    # f = n/d has exactly the zeros of n wherever d is nonzero. Searching
    # n avoids endlessly subdividing at a pole of f. Definedness is checked
    # independently on every proposed root enclosure below; poles themselves
    # are not roots, nor does this transform certify the program's domain.
    transformed = denominator.has(variable)
    if transformed:
        expression = numerator
    from .derivatives import prepare_derivative
    derivative_label, slope_at = prepare_derivative(expression, variable, differentiation_method)
    limits = RuntimeLimits(seconds=max_seconds)
    started = time.monotonic()
    effective_seconds = limits.seconds
    domain = Interval(*(Fraction(str(value)) for value in bounds))
    pending = deque([domain])
    roots, unresolved, checks, excluded = [], [], [], []
    subdivisions = 0
    active = None

    def describe(box, reason, stop_reason=None):
        item = {'interval': interval_text(box), 'exact_bounds': [str(box.lo), str(box.hi)],
                'reason': reason}
        if stop_reason:
            item['stop_reason'] = stop_reason
        return item

    def save_root(check):
        candidate = dict(check, check_ids=[check['check_id']])
        for index, previous in enumerate(roots):
            left = Interval(*map(Fraction, previous['exact_bounds']))
            right = Interval(*map(Fraction, candidate['exact_bounds']))
            intersection = left.intersect(right)
            if intersection is None:
                continue
            hull = Interval(min(left.lo, right.lo), max(left.hi, right.hi))
            # Overlap alone does not establish that two certificates refer to
            # the same root. Prove uniqueness across both enclosures first.
            try:
                evaluate(expression, variable, hull)
                if transformed:
                    evaluate(original, variable, hull)
                    if evaluate(denominator, variable, hull, allow_branch_hull=True).contains_zero():
                        continue
                if slope_at(hull).contains_zero():
                    continue
            except BudgetExceeded:
                # Keep the newly proved root even if deduplication runs out
                # of time. The caller will preserve the remaining queue.
                roots.append(candidate)
                unresolved.append(describe(hull, 'Time limit prevented proving whether overlapping root certificates refer to the same root.', 'TIME_LIMIT'))
                return
            except (ValueError, ArithmeticError, TypeError, NotImplementedError, RecursionError):
                continue
            merged = dict(previous, interval=interval_text(intersection),
                          exact_bounds=[str(intersection.lo), str(intersection.hi)],
                          tolerance_reached=intersection.width <= tolerance,
                          check_ids=previous['check_ids']+candidate['check_ids'])
            roots[index] = merged
            return
        roots.append(candidate)

    def split_or_retain(box, reason):
        nonlocal subdivisions
        if subdivisions < max_subdivisions and box.width > tolerance:
            subdivisions += 1
            pending.extend((Interval(box.lo, box.mid), Interval(box.mid, box.hi)))
            return 'SUBDIVIDED'
        cause = 'SUBDIVISION_LIMIT' if subdivisions >= max_subdivisions else 'WIDTH_LIMIT'
        explanation = 'Maximum subdivisions reached.' if cause == 'SUBDIVISION_LIMIT' else 'Minimum search width reached without a root certificate.'
        unresolved.append(describe(box, reason + ' ' + explanation, cause))
        return 'UNRESOLVED'

    try:
        with runtime_budget(limits) as budget:
            effective_seconds = budget.limits.seconds
            while pending:
                active = pending.popleft()
                checkpoint('newton.isolation', pending=len(pending), subdivisions=subdivisions)
                if expression == 0:
                    unresolved.append(describe(active, 'The boundary vanishes identically; its roots are not isolated.', 'NON_ISOLATED'))
                    active = None
                    continue
                try:
                    # Value exclusion does not require smoothness. A hull of
                    # possible arithmetic branches may already prove no zero.
                    value = evaluate(expression, variable, active, allow_branch_hull=True)
                    if not value.contains_zero():
                        excluded.append(describe(active, 'Interval evaluation excludes zero.'))
                        active = None
                        continue
                except BudgetExceeded:
                    raise
                except (ValueError, ArithmeticError, TypeError, NotImplementedError, RecursionError):
                    # A branch switch or domain restriction can become decidable
                    # after subdivision; preserve these boxes until then.
                    pass
                check = interval_newton(expression, variable, (active.lo, active.hi),
                                        tolerance, max_iterations, differentiation_method=differentiation_method)
                check.update(check_id=len(checks), disposition='PENDING')
                if transformed:
                    check.update(source_function=str(original),
                                 denominator_condition=f'{denominator} != 0',
                                 root_equation=str(expression) + ' = 0')
                checks.append(check)
                if not check['root_verified']:
                    checkpoint('newton.isolation_result')
                if check['status'] == 'NO_ROOT':
                    excluded.append(describe(active, check['reason']))
                    check['disposition'] = 'NO_ROOT'
                elif check['root_verified']:
                    defined = True
                    reason = ''
                    if transformed:
                        root_box = Interval(*map(Fraction, check['exact_bounds']))
                        try:
                            if evaluate(denominator, variable, root_box, allow_branch_hull=True).contains_zero():
                                raise ValueError('The numerator root may coincide with a denominator zero.')
                            evaluate(original, variable, root_box)
                            check['denominator_nonzero_verified'] = True
                        except BudgetExceeded:
                            check.update(root_verified=False, unique=False, status='UNRESOLVED',
                                         reason='Time limit prevented checking the original expression at a numerator root.')
                            raise
                        except (ValueError, ArithmeticError, TypeError, NotImplementedError, RecursionError) as error:
                            defined, reason = False, str(error)
                    if defined:
                        save_root(check)
                        check['disposition'] = 'ROOT'
                    else:
                        # A numerator certificate alone is not a root
                        # certificate for the original rational expression.
                        check.update(root_verified=False, unique=False, status='UNRESOLVED', reason=reason)
                        check['disposition'] = split_or_retain(root_box, reason)
                else:
                    # Every successful Newton intersection retains every root
                    # from its parent; only that contracted interval needs work.
                    search_box = (Interval(*map(Fraction, check['exact_bounds']))
                                  if check['history'] and check['exact_bounds'] else active)
                    check['disposition'] = split_or_retain(search_box, check['reason'])
                active = None
                checkpoint('newton.isolation_complete')
    except BudgetExceeded as error:
        if active is not None:
            unresolved.append(describe(active, f'Root search time limit reached: {error}', 'TIME_LIMIT'))
        unresolved.extend(describe(box, 'Root search time limit reached before this interval was processed.', 'TIME_LIMIT')
                          for box in pending)
        for check in checks:
            if check['disposition'] == 'PENDING':
                check['disposition'] = 'UNRESOLVED'

    roots.sort(key=lambda item: Fraction(item['exact_bounds'][0]))
    unresolved.sort(key=lambda item: Fraction(item['exact_bounds'][0]))
    complete = not unresolved
    stop_reasons = sorted({item.get('stop_reason', 'UNRESOLVED') for item in unresolved})
    descriptions = {'TIME_LIMIT': 'Time limit reached', 'SUBDIVISION_LIMIT': 'Subdivision limit reached',
                    'WIDTH_LIMIT': 'Minimum width reached without certification',
                    'NON_ISOLATED': 'Boundary has non-isolated roots', 'UNRESOLVED': 'Unresolved analysis'}
    return {'function': str(original), 'search_equation': str(expression) + ' = 0',
            'denominator_condition': f'{denominator} != 0' if transformed else None,
            'derivative': derivative_label, 'differentiation_method': differentiation_method,
            'domain': interval_text(domain), 'domain_exact_bounds': [str(domain.lo), str(domain.hi)],
            'roots': roots, 'unresolved_intervals': unresolved, 'newton_checks': checks,
            'excluded_intervals': excluded, 'subdivisions': subdivisions,
            'subdivision_limit': max_subdivisions, 'time_limit_seconds': effective_seconds,
            'elapsed_seconds': time.monotonic()-started, 'stop_reasons': stop_reasons,
            'stopping_reason': 'All intervals classified' if complete else '; '.join(descriptions[cause] for cause in stop_reasons),
            'search_complete': complete,
            'status': 'COMPLETE' if complete else 'PARTIAL' if roots else 'UNRESOLVED'}
