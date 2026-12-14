# WHAT: A tank fills through a flow-limited inlet and drains under gravity.
# PHYSICAL BASIS: Torricelli's law, outlet speed = sqrt(2*g*height).
# SOURCE: OpenStax, College Physics 2e, Section 12.3, Torricelli's Theorem.
# https://openstax.org/books/college-physics-2e/pages/12-3-the-most-general-applications-of-bernoullis-equation
# PROVENANCE: Original simplified Python adaptation, not source-provided code.
# MODEL: dh/dt = min(inflow, 0.5) - 0.1*sqrt(initial_height).
# ASSUMPTIONS: Tank area = 1 m^2. The illustrative coefficient 0.1 incorporates
# outlet area, gravity, and discharge effects; inlet limit = 0.5 m^3/s.
# The inlet limit and empty-tank branch are additions for this example.
# NUMERICS: Five 0.1 s steps. Outflow is sampled once, so this is a frozen-flow
# short-window approximation, not an update of Torricelli flow at every step.
# INPUTS: height in metres; inflow in m^3/s, physically both nonnegative.
# CRITICAL OPERATIONS: min, sqrt, and a branch. Distinct boundaries:
# inflow - 0.5 = 0; height = 0.
# EXPECTED NOMINAL RESULT: final height approximately 4.05 m.
# Compatibility tested; physical accuracy and convergence are not validated.
import math


def tank_flow_simulation(height, inflow):
    admitted_flow = min(inflow, 0.5)
    if height > 0.0:
        outflow = 0.1 * math.sqrt(height)
    else:
        outflow = 0.0

    level = height
    for step in range(5):
        level = level + 0.1 * (admitted_flow - outflow)
    return level


height = 4.0
inflow = 0.3
result = tank_flow_simulation(height, inflow)
