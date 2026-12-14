"""Rigorous coordinate-candidate safety checks."""
from .verification import verify_candidate_intervals, verify_nominal_intervals, verify_candidate_boxes

__all__ = ['verify_candidate_intervals', 'verify_nominal_intervals', 'verify_candidate_boxes']
