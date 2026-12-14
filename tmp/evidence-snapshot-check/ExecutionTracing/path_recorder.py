"""Chronological runtime events, separate from synthetic graph structure."""
from copy import deepcopy


class PathRecorder:
    """Record node-linked execution events without exposing mutable state."""

    def __init__(self):
        self._events = []

    def record_event(self, event_type, **details):
        self._events.append({'sequence': len(self._events), 'event': event_type,
                             **deepcopy(details)})

    def record_operation(self, node, dependencies):
        self.record_event(
            node['kind'], node_id=node['id'], label=node['label'],
            value=node['value'], line=node['line'], expression=node['expression'],
            nominal_bounds=node.get('nominal_bounds'),
            operands=list(dependencies),
        )

    def record_branch(self, condition_id, taken, line, branch_type='if'):
        self.record_event('branch', condition_id=condition_id, taken=bool(taken),
                          line=line, branch_type=branch_type)

    def snapshot(self):
        return deepcopy(self._events)
