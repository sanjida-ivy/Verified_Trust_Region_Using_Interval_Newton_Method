import math

def conditional_sine(x, p):
    c = math.sin(x) - p
    if c >= 0:
        y = c
    else:
        y = c + 1
    return y

x = 2.0
p = 0.5
result = conditional_sine(x, p)
