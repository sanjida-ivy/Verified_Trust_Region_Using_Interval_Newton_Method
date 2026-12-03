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
    return [str(box.lo), str(box.hi)]


def _prove_path(local, name, box, nominal, *, include_values=False):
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
    values = {}
    for node in local['nodes']:
        checkpoint('verify.interval_operation')
        if node.get('piecewise_owner'):
            continue
        kind, key = node['kind'], node['id']
        if kind == 'input':
            values[key] = box if node['label'] == name else Interval.point(nominal[node['label']])
        elif kind == 'constant':
            values[key] = Interval(*(Fraction(value) for value in node['nominal_bounds']))
        else:
            refs = node.get('operands')
            if refs is None:
                refs = [ref for _, ref in sorted(incoming.get(key, []))]
            args = [values[ref] for ref in refs]
            op = node.get('operation', node['label'])
            if kind in ('assignment', 'output') and len(args) == 1:
                values[key] = args[0]
            elif kind == 'iteration':
                if any(value.lo != value.hi or value.lo.denominator != 1 for value in args):
                    raise ValueError('Range bounds must be fixed integers throughout this piece.')
                # The interpreter already enumerated range with these same
                # fixed arguments; this occurrence therefore has a fixed index.
                values[key] = Interval(*(Fraction(value) for value in node['nominal_bounds']))
            elif kind == 'comparison':
                values[key] = compare(op, *args)
            elif kind == 'operation':
                if op in ('and', 'or'):
                    raise ValueError('Short-circuit boolean certification is unsupported.')
                if op in ('min', 'max'):
                    select = min if op == 'min' else max
                    values[key] = Interval(select(v.lo for v in args), select(v.hi for v in args))
                else:
                    values[key] = evaluate_operation(op, args)
            else:
                raise ValueError(f'Unsupported node: {kind}')
        # Prove decisions immediately, before using downstream traced nodes.
        for taken in branches.get(key, ()):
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


def _verify_one(graph, name, item, *, seconds, max_samples, max_subdivisions):
    result = dict(interval=item.get('interval'), contains_nominal=False, status='UNKNOWN',
                  nominal_path='UNKNOWN', reason='', counterexample=None,
                  nominal_path_reason='', nominal_path_counterexample=None,
                  samples_checked=0, certified_pieces=[], unresolved_pieces=[],
                  path_certified_pieces=[], path_unresolved_pieces=[])
    different_path = False
    path_proved = False
    pending, piece = [], None
    try:
        box = Interval(Fraction(item['lower']), Fraction(item['upper']))
        result['interval'] = result['interval'] or f'[{box.lo}, {box.hi}]'
        result['exact_bounds'] = _bounds(box)
        nominal = graph['nominal_inputs']
        result['contains_nominal'] = box.lo <= Fraction(nominal[name]) <= box.hi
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
                            key: str(value) for key, value in dict(nominal, **{name: point}).items()}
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
                    for point in dict.fromkeys((piece.mid, piece.lo, piece.hi)):
                        if point not in sampled:
                            if len(sampled) >= max_samples:
                                raise BudgetExceeded({'reason': 'Diagnostic sample limit reached.'})
                            inputs = dict(nominal, **{name: point})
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
                        if point == piece.mid:
                            local = trace
                    outputs = _prove_path(local, name, piece, nominal)
                    result['certified_pieces'].append(dict(exact_bounds=_bounds(piece), output_bounds=outputs,
                                                          same_nominal_path=None))
                    piece = None
                except BudgetExceeded:
                    raise
                except FAILURES as error:
                    if remaining and piece.width:
                        remaining -= 1
                        pending.extend((Interval(piece.mid, piece.hi), Interval(piece.lo, piece.mid)))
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
                pending = [Interval(*(Fraction(v) for v in item['exact_bounds']))
                           for item in result['certified_pieces']]
                while pending and not different_path:
                    piece = pending.pop()
                    try:
                        for point in dict.fromkeys((piece.mid, piece.lo, piece.hi)):
                            if point not in sampled:
                                if len(sampled) >= max_samples:
                                    raise BudgetExceeded({'reason': 'Diagnostic sample limit reached.'})
                                result['samples_checked'] += 1
                                sampled[point] = execute_with_nominal_inputs(
                                    graph['source'], dict(nominal, **{name: point}), graph['entry_point'])
                            note_path(sampled[point], point)
                        if different_path:
                            break
                        local = sampled[piece.mid]
                        _, values = _prove_path(local, name, piece, nominal, include_values=True)
                        if _internal_selections(local, values) != nominal_path[1]:
                            raise ValueError('Internal nominal selections could not be established.')
                        result['path_certified_pieces'].append({'exact_bounds': _bounds(piece)})
                    except BudgetExceeded:
                        raise
                    except FAILURES as error:
                        if remaining and piece.width:
                            remaining -= 1
                            pending.extend((Interval(piece.mid, piece.hi), Interval(piece.lo, piece.mid)))
                        else:
                            result['path_unresolved_pieces'].append(
                                {'exact_bounds': _bounds(piece), 'reason': str(error)})
                    piece = None
                path_proved = not different_path and not result['path_unresolved_pieces']
    except BudgetExceeded:
        limit_reason = (f'Verification reached its {seconds:g}-second or execution resource limit. '
                            'Termination and defined outputs have not been proved over the whole interval. '
                            'This is not a proof of safety or of nontermination.')
        if result['status'] == 'CERTIFIED':
            limit_reason = 'Safety is verified; complete nominal-path agreement exceeded the time or execution resource limit.'
            target = result['path_unresolved_pieces']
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
        for certified in result['certified_pieces']:
            certified['same_nominal_path'] = True if result['nominal_path'] == 'YES' else None
    return result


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
