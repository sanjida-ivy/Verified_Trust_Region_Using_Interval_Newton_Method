"""Certify every coordinate candidate using rigorous real-arithmetic bounds."""
from collections import Counter
from fractions import Fraction
from ExecutionTracing.analysis_limits import ANALYSIS_SECONDS, MAX_SUBDIVISIONS, MAX_SAMPLES

from ExecutionTracing.nominal_executor import execute_with_nominal_inputs
from ExecutionTracing.runtime import (
    Interval, compare, evaluate_operation, truth, runtime_budget, RuntimeLimits,
    BudgetExceeded, ProvedViolation, checkpoint,
)

SCOPE = ("One input varies; other inputs stay nominal. Joint combinations are not certified. "
         "Safety means defined numerical outputs in the supported real-arithmetic model; "
         "it does not certify smoothness or Python floating-point behavior.")
FAILURES = (ValueError, ArithmeticError, TypeError, KeyError, StopIteration, RecursionError)
LOOP_VERIFICATION_VERSION = 4
JOINT_VERIFICATION_VERSION = 2
JOINT_SCOPE = ('All inputs vary together. Defined outputs, C1 smoothness and nominal-path agreement are checked '
               'separately. A verified region requires all three. Certificates concern real arithmetic, '
               'not Python floating-point behavior.')


def _path(graph):
    recorded = tuple((event['event'], event.get('line'), event.get('label'),
                  event.get('expression'), event.get('taken'),
                  event.get('branch_type'), event.get('iteration'))
                 for event in graph['execution_trace'])
    return recorded, _internal_selections(graph)


def _internal_selections(graph, values=None):
    """Read/prove active recipe selections, without executing inactive alternatives.

    Owner order is occurrence-specific (including loop unrolling). Internal
    positions are stable within each shared operation recipe, unlike node IDs.
    With interval values supplied, every selected condition must be proved.
    """
    nodes = {node['id']: node for node in graph['nodes']}
    groups, incoming = {}, {}
    for node in graph['nodes']:
        if node.get('piecewise_owner'):
            groups.setdefault(node['piecewise_owner'], []).append(node)
    for edge in graph['edges']:
        if edge['kind'] == 'data':
            incoming.setdefault(edge['target'], []).append((edge['operand'], edge['source']))
    signatures = []
    for owner in graph['nodes']:
        if owner.get('piecewise_owner') or not owner.get('piecewise_result'):
            continue
        internals = groups.get(owner['id'], [])
        positions = {node['id']: index for index, node in enumerate(internals)}
        choices, visited, cache, origins = [], set(), {}, {}

        def visit(key):
            checkpoint('verify.internal_selection')
            if key not in positions:
                return values[key] if values is not None else None
            if key in visited:
                return cache.get(key)
            node = nodes[key]
            refs = node.get('operands')
            if refs is None:
                refs = [source for _, source in sorted(incoming.get(key, []))]
            op = node.get('operation', node['label'])
            value = None
            if op == 'select':
                condition = visit(refs[0])
                chosen = node['selected_branch'] == 'true'
                if values is not None and truth(condition) != chosen:
                    raise ValueError('Internal selection differs from the traced case.')
                choices.append((positions[key], node['selected_branch']))
                selected_ref = refs[1] if chosen else refs[2]
                value = visit(selected_ref)
                origins[key] = origins.get(selected_ref, selected_ref)
            elif node['kind'] == 'constant':
                if values is not None:
                    value = Interval(*(Fraction(v) for v in node['nominal_bounds']))
            else:
                args = [visit(ref) for ref in refs]
                if values is not None:
                    if (node['kind'] == 'comparison'
                            and origins.get(refs[0], refs[0]) == origins.get(refs[1], refs[1])):
                        args = [Interval.point(0), Interval.point(0)]
                    value = (compare(op, *args) if node['kind'] == 'comparison'
                             else evaluate_operation(op, args))
            visited.add(key)
            cache[key] = value
            return value

        visit(owner['piecewise_result'])
        signatures.append((tuple(owner.get('source_key', ())), tuple(choices)))
    return tuple(signatures)


