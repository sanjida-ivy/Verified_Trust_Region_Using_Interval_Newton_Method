# WHAT: A vertically bouncing ball under gravity, with inelastic ground impacts.
# MODEL SOURCE: MathWorks, "Simulation of Bouncing Ball".
# https://www.mathworks.com/help/simulink/slref/simulation-of-a-bouncing-ball.html
# SOURCE EQUATIONS: dh/dt = v; dv/dt = -g; at h=0, v_after = -e*v_before.
# PROVENANCE: Original scalar Python adaptation of the documented physical
# model, not copied MATLAB code and not the Simulink solver implementation.
# INPUTS: h0 (m), v0 (m/s, positive upward), restitution (dimensionless),
# gravity (m/s^2). Physical assumptions: h0 >= 0, 0 < restitution <= 1,
# gravity > 0. No aerodynamic drag; stationary horizontal ground at h=0.
# NUMERICS: Twenty 0.05 s steps (1 s total). Exact constant-gravity motion
# within each step. If ground is crossed, solve for impact time using the
# quadratic formula, reset velocity, and advance through the remaining time.
# LIMIT: At most one impact per step; suitable for the supplied nominal case.
# Not a general solver for rapid repeated impacts or eventual resting contact.
# CRITICAL OPERATIONS: impact branch, sqrt, division by gravity, final abs.
# Loop iterations generate multiple boundary equations. Graph compatibility
# does not imply a square or solvable joint boundary system.
# NOMINAL: h0=1, v0=0, restitution=0.8, gravity=9.81; one impact within 1 s.
import math


def bouncing_ball_simulation(h0, v0, restitution, gravity):
    height = h0
    velocity = v0
    dt = 0.05
    impacts = 0.0

    for step in range(20):
        trial_height = height + velocity * dt - 0.5 * gravity * dt * dt
        if trial_height >= 0.0:
            height = trial_height
            velocity = velocity - gravity * dt
        else:
            radicand = velocity * velocity + 2.0 * gravity * height
            impact_time = (velocity + math.sqrt(radicand)) / gravity
            impact_velocity = velocity - gravity * impact_time
            rebound_velocity = -restitution * impact_velocity
            remaining = dt - impact_time
            height = rebound_velocity * remaining - 0.5 * gravity * remaining * remaining
            velocity = rebound_velocity - gravity * remaining
            impacts = impacts + 1.0

    final_speed = abs(velocity)
    return height, velocity, final_speed, impacts


h0 = 1.0
v0 = 0.0
restitution = 0.8
gravity = 9.81
result = bouncing_ball_simulation(h0, v0, restitution, gravity)
