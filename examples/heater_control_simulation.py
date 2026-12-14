# WHAT: A heated object exchanges heat with a 20 C environment.
# PHYSICAL BASIS: Newton's law of cooling plus a heating input.
# SOURCE: OpenStax Calculus, Section 8.3, Separable Equations (LibreTexts copy).
# https://math.libretexts.org/Bookshelves/Calculus/Calculus_%28OpenStax%29/08%3A_Introduction_to_Differential_Equations/8.03%3A_Separable_Equations
# PROVENANCE: Original simplified Python adaptation, not source-provided code.
# MODEL: capacity*dT/dt = heater - 2*(T-20).
# ASSUMPTIONS: Uniform object temperature, constant thermal capacity (J/K),
# heat-transfer coefficient = 2 W/K; proportional gain = 10 W/K.
# The nonnegative controller max(20-initial_temperature, 0) and branch are
# additions to the source cooling model. Heater power is held for the run.
# NUMERICS: Explicit Euler, five 0.1 s steps; heat loss is updated each step.
# INPUTS: temperature in degrees C; capacity in J/K, physically positive.
# CRITICAL OPERATIONS: max, abs, division, and a branch. Distinct boundaries:
# 20 - temperature = 0; capacity = 0.
# EXPECTED NOMINAL RESULT: (19.1529504384 C, 2.0 C initial absolute error).
# Compatibility tested; physical accuracy and convergence are not validated.
def heater_control_simulation(temperature, capacity):
    error = 20.0 - temperature
    initial_error = abs(error)
    demand = max(error, 0.0)
    if error > 0.0:
        heater = 10.0 * demand
    else:
        heater = 0.0

    for step in range(5):
        heat_loss = 2.0 * (temperature - 20.0)
        temperature = temperature + 0.1 * (heater - heat_loss) / capacity
    return temperature, initial_error


temperature = 18.0
capacity = 10.0
result = heater_control_simulation(temperature, capacity)