def _bounds(box):
    if isinstance(box, dict):
        return {name: _bounds(value) for name, value in box.items()}
    return [str(box.lo), str(box.hi)]


def _restore_bounds(bounds):
    if isinstance(bounds, dict):
        return {name: _restore_bounds(value) for name, value in bounds.items()}
    return Interval(*(Fraction(value) for value in bounds))


def _midpoint(piece):
    return tuple(value.mid for value in piece.values()) if isinstance(piece, dict) else piece.mid


def _diagnostic_points(piece):
    if not isinstance(piece, dict):
        yield from dict.fromkeys((piece.mid, piece.lo, piece.hi))
        return
    from itertools import product
    midpoint = _midpoint(piece)
    yield midpoint
    # Corners are vector endpoints. Iterate lazily so the same sample/time
    # limits used by the scalar verifier also bound high-dimensional boxes.
    for point in product(*(tuple(dict.fromkeys((value.lo, value.hi))) for value in piece.values())):
        if point != midpoint:
            yield point


def _point_inputs(point, nominal, name, box):
    return dict(zip(box, point)) if isinstance(box, dict) else dict(nominal, **{name: point})


def _width(piece):
    return max(value.width for value in piece.values()) if isinstance(piece, dict) else piece.width


def _bisect(piece):
    if not isinstance(piece, dict):
        return Interval(piece.mid, piece.hi), Interval(piece.lo, piece.mid)
    name = max(piece, key=lambda key: piece[key].width)
    interval = piece[name]
    left, right = dict(piece), dict(piece)
    left[name] = Interval(interval.lo, interval.mid)
    right[name] = Interval(interval.mid, interval.hi)
    return right, left


