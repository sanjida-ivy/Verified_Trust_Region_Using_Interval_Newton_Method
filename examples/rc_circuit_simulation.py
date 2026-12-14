# RC circuit: C = 0.1 F, charging/discharging selected at the initial sample.
# Integrate dV/dt = (supply - V)/(R*C) using five Euler steps.
# Model reference: https://openstax.org/books/university-physics-volume-2/pages/10-5-rc-circuits
def rc_circuit_simulation(voltage, resistance):
    dt = 0.01
    initial_error = abs(voltage - 5.0)
    if voltage < 5.0:
        supply = 10.0
    else:
        supply = 0.0

    for step in range(5):
        current = (supply - voltage) / resistance
        voltage = voltage + dt * current * 10.0
    return voltage, initial_error


voltage = 2.0
resistance = 10.0
result = rc_circuit_simulation(voltage, resistance)
