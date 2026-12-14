"""Keep detection results tied to their graph without repeating detection."""
import hashlib
import json


def _fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str).encode('utf-8')).hexdigest()


class DetectedCriticalOperations(list):
    """A normal record list with private graph and completeness snapshots."""
    def __init__(self, records, graph):
        super().__init__(records)
        self.schema_version = 2
        self._graph_fingerprint = _fingerprint(graph)
        self._records_fingerprint = _fingerprint(self)


def validate_detection_result(records, graph):
    """Reject stale or altered results; do not execute detection again."""
    if (not isinstance(records, DetectedCriticalOperations)
            or records.schema_version != 2
            or records._graph_fingerprint != _fingerprint(graph)
            or records._records_fingerprint != _fingerprint(records)):
        raise ValueError('Critical records are incomplete, altered, or do not match the executed graph. '
                         'Use the returned CriticalOperationDetection result for the current graph.')
