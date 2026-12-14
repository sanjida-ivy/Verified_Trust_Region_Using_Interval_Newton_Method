"""Closed joint interval-box candidates outside epsilon-expanded root boxes."""
from fractions import Fraction

from ExecutionTracing.runtime import Interval, RuntimeLimits, runtime_budget, checkpoint
from Apply_Interval_Newton_Method.vector_newton import box_intervals, exact_box
from Apply_Interval_Newton_Method.bounded_analysis import bounded_analysis

EPSILON_BOX_EXCLUSION_VERSION = 8


def final_boundary_hull(coverage):
    """Smallest single interval matrix containing every stored boundary box."""
    if coverage.get('mode') != 'vector_boundary_roots':
        raise ValueError('Enclose the union of boundaries before forming its final matrix.')
    names = coverage['variables']
    boxes = [box_intervals(row['box']) for row in coverage.get('root_vectors', [])]
    if not boxes:
        return None
    if any(set(box) != set(names) for box in boxes):
        raise ValueError('A boundary enclosure does not contain every input coordinate.')
    return exact_box({name: Interval(min(box[name].lo for box in boxes),
                                     max(box[name].hi for box in boxes)) for name in names})


@bounded_analysis('epsilon_candidates')
def form_candidate_input_intervals(graph, input_domains, boundary_coverage, *, epsilon='0.1',
                                   max_boxes=10000, max_seconds=60):
    """Step 5: geometric candidates outside the expanded final boundary matrix.

    All joint boxes are retained. Output zeros are not critical exclusions;
    candidate formation performs no program execution or smoothness proof.
    """
    if boundary_coverage is None:
        raise ValueError('Complete the boundary-root search in Step 4 first.')
    initial = box_intervals(input_domains)
    if set(initial) != set(graph['nominal_inputs']) or not initial:
        raise ValueError('Provide a domain for every nominal input.')
    if any(not initial[name].lo <= Fraction(value) <= initial[name].hi
           for name, value in graph['nominal_inputs'].items()):
        raise ValueError('The input domain must contain the nominal input.')
    coverage = dict(boundary_coverage)
    coverage['incomplete'] = (coverage.get('incomplete', False) or bool(coverage.get('boundary_errors'))
        or any(item.get('status') == 'UNRESOLVED' for item in coverage.get('root_vectors', [])))
    hull = (coverage['final_boundary_matrix'] if 'final_boundary_matrix' in coverage
            else final_boundary_hull(coverage))
    if hull is not None:
        hull = exact_box(box_intervals(hull))
        if set(hull) != set(initial):
            raise ValueError('The final boundary matrix must contain every input coordinate.')
    combined = dict(coverage, root_vectors=([dict(box=hull, status='BOUNDARY_ENCLOSURE')]
                                           if hull is not None else []))
    result = interval_boxes_from_roots(combined, input_domains, epsilon,
                                      max_boxes=max_boxes, max_seconds=max_seconds)
    result.update(workflow_step=5, task='Form candidate input intervals', region_kind='epsilon_candidates',
        root_semantics=coverage.get('boundary_semantics', 'union_of_individual_zero_sets'),
        candidate_source='final_boundary_hull', final_boundary_matrix=hull,
        c1_certified=False, trust_region_status='NOT_VERIFIED', newton_coverage_used=True,
        newton_coverage_complete=not coverage['incomplete'],
        unresolved_boxes=([dict(box=exact_box(initial), status='UNRESOLVED',
                               reason='Boundary-root coverage is incomplete; candidate formation is deferred.')]
                          if coverage['incomplete'] else []),
        nominal_point_in_candidates=any(all(Fraction(item['box'][name][0]) <= Fraction(value) <=
            Fraction(item['box'][name][1]) for name, value in graph['nominal_inputs'].items())
            for item in result['candidate_boxes']))
    return result


