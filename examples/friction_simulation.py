# Simplified Coulomb friction under a fixed normal load: five time steps.
# Friction direction is sampled initially; use a window before velocity reversal.
# Model reference: https://doc.modelica.org/Modelica%204.0.0/Resources/helpWSM/Modelica/Modelica.Mechanics.Translational.Components.SupportFriction.html
def friction_simulation(v, mass):
    dt = 0.1
    initial_speed = abs(v)
    if v > 0:
        friction = -2.0
    elif v < 0:
        friction = 2.0
    else:
        friction = 0.0

    acceleration = friction / mass
    position = 0.0
    for step in range(5):
        position = position + v * dt + 0.5 * acceleration * dt * dt
        v = v + acceleration * dt
    return position, v, initial_speed


v = 3.0
mass = 2.0
result = friction_simulation(v, mass)
