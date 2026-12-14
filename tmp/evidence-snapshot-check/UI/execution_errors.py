"""Readable execution errors without exposing worker diagnostics in alerts."""
import json


def failed_operation_details(error):
    """Recover source-specific failure metadata without guessing from text."""
    details = getattr(error, 'failed_operation', None)
    if details is None:
        try:
            payload = json.loads(str(error))
            details = payload.get('failed_operation') if isinstance(payload, dict) else None
        except (ValueError, TypeError):
            return None
    return details if isinstance(details, dict) else None


def failed_operation_node_ids(graph, details):
    if not details:
        return set()
    return {n['id'] for n in graph['nodes']
            if n.get('source_key') == details.get('source_key')}


def failed_execution_overlay(graph, details):
    """Show only completed execution and the attempted operation, never a result."""
    if not details or not details.get('partial_graph'):
        return None
    from ExecutionTracing.program_overlay import build_program_overlay
    overlay = build_program_overlay(graph, details['partial_graph'])
    failed = failed_operation_node_ids(graph, details)
    active = set(overlay['nodes'])
    edges = set(map(tuple, overlay['edges']))
    for edge in graph['edges']:
        if edge['kind'] == 'data' and edge['target'] in failed and edge['source'] in active:
            edges.add((edge['source'], edge['target'], edge['operand']))
    overlay.update(nodes=sorted(active | failed), edges=sorted(edges), failed_nodes=sorted(failed))
    return overlay


def execution_error_message(error):
    reason = str(error)
    try:
        details = json.loads(reason)
    except (ValueError, TypeError):
        details = None
    if isinstance(details, dict):
        reason = details.get('reason') or 'The calculation could not be completed.'
    if not isinstance(reason, str):
        reason = 'The calculation could not be completed.'
    prefix = 'Nominal evaluation failed: '
    if reason.startswith(prefix):
        reason = reason[len(prefix):]
    if reason.startswith('Square-root argument is strictly negative'):
        return 'Domain error: sqrt(x) requires x >= 0. The argument is negative. Change the input or expression.'
    if 'division by zero' in reason.lower() or 'denominator' in reason.lower() and 'zero' in reason.lower():
        return 'Domain error: division by zero. Change the input or expression so the denominator is nonzero.'
    if reason == 'Execution deadline exceeded.':
        return 'The calculation exceeded the execution time limit. Reduce the number of iterations or simplify the expression.'
    if 'Traceback (most recent call last)' in reason or reason.lstrip().startswith(('{', '[')):
        return 'The calculation could not be completed. Check the input values and expression.'
    return reason