def _prove_path(local, name, box, nominal, *, include_values=False, require_c1=False):
    """Replay a traced path with enclosing values, proving every branch decision."""
    # Nodes are occurrence-specific: replaying every guard proves the finite
    # unrolled execution, including a false while guard or a guarded break.
    # Range iterations additionally require fixed integer bounds below.
    incoming = {}
    for edge in local['edges']:
        if edge['kind'] == 'data':
            incoming.setdefault(edge['target'], []).append((edge['operand'], edge['source']))
    branches = {}
    ranges = []
    for event in local['execution_trace']:
        if event['event'] == 'branch':
            branches.setdefault(event['condition_id'], []).append(event['taken'])
        elif event['event'] == 'range_bounds':
            ranges.append(event)
    from ExecutionTracing.smoothness import require_smooth_operation, require_smooth_comparison
    values, dependent = {}, {}
    nodes_by_id = {node['id']: node for node in local['nodes']}

    def strict_truth(key):
        node = nodes_by_id[key]
        if node['kind'] in ('constant', 'comparison'):
            return
        if node.get('operation', node['label']) in ('not', 'and', 'or'):
            refs = node.get('operands')
            if refs is None:
                refs = [ref for _, ref in sorted(incoming.get(key, []))]
            for ref in refs:
                strict_truth(ref)
        elif dependent[key] and values[key].contains_zero():
            raise ValueError('A scalar truth switching boundary is not excluded for C1 verification.')

    for node in local['nodes']:
        checkpoint('verify.interval_operation')
        if node.get('piecewise_owner'):
            continue
        kind, key = node['kind'], node['id']
        if kind == 'input':
            dependent[key] = True
            values[key] = (box[node['label']] if isinstance(box, dict) else
                           box if node['label'] == name else Interval.point(nominal[node['label']]))
        elif kind == 'constant':
            dependent[key] = False
            values[key] = Interval(*(Fraction(value) for value in node['nominal_bounds']))
        else:
            refs = node.get('operands')
            if refs is None:
                refs = [ref for _, ref in sorted(incoming.get(key, []))]
            args = [values[ref] for ref in refs]
            dependent[key] = any(dependent[ref] for ref in refs)
            op = node.get('operation', node['label'])
            if kind in ('assignment', 'output') and len(args) == 1:
                values[key] = args[0]
            elif kind == 'iteration':
                if any(value.lo != value.hi or value.lo.denominator != 1 for value in args):
                    raise ValueError('Range bounds must be fixed integers throughout this piece.')
                # The interpreter already enumerated range with these same
                # fixed arguments; this occurrence therefore has a fixed index.
                values[key] = Interval(*(Fraction(value) for value in node['nominal_bounds']))
                dependent[key] = False
            elif kind == 'comparison':
                if require_c1:
                    require_smooth_comparison(args, refs, dependent[key])
                if refs[0] == refs[1]:
                    args = [Interval.point(0), Interval.point(0)]
                values[key] = compare(op, *args)
            elif kind == 'operation':
                if require_c1:
                    require_smooth_operation(op, args, refs, depends_on_inputs=dependent[key],
                                             dependent_arguments=[dependent[ref] for ref in refs])
                if op in ('and', 'or'):
                    raise ValueError('Short-circuit boolean certification is unsupported.')
                if op in ('min', 'max'):
                    select = min if op == 'min' else max
                    values[key] = Interval(select(v.lo for v in args), select(v.hi for v in args))
                else:
                    values[key] = evaluate_operation(op, args)
                if require_c1 and op in ('floor', 'ceil', 'trunc', '//'):
                    dependent[key] = False
            else:
                raise ValueError(f'Unsupported node: {kind}')
        # Prove decisions immediately, before using downstream traced nodes.
        for taken in branches.get(key, ()):
            if require_c1:
                strict_truth(key)
            if truth(values[key]) != taken:
                raise ValueError('Execution path is not stable throughout this piece.')
    if not local['outputs'] or any(key not in values for key in local['outputs']):
        raise ValueError('No verified numerical output.')
    # Empty ranges have no iteration nodes, but their bounds still determine
    # whether other inputs would enter the body. Check their recorded operands.
    for event in ranges:
        for ref in event['operands']:
            value = values[ref]
            if value.lo != value.hi or value.lo.denominator != 1:
                raise ValueError('Range bounds must be fixed integers throughout this piece.')
            if require_c1 and dependent[ref]:
                raise ValueError('C1 range bounds must be proved locally constant, not just integer at one input.')
    outputs = {key: _bounds(values[key]) for key in local['outputs']}
    return (outputs, values) if include_values else outputs


def _proved_error(error):
    """Interpreter failures may wrap a rigorous domain violation."""
    seen = set()
    while error is not None and id(error) not in seen:
        if isinstance(error, ProvedViolation):
            return str(error)
        seen.add(id(error))
        error = error.__cause__ or error.__context__
    return None


