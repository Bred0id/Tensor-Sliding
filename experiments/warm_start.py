from math import sqrt

a = (sqrt(6 / 7), sqrt(6 / 5))
b = ((sqrt(46) - 2) / 7, (sqrt(34) - 2) / 5)

print(f"g_A: [{a[0]:.6f}, {a[1]:.6f}]")
print(f"g_B: [{b[0]:.6f}, {b[1]:.6f}]")
assert b[1] < a[0], "Интервалы пересекаются"
print("Интервалы не пересекаются")
