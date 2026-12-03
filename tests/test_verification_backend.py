import unittest
from unittest.mock import patch
from UI.verification_backend import load_verifier
import Verify.verification as backend


class VerificationBackendTests(unittest.TestCase):
    def test_old_backend_is_reloaded_and_old_result_removed(self):
        state = {'trust_region_result': {'interval_verification': {'old': True},
                                        'newton_results': {'keep': True}}}
        with patch.object(backend, 'LOOP_VERIFICATION_VERSION', 0):
            verifier = load_verifier(state)
            self.assertEqual(backend.LOOP_VERIFICATION_VERSION, 4)
            self.assertIs(verifier, backend.verify_candidate_intervals)
        self.assertNotIn('interval_verification', state['trust_region_result'])
        self.assertEqual(state['trust_region_result']['newton_results'], {'keep': True})

    def test_current_backend_keeps_current_results(self):
        state = {'loop_verification_version': 4,
                 'trust_region_result': {'interval_verification': {'current': True}}}
        load_verifier(state)
        self.assertEqual(state['trust_region_result']['interval_verification'], {'current': True})