def _verify_one(graph, name, item, *, seconds, max_samples, max_subdivisions, joint=False,
                max_smoothness_subdivisions=256):
    result = dict(interval=item.get('interval'), contains_nominal=False, status='UNKNOWN',
                  nominal_path='UNKNOWN', reason='', counterexample=None,
                  nominal_path_reason='', nominal_path_counterexample=None,
                  samples_checked=0, certified_pieces=[], unresolved_pieces=[],
                  path_certified_pieces=[], path_unresolved_pieces=[],
                  smoothness='UNKNOWN', smoothness_reason='', smoothness_certified_pieces=[],
                  smoothness_unresolved_pieces=[], verified_region='UNKNOWN')
    phase = 'safety'
    different_path = False
    path_proved = False
    pending, piece = [], None
    try:
        box = _restore_bounds(item['box']) if joint else Interval(Fraction(item['lower']), Fraction(item['upper']))
        if joint:
            if not isinstance(box, dict) or set(box) != set(graph['nominal_inputs']) or not box:
                raise ValueError('Provide an interval for every input in the joint candidate box.')
            result['box'] = _bounds(box)
        result['interval'] = result['interval'] or (str(_bounds(box)) if joint else f'[{box.lo}, {box.hi}]')
        result['exact_bounds'] = _bounds(box)
        nominal = graph['nominal_inputs']
        result['contains_nominal'] = (all(value.lo <= Fraction(nominal[key]) <= value.hi for key, value in box.items())
                                      if joint else box.lo <= Fraction(nominal[name]) <= box.hi)
        pending, remaining, sampled = [box], max_subdivisions, {}
        with runtime_budget(RuntimeLimits(seconds=seconds), nominal):
            nominal_path = _path(graph)

            def note_path(trace, point):
                nonlocal different_path
                actual = _path(trace)
                if actual != nominal_path:
                    different_path = True
                    if result['nominal_path_counterexample'] is None:
                        result['nominal_path_counterexample'] = {
                            key: str(value) for key, value in _point_inputs(point, nominal, name, box).items()}
                        if actual[0] != nominal_path[0]:
                            detail = 'An explicit branch or loop execution differs from nominal execution.'
                        else:
                            changed = next((node for node, reference in zip(actual[1], nominal_path[1])
                                            if node != reference), None)
                            operation = changed[0][-1] if changed else 'piecewise operation'
                            detail = f'An internal selection in {operation} differs from nominal execution.'
                        result['nominal_path_reason'] = detail

            while pending:
                checkpoint('verify.candidate_piece')
                piece = pending.pop()
                try:
                    # Endpoint and midpoint executions are diagnostic witnesses only.
                    local = None
                    for point in _diagnostic_points(piece):
                        if point not in sampled:
                            if len(sampled) >= max_samples:
                                raise BudgetExceeded({'reason': 'Diagnostic sample limit reached.'})
                            inputs = _point_inputs(point, nominal, name, box)
                            try:
                                sampled[point] = execute_with_nominal_inputs(graph['source'], inputs, graph['entry_point'])
                            except BudgetExceeded:
                                raise
                            except FAILURES as error:
                                reason = _proved_error(error)
                                if reason:
                                    result.update(status='UNSAFE', reason=reason,
                                        counterexample={key: str(value) for key, value in inputs.items()})
                                    return result
                                raise
                            finally:
                                result['samples_checked'] += 1
                        trace = sampled[point]
                        note_path(trace, point)
                        if point == _midpoint(piece):
                            local = trace
                    outputs = _prove_path(local, name, piece, nominal)
                    result['certified_pieces'].append(dict(exact_bounds=_bounds(piece), output_bounds=outputs,
                                                          same_nominal_path=None))
                    piece = None
                except BudgetExceeded:
                    raise
                except FAILURES as error:
                    if remaining and _width(piece):
                        remaining -= 1
                        pending.extend(_bisect(piece))
                    else:
                        result['unresolved_pieces'].append(dict(exact_bounds=_bounds(piece), reason=str(error)))
                    piece = None
            if not result['unresolved_pieces']:
                result.update(status='CERTIFIED', reason='Every piece has enclosing output bounds and proved branch decisions.')
            else:
                reasons = sorted({piece['reason'] for piece in result['unresolved_pieces']})
                result['reason'] = 'Some pieces could not be proved within the subdivision limit. ' + ' '.join(reasons)
            # Safety is already retained. A failed internal-path proof must not
            # downgrade defined outputs to UNKNOWN or UNSAFE.
            if result['status'] == 'CERTIFIED' and not different_path:
                phase = 'path'
                pending = [_restore_bounds(item['exact_bounds'])
                           for item in result['certified_pieces']]
                while pending and not different_path:
                    piece = pending.pop()
                    try:
                        for point in _diagnostic_points(piece):
                            if point not in sampled:
                                if len(sampled) >= max_samples:
                                    raise BudgetExceeded({'reason': 'Diagnostic sample limit reached.'})
                                result['samples_checked'] += 1
                                sampled[point] = execute_with_nominal_inputs(
                                    graph['source'], _point_inputs(point, nominal, name, box), graph['entry_point'])
                            note_path(sampled[point], point)
                        if different_path:
                            break
                        local = sampled[_midpoint(piece)]
                        _, values = _prove_path(local, name, piece, nominal, include_values=True)
                        if _internal_selections(local, values) != nominal_path[1]:
                            raise ValueError('Internal nominal selections could not be established.')
                        result['path_certified_pieces'].append({'exact_bounds': _bounds(piece)})
                    except BudgetExceeded:
                        raise
                    except FAILURES as error:
                        if remaining and _width(piece):
                            remaining -= 1
                            pending.extend(_bisect(piece))
                        else:
                            result['path_unresolved_pieces'].append(
                                {'exact_bounds': _bounds(piece), 'reason': str(error)})
                    piece = None
                path_proved = not different_path and not result['path_unresolved_pieces']
            if result['status'] == 'CERTIFIED':
                phase = 'smoothness'
                smoothness_remaining = min(remaining, max_smoothness_subdivisions)
                pending = [_restore_bounds(entry['exact_bounds']) for entry in result['certified_pieces']]
                while pending:
                    piece = pending.pop()
                    try:
                        checkpoint('verify.c1_piece')
                        point = _midpoint(piece)
                        if point not in sampled:
                            if len(sampled) >= max_samples:
                                raise BudgetExceeded({'reason': 'Diagnostic sample limit reached.'})
                            result['samples_checked'] += 1
                            sampled[point] = execute_with_nominal_inputs(
                                graph['source'], _point_inputs(point, nominal, name, box), graph['entry_point'])
                        local = sampled[point]
                        _prove_path(local, name, piece, nominal, require_c1=True)
                        result['smoothness_certified_pieces'].append({'exact_bounds': _bounds(piece)})
                    except BudgetExceeded:
                        raise
                    except FAILURES as error:
                        if smoothness_remaining and _width(piece):
                            smoothness_remaining -= 1
                            remaining -= 1
                            pending.extend(_bisect(piece))
                        else:
                            result['smoothness_unresolved_pieces'].append(
                                {'exact_bounds': _bounds(piece), 'reason': str(error)})
                    piece = None
                if not result['smoothness_unresolved_pieces']:
                    result['smoothness'] = 'YES'
                    result['smoothness_reason'] = 'Every piece has defined C1 operations and strictly excluded switching boundaries.'
                else:
                    result['smoothness_reason'] = ' '.join(sorted({entry['reason'] for entry in result['smoothness_unresolved_pieces']}))
    except BudgetExceeded:
        limit_reason = (f'Verification reached its {seconds:g}-second or execution resource limit. '
                            'Termination and defined outputs have not been proved over the whole interval. '
                            'This is not a proof of safety or of nontermination.')
        if result['status'] == 'CERTIFIED':
            limit_reason = f'Safety is verified; {phase} verification exceeded the time or execution resource limit.'
            target = result['smoothness_unresolved_pieces'] if phase == 'smoothness' else result['path_unresolved_pieces']
            if phase == 'smoothness':
                result['smoothness_reason'] = limit_reason
        else:
            result['reason'] = limit_reason
            target = result['unresolved_pieces']
        for unfinished in ([piece] if piece is not None else []) + pending:
            target.append({'exact_bounds': _bounds(unfinished), 'reason': limit_reason})
        result['nominal_path_reason'] = result['nominal_path_reason'] or limit_reason
    except FAILURES as error:
        result['reason'] = f'Incomplete analysis: {error}'
        result['unresolved_pieces'].append({'reason': str(error)})
    finally:
        if different_path:
            result['nominal_path'] = 'NO'
        elif result['status'] == 'CERTIFIED' and path_proved:
            result['nominal_path'] = 'YES'
            result['nominal_path_reason'] = 'Every value is proved to follow the nominal explicit branches, loop execution, and active internal selections.'
        else:
            details = sorted({item['reason'] for item in result['path_unresolved_pieces']})
            result['nominal_path_reason'] = result['nominal_path_reason'] or (
                'Complete nominal-path agreement was not proved. ' + ' '.join(details)).strip()
        result['defined_outputs'] = 'YES' if result['status'] == 'CERTIFIED' else ('NO' if result['status'] == 'UNSAFE' else 'UNKNOWN')
        if result['status'] == 'CERTIFIED' and result['nominal_path'] == 'YES' and result['smoothness'] == 'YES':
            result['verified_region'] = 'CERTIFIED'
        elif result['status'] == 'UNSAFE':
            result['verified_region'] = 'UNSAFE'
        for certified in result['certified_pieces']:
            certified['same_nominal_path'] = True if result['nominal_path'] == 'YES' else None
    return result


