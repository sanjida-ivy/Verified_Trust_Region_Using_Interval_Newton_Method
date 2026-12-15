import math

def conditional_sine(x, p):
    while True:
        c = math.sin(x) - p

        if c > 0:
            y = 1/c + min(3, 2*c)
        else:
            y = abs(c)

        if y > 3.3:
            break

        x += 0.1

    return y

x = 2.0
p = 0.5

result = conditional_sine(x, p)
print(result)
