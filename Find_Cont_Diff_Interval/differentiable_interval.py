"""Convert stored Newton root enclosures into closed coordinate candidates."""
from fractions import Fraction
import math

PARTIAL_PARAMETER_CANDIDATES = True


def _inward_float(value, lower):
    """Round a rational endpoint into the retained interval."""
    rounded = float(value)
    if (lower and Fraction(rounded) < value) or (not lower and Fraction(rounded) > value):
        rounded = math.nextafter(rounded, math.inf if lower else -math.inf)
    return rounded


def candidates_from_newton(result, domains, epsilon=1e-6):
    """Exclude entire root enclosures plus epsilon; never repeat root search.

    Search summaries are authoritative when present: intermediate failed Newton
    iterations do not invalidate a subsequently completed root isolation.
    Legacy results containing only newton_checks are also accepted.
    """
    if not math.isfinite(float(epsilon)) or float(epsilon) <= 0:
        raise ValueError('Epsilon must be finite and positive.')
    margin = Fraction(str(epsilon))
    output = {}
    for name, bounds in domains.items():
        if name in result.get('local_coverage', {}):
            output[name] = _local_candidates(result, name, bounds, margin)
            continue
        lower, upper = (Fraction(str(value)) for value in bounds)
        if lower > upper:
            raise ValueError(f'D[{name}] lower bound exceeds its upper bound.')
        roots = []
        reason = ''
        if 'boundary_searches' in result:
            searches = [search for search in result['boundary_searches'] if search.get('input') == name]
            analyzed = result.get('analyzed_inputs')
            if analyzed is not None and name not in analyzed:
                reason = 'Boundary search was not performed for this input.'
            for search in searches:
                if not search.get('search_complete', False) or search.get('unresolved_intervals'):
                    reason = 'Boundary analysis is incomplete or non-isolated.'
                roots.extend(search.get('roots', []))
        else:
            for check in result.get('newton_checks', []):
                if check.get('input') != name:
                    continue
                if check.get('status') == 'NO_ROOT':
                    continue
                if not check.get('root_verified', False):
                    reason = 'Boundary analysis is incomplete or non-isolated.'
                else:
                    roots.append(check)
        pieces, root_reason = _exclude_roots(lower, upper, roots, margin)
        reason = root_reason or reason
        if reason:
            pieces = []
        output[name] = {'intervals': pieces,
                        'reason': reason or ('' if pieces else 'No closed intervals remain for this epsilon.')}
    return output


def _exclude_roots(lower, upper, roots, margin):
    """Existing root-plus-margin exclusion and inward endpoint rounding."""
    gaps, pieces, reason = [], [], ''
    for root in roots:
        exact = root.get('exact_bounds')
        if exact is None:
            reason = 'A root enclosure has no exact bounds.'
            continue
        left, right = map(Fraction, exact)
        if left > right:
            reason = 'A root enclosure has reversed bounds.'
            continue
        if left-margin <= upper and right+margin >= lower:
            gaps.append((left-margin, right+margin))

    def retain(left, right):
        if left <= right:
            lo, hi = _inward_float(left, True), _inward_float(right, False)
            if lo <= hi:
                pieces.append({'lower': lo, 'upper': hi, 'interval': f'[{lo:.17g}, {hi:.17g}]'})

    if not reason:
        cursor = lower
        for left, right in sorted(gaps):
            retain(cursor, min(left, upper))
            cursor = max(cursor, right)
        retain(cursor, upper)
    return pieces, reason


def _local_candidates(result, name, bounds, margin):
    """Accept only stored subregions with complete evidence for every boundary."""
    lower, upper = (Fraction(str(value)) for value in bounds)
    if lower > upper:
        raise ValueError(f'D[{name}] lower bound exceeds its upper bound.')
    coverage = result['local_coverage'][name]
    failure = {'intervals': [], 'reason': 'Local boundary coverage is incomplete or does not match D.'}
    if (coverage.get('version') != 1 or
            tuple(map(Fraction, coverage.get('domain_exact_bounds', []))) != (lower, upper)):
        return failure
    searches = [search for search in result.get('boundary_searches', []) if search.get('input') == name]
    scopes, evidence_incomplete = [], False
    for region in coverage.get('completed_regions', []):
        checks = [search for search in searches if search.get('coverage_region_id') == region['id']]
        exact = region.get('exact_bounds', [])
        if (len(exact) != 2 or not region.get('all_boundaries_complete') or not checks or
                len(checks) != region.get('search_count') or
                any(not check.get('search_complete') or check.get('unresolved_intervals') or
                    check.get('coverage_exact_bounds') != exact for check in checks)):
            evidence_incomplete = True
            continue
        lo, hi = map(Fraction, exact)
        if lower <= lo <= hi <= upper:
            scopes.append((lo, hi))
    # Merge only actually adjoining/overlapping complete scopes, never across
    # an unprocessed gap. Roots from all scopes enforce margins across joins.
    merged = []
    for lo, hi in sorted(scopes):
        if merged and lo <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(hi, merged[-1][1]))
        else:
            merged.append((lo, hi))
    roots = [root for search in searches for root in search.get('roots', [])]
    pieces = []
    for lo, hi in merged:
        retained, reason = _exclude_roots(lo, hi, roots, margin)
        if reason:
            return {'intervals': [], 'reason': reason}
        pieces.extend(retained)
    partial = bool(coverage.get('unresolved_intervals')) or evidence_incomplete
    reason = ('Partial boundary coverage: candidates use only completed subregions; '
              'other portions remain unresolved.' if pieces and partial else
              'Boundary analysis is incomplete; no fully analyzed candidate subregions remain.' if not pieces else '')
    return {'intervals': pieces, 'reason': reason, 'partial_coverage': partial,
            'unresolved_intervals': coverage.get('unresolved_intervals', [])}