def verify_candidate_boxes(graph, candidates, *, seconds=ANALYSIS_SECONDS,
                            max_samples=MAX_SAMPLES, max_subdivisions=MAX_SUBDIVISIONS,
                            max_smoothness_subdivisions=256):
    """Use the original candidate procedure with vector points and joint boxes.

    Diagnostic endpoints/midpoints find traces or exact counterexamples;
    interval replay and bounded subdivision prove full-box safety. Internal
    and explicit nominal-path agreement remain separate from safety.
    """
    RuntimeLimits(seconds=seconds)
    if type(max_samples) is not int or max_samples < 1:
        raise ValueError('max_samples must be positive.')
    if type(max_subdivisions) is not int or max_subdivisions < 0:
        raise ValueError('max_subdivisions must be nonnegative.')
    if type(max_smoothness_subdivisions) is not int or max_smoothness_subdivisions < 0:
        raise ValueError('max_smoothness_subdivisions must be nonnegative.')
    results = [_verify_one(graph, None, item, seconds=seconds, max_samples=max_samples,
                           max_subdivisions=max_subdivisions, joint=True,
                           max_smoothness_subdivisions=max_smoothness_subdivisions) for item in candidates]
    counts = Counter(item['status'] for item in results)
    return dict(mode='vector_box_verification', variables=list(graph['nominal_inputs']), boxes=results,
                scope=JOINT_SCOPE, verification_version=JOINT_VERIFICATION_VERSION,
                totals={status: counts[status] for status in ('CERTIFIED', 'UNSAFE', 'UNKNOWN')},
                verified_region_totals={status: sum(item['verified_region'] == status for item in results)
                                        for status in ('CERTIFIED', 'UNSAFE', 'UNKNOWN')})