def interval_boxes_from_roots(root_result, domains, epsilon=1e-6, *, max_boxes=10000, max_seconds=60,
                              nominal_inputs=None):
    """Subtract the union of root enclosures expanded by epsilon in input units.

    Every retained point is at least epsilon away from each root enclosure in
    the infinity norm. Closed candidates can share faces at the margin. These
    are geometric exclusion candidates; they do not prove program C1 behavior.
    The operation reuses stored roots and never executes Newton or the program.
    With nominal_inputs, return at most one box on separating sides of each
    boundary enclosure. One separating coordinate suffices; overlapping
    projections in other coordinates retain their full ranges. This
    conservative selection can discard other valid boxes.
    """
    if root_result.get('mode') != 'vector_boundary_roots':
        raise ValueError('Enclose every boundary separately before finding interval boxes; common roots do not cover the union of boundaries.')
    epsilon = Fraction(str(epsilon))
    if epsilon <= 0:
        raise ValueError('Boundary exclusion epsilon must be positive.')
    if type(max_boxes) is not int or max_boxes < 1:
        raise ValueError('Maximum output boxes must be positive.')
    initial = box_intervals(domains)
    names = root_result['variables']
    if set(names) != set(initial) or exact_box(initial) != root_result['initial_box']:
        raise ValueError('The input domain differs from the stored root search. Apply Newton again.')
    nominal = None
    if nominal_inputs is not None:
        if set(nominal_inputs) != set(names):
            raise ValueError('Supply a nominal value for every input.')
        nominal = {name: Fraction(str(value)) for name, value in nominal_inputs.items()}
        if any(not initial[name].lo <= value <= initial[name].hi for name, value in nominal.items()):
            raise ValueError('The input domain must contain the nominal input vector.')
    candidates = [initial]
    exclusions, seen = [], set()
    incomplete = root_result.get('incomplete', False)
    roots = root_result['root_vectors']
    reason = ''
    if incomplete:
        candidates = []
    else:
        with runtime_budget(RuntimeLimits(seconds=max_seconds)):
            for root in roots:
                checkpoint('box.epsilon_exclusion')
                enclosure = box_intervals(root['box'])
                if set(enclosure) != set(initial):
                    raise ValueError('A root enclosure does not contain every input coordinate.')
                expanded = {name: Interval(enclosure[name].lo-epsilon, enclosure[name].hi+epsilon)
                            for name in names}
                key = tuple((expanded[name].lo, expanded[name].hi) for name in names)
                if key in seen:
                    continue
                seen.add(key)
                exclusions.append(exact_box(expanded))
                if nominal is not None:
                    if not candidates:
                        continue
                    selected = dict(candidates[0])
                    separated = False
                    for name in root.get('root_variables', names):
                        interval, margin = selected[name], expanded[name]
                        if nominal[name] <= margin.lo:
                            selected[name] = Interval(interval.lo, min(interval.hi, margin.lo))
                            separated = True
                        elif nominal[name] >= margin.hi:
                            selected[name] = Interval(max(interval.lo, margin.hi), interval.hi)
                            separated = True
                    if not separated:
                        candidates = []
                        reason = 'The nominal input lies inside an epsilon-expanded boundary enclosure; no common interval box is available.'
                    else:
                        candidates = [selected]
                    continue
                remaining = []
                for candidate in candidates:
                    checkpoint('box.subtract_root_neighborhood')
                    overlap = {name: candidate[name].intersect(expanded[name]) for name in names}
                    if any(value is None for value in overlap.values()):
                        remaining.append(candidate)
                        continue
                    core = dict(candidate)
                    # Disjoint slab decomposition of the box complement.
                    # Removing each coordinate projection independently would
                    # discard valid coupled boxes and is deliberately avoided.
                    for name in names:
                        lower, upper = overlap[name].lo, overlap[name].hi
                        if core[name].lo < lower:
                            slab = dict(core)
                            slab[name] = Interval(core[name].lo, lower)
                            remaining.append(slab)
                            core[name] = Interval(lower, core[name].hi)
                        if upper < core[name].hi:
                            slab = dict(core)
                            slab[name] = Interval(upper, core[name].hi)
                            remaining.append(slab)
                            core[name] = Interval(core[name].lo, upper)
                    if len(remaining) > max_boxes:
                        raise ValueError('The epsilon exclusion exceeds the output box limit; narrow the input domain.')
                candidates = remaining
                if len(candidates) > max_boxes:
                    raise ValueError('The epsilon exclusion exceeds the output box limit; narrow the input domain.')
    return dict(mode='vector_interval_candidates', variables=names, dimension=len(names),
                initial_box=exact_box(initial), epsilon=str(epsilon), excluded_neighborhoods=exclusions,
                candidate_boxes=[dict(box=exact_box(box), status='CANDIDATE') for box in candidates],
                complete=not incomplete,
                selection='nominal_box' if nominal is not None else 'all_boxes',
                reason='Boundary root enclosures are incomplete; no candidate boxes are returned.' if incomplete else reason,
                scope='Joint boxes after epsilon boundary exclusion. Smoothness is checked by Verify.')


def certify_differentiable_candidates(graph, result, *, tolerance=1e-8, max_subdivisions=256, max_seconds=60):
    """Prove definedness/C1/path stability inside the geometric complement.

    This does not solve roots again. Unknown boxes are retained separately;
    only C1-certified boxes remain in candidate_boxes for independent Verify.
    """
    from Apply_Interval_Newton_Method.vector_workflow import apply_vector_interval_newton
    from ExecutionTracing.runtime import BudgetExceeded
    if result.get('mode') != 'vector_interval_candidates':
        raise ValueError('Prepare boundary-exclusion boxes first.')
    certified, unresolved = [], []
    subdivisions = 0
    entries = result['candidate_boxes']
    index = 0
    with runtime_budget(RuntimeLimits(seconds=max_seconds)):
        try:
            for index, item in enumerate(entries):
                checkpoint('box.certify_c1')
                checked = apply_vector_interval_newton(graph, item['box'], task='Differentiable boxes',
                    tolerance=tolerance, max_subdivisions=max(0, max_subdivisions-subdivisions), max_seconds=max_seconds)
                certified.extend(checked['certified_boxes'])
                unresolved.extend(checked['unresolved_boxes'])
                subdivisions += checked['subdivisions']
        except BudgetExceeded:
            unresolved.extend(dict(box=item['box'], reason='C1 verification time limit reached.') for item in entries[index:])
    return dict(result, candidate_boxes=certified, c1_certified=True, unresolved_boxes=unresolved,
                complete=result['complete'] and not unresolved, c1_subdivisions=subdivisions,
                scope='Retained boxes prove program definedness, continuous differentiability and recorded-path stability.')
