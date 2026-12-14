# Lumped thermal model: ambient = 20 C, heat-loss coefficient = 2 W/K.
# Heater selection is sampled initially and held for five Euler steps.
# Model reference: https://math.libretexts.org/Bookshelves/Calculus/Calculus_%28OpenStax%29/08%3A_Introduction_to_Differential_Equations/8.03%3A_Separable_Equations
def thermal_simulation(temperature, capacity):
    dt = 0.1
    initial_error = abs(temperature - 20.0)
    if temperature < 20.0:
        heater = 100.0
    else:
        heater = 0.0

    for step in range(5):
        heat_loss = 2.0 * (temperature - 20.0)
        rate = (heater - heat_loss) / capacity
        temperature = temperature + dt * rate
    return temperature, initial_error


temperature = 18.0
capacity = 10.0
result = thermal_simulation(temperature, capacity)