def verify_candidate_intervals(graph, intervals, *, seconds=ANALYSIS_SECONDS,
                               max_samples=MAX_SAMPLES, max_subdivisions=MAX_SUBDIVISIONS):
    """Check every closed interval independently; UNKNOWN never means unsafe."""
    RuntimeLimits(seconds=seconds)
    if type(max_samples) is not int or max_samples < 1:
        raise ValueError('max_samples must be a positive integer.')
    if type(max_subdivisions) is not int or max_subdivisions < 0:
        raise ValueError('max_subdivisions must be a nonnegative integer.')
    inputs = {}
    for name in graph['nominal_inputs']:
        group = intervals.get(name, {})
        inputs[name] = {'nominal_value': str(graph['nominal_inputs'][name]), 'intervals': [_verify_one(graph, name, item, seconds=seconds,
            max_samples=max_samples, max_subdivisions=max_subdivisions)
            for item in group.get('intervals', [])], 'reason': group.get('reason', '')}
        if not inputs[name]['intervals'] and not inputs[name]['reason']:
            inputs[name]['reason'] = 'No candidate intervals supplied.'
    counts = Counter(item['status'] for group in inputs.values() for item in group['intervals'])
    return {'inputs': inputs, 'scope': SCOPE,
            'totals': {status: counts[status] for status in ('CERTIFIED', 'UNSAFE', 'UNKNOWN')}}


# Compatibility import; the result now contains all candidates, not a nominal-only row.
verify_nominal_intervals = verify_candidate_intervals
