"""Bounded orchestration fallback; reuse the existing boundary/Newton algorithms.

A region contributes candidates only when every detected boundary has completed
its original search there. Unfinished regions are retained explicitly, including
the accumulation near a modulo denominator zero. No safety claims are made here.
"""
from collections import deque
from fractions import Fraction
import time

import sympy as sp

from ExecutionTracing.runtime import runtime_budget, RuntimeLimits, BudgetExceeded, checkpoint
from .boundary_equations import boundary_equations, ParameterFamilyLimit, MAX_PARAMETER_MEMBERS


def retain_local_parameter_coverage(result, records, graph, domains, options, run_search):
    affected = list(dict.fromkeys(search['input'] for search in result['boundary_searches']
                                 if search.get('failure_kind') == 'parameter_family_limit'))
    local = {}
    replacement_searches, replacement_checks = [], []
    symbols = {name: sp.Symbol(name, real=True) for name in domains}
    fixed = {symbols[name]: sp.Rational(value) for name, value in graph['nominal_inputs'].items()}
    started = time.monotonic()
    seconds = options['max_seconds']
    remaining_splits = options['max_subdivisions']
    if type(remaining_splits) is not int or remaining_splits < 0:
        raise ValueError('Maximum subdivisions must be nonnegative.')
    # Share a finite equation-work limit across all children and affected inputs.
    # This is the existing family enumeration ceiling, not a larger allowance.
    remaining_equations = min(MAX_PARAMETER_MEMBERS, remaining_splits)
    min_width = max(Fraction(str(options['epsilon'])), Fraction(str(options['tolerance'])))
    with runtime_budget(RuntimeLimits(seconds=seconds)):
        for name in affected:
            original_bounds = tuple(Fraction(str(value)) for value in domains[name])
            pending = deque([original_bounds])
            completed, unresolved, searches = [], [], []
            substitutions = {symbol: value for symbol, value in fixed.items() if symbol != symbols[name]}
            nominal = Fraction(graph['nominal_inputs'][name])
            splits_used, equations_used = 0, 0
            trigger = [search['stopping_reason'] for search in result['boundary_searches']
                       if search['input'] == name and search.get('failure_kind') == 'parameter_family_limit']

            def unknown(bounds, reason):
                unresolved.append(dict(exact_bounds=list(map(str, bounds)),
                                       interval=f'[{bounds[0]}, {bounds[1]}]', reason=reason))

            def split(bounds, reason):
                nonlocal remaining_splits, splits_used
                lo, hi = bounds
                if remaining_splits and hi-lo > min_width:
                    mid = (lo+hi)/2
                    children = [(lo, mid), (mid, hi)]
                    preferred = [child for child in children if child[0] <= nominal <= child[1]]
                    others = [child for child in children if child not in preferred]
                    for child in reversed(preferred):
                        pending.appendleft(child)
                    pending.extend(others)
                    remaining_splits -= 1
                    splits_used += 1
                else:
                    unknown(bounds, reason + ' Local subdivision or minimum-width limit reached.')

            while pending:
                bounds = pending.popleft()
                try:
                    checkpoint('newton.local_coverage')
                    # Check all records before spending Newton work on this scope.
                    equation_count = 0
                    for record in records:
                        equation_count += len(boundary_equations(
                            [record], graph, symbols, variable=symbols[name], bounds=bounds,
                            fixed_inputs=substitutions))
                    if equation_count > remaining_equations:
                        unknown(bounds, 'Shared local equation-work limit reached.')
                        continue
                    remaining_equations -= equation_count
                    equations_used += equation_count
                    child_domains = dict(domains, **{name: bounds})
                    child_options = dict(options, root_variable=name,
                                         max_seconds=max(1e-9, seconds-(time.monotonic()-started)),
                                         max_subdivisions=remaining_splits//max(1, equation_count))
                    # Private core entry bypasses this fallback, preventing recursion.
                    trial = run_search(records, graph, child_domains, **child_options)
                    region_searches = trial['boundary_searches']
                    used = sum(search.get('subdivisions', 0) for search in region_searches)
                    remaining_splits = max(0, remaining_splits-used)
                    splits_used += used
                    region_id = f'{name}:{len(searches)}'
                    for search in region_searches:
                        search['coverage_region_id'] = region_id
                        search['coverage_exact_bounds'] = list(map(str, bounds))
                    searches.extend(region_searches)
                    if (trial['search_complete'] and len(region_searches) == equation_count
                            and region_searches and all(not item['unresolved_intervals'] for item in region_searches)):
                        completed.append(dict(id=region_id, exact_bounds=list(map(str, bounds)),
                                              search_count=equation_count, all_boundaries_complete=True))
                    else:
                        unknown(bounds, 'Not all boundary searches completed in this subregion.')
                except ParameterFamilyLimit as error:
                    split(bounds, str(error))
                except BudgetExceeded:
                    unknown(bounds, 'Shared local root-search time limit reached.')
                    for unfinished in pending:
                        unknown(unfinished, 'Shared local root-search time limit reached before processing.')
                    pending.clear()
                except (ValueError, ArithmeticError, NotImplementedError) as error:
                    unknown(bounds, f'Local boundary analysis incomplete: {error}')
            coverage = dict(version=1, domain_exact_bounds=list(map(str, original_bounds)),
                            completed_regions=completed, unresolved_intervals=unresolved,
                            trigger=trigger, subdivisions=splits_used, equations_checked=equations_used,
                            search_complete=not unresolved, elapsed_seconds=time.monotonic()-started,
                            shared_time_limit_seconds=seconds)
            local[name] = coverage
            replacement_searches.extend(searches)
            replacement_checks.extend(check for search in searches for check in search['newton_checks'])
            if unresolved:
                replacement_searches.append(dict(
                    input=name, function='Unresolved local coverage', source_boundary_equations=[],
                    operation_expression='Unresolved local boundary coverage', critical_operation_index=None,
                    domain=f'[{original_bounds[0]}, {original_bounds[1]}]',
                    domain_exact_bounds=list(map(str, original_bounds)), roots=[], newton_checks=[],
                    search_complete=False, status='PARTIAL' if completed else 'UNRESOLVED',
                    unresolved_intervals=unresolved, subdivisions=splits_used,
                    subdivision_limit=options['max_subdivisions'], time_limit_seconds=seconds,
                    elapsed_seconds=time.monotonic()-started,
                    stopping_reason='Local boundary coverage is incomplete; completed subregions are retained.'))
    retained = [search for search in result['boundary_searches'] if search['input'] not in affected]
    checks = [check for check in result['newton_checks'] if check['input'] not in affected]
    return dict(result, boundary_searches=retained+replacement_searches,
                newton_checks=checks+replacement_checks, local_coverage=local,
                search_complete=all(search['search_complete'] for search in retained+replacement_searches))
