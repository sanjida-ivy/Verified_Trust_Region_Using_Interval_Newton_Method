"""Upgrade a retained verification module when Streamlit reruns the UI."""
import importlib


def load_verifier(state):
    backend = importlib.import_module('Verify.verification')
    if getattr(backend, 'LOOP_VERIFICATION_VERSION', 0) < 4:
        backend = importlib.reload(backend)
        importlib.reload(importlib.import_module('Verify'))
    if state.get('loop_verification_version') != backend.LOOP_VERIFICATION_VERSION:
        result = state.get('trust_region_result')
        if result:
            result.pop('interval_verification', None)
        state['loop_verification_version'] = backend.LOOP_VERIFICATION_VERSION
    return backend.verify_candidate_intervals
