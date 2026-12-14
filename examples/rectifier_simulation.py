# WHAT: An ideal full-wave rectifier followed by a resistor-capacitor filter.
# PHYSICAL BASIS: Ideal rectification takes absolute voltage; RC charging
# obeys current = (rectified_voltage - capacitor_voltage)/resistance.
# SOURCE 1: James M. Fiore, Operational Amplifiers and Linear Integrated
# Circuits, Section 7.2, Precision Rectifiers (absolute-value behavior).
# https://eng.libretexts.org/Bookshelves/Electrical_Engineering/Electronics/Operational_Amplifiers_and_Linear_Integrated_Circuits_-_Theory_and_Application_%28Fiore%29/07%3A_Nonlinear_Circuits/7.02%3A_Precision_Rectifiers
# SOURCE 2: OpenStax, University Physics Volume 2, Section 10.5, RC Circuits.
# https://openstax.org/books/university-physics-volume-2/pages/10-5-rc-circuits
# PROVENANCE: Original simplified combination of these concepts, not copied
# code or a reproduction of a specific circuit in either source.
# MODEL: C*dVc/dt = (abs(source_voltage)-Vc)/resistance, with C = 0.1 F.
# ASSUMPTIONS: Constant source for this window; ideal rectification, no diode
# drops or loading, initially uncharged capacitor. Polarity is an output flag.
# This is charging from a rectified sample, not a full AC ripple simulation.
# NUMERICS: Explicit Euler, five 0.01 s steps; 10.0 below equals 1/C.
# INPUTS: source_voltage in volts; resistance in ohms, physically positive.
# CRITICAL OPERATIONS: abs, division, and a branch. Distinct boundaries:
# source_voltage = 0; resistance = 0.
# EXPECTED NOMINAL RESULT: (0.2450497505 V, -1.0 initial polarity flag).
# Compatibility tested; physical accuracy and convergence are not validated.
def rectifier_simulation(source_voltage, resistance):
    rectified = abs(source_voltage)
    if source_voltage >= 0.0:
        polarity = 1.0
    else:
        polarity = -1.0

    capacitor_voltage = 0.0
    for step in range(5):
        current = (rectified - capacitor_voltage) / resistance
        capacitor_voltage = capacitor_voltage + 0.01 * current * 10.0
    return capacitor_voltage, polarity


source_voltage = -5.0
resistance = 10.0
result = rectifier_simulation(source_voltage, resistance)
