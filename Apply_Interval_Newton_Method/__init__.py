"""Interval Newton boundary-root analysis with symbolic derivatives."""
from .interval_newton import apply_interval_newton, interval_newton
from .root_isolation import isolate_boundary_roots
from .vector_newton import vector_interval_newton
from .vector_workflow import apply_vector_interval_newton, verify_vector_boxes
from .joint_newton import apply_joint_interval_newton
from .rectangular_newton import rectangular_interval_newton
from .generalized_framework import apply_generalized_interval_newton
from .certified_system import solve_certified_system

__all__ = ['apply_interval_newton', 'interval_newton', 'isolate_boundary_roots',
           'vector_interval_newton', 'apply_vector_interval_newton', 'verify_vector_boxes',
           'apply_generalized_interval_newton', 'solve_certified_system',
           'apply_joint_interval_newton', 'rectangular_interval_newton']
