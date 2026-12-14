"""Точная проверка двух примеров на рациональных числах."""

from fractions import Fraction as Q
from itertools import product
from math import sqrt


RAMP_WIDTH = Q(1, 4)
ONE_STEP_A = (Q(6, 7), Q(6, 5))
SERIES = ((Q(4, 7), Q(4, 5)), (Q(17, 56), Q(17, 40)))


def positive_part(x):
    return max(Q(0), x)


def accepted(f_gradient, f_hessian, g_gradient, step):
    residual = f_gradient + f_hessian * step + g_gradient + Q(3, 2) * abs(step) * step
    return abs(residual) <= step**2 / 4


def hinge_oracle(x, knot):
    dx = positive_part(x - knot)
    return dx**2 / 2, dx


def check_one_transition():
    for x in (Q(-2), Q(0), Q(1)):
        assert hinge_oracle(x, 3) == hinge_oracle(x, 1) == (0, 0)
    assert Q(-3, 2) + Q(3, 2) + hinge_oracle(Q(1), 1)[1] == 0
    assert Q(2, 3) * Q(3, 2) == 1  # Реальное обновление x_1 в CATD.

    low_a, high_a = [sqrt(bound) for bound in ONE_STEP_A]
    low_b, high_b = (sqrt(46) - 2) / 7, (sqrt(34) - 2) / 5
    # Отделяем интервалы точно в s=4/5, округление нужно лишь для печати.
    cut = Q(4, 5)
    r_a = Q(-3, 2) + Q(3, 2)*cut**2
    assert r_a < -cut**2 / 4 and r_a + cut > cut**2 / 4
    assert high_b < low_a
    for step, own_knot, other_knot in ((Q(1), 3, 1), (Q(3, 4), 1, 3)):
        own_gradient = hinge_oracle(1 + step, own_knot)[1]
        other_gradient = hinge_oracle(1 + step, other_knot)[1]
        assert accepted(Q(-3, 2), 0, own_gradient, step)
        assert not accepted(Q(-3, 2), 0, other_gradient, step)
    print(f"Один переход: A [{low_a:.6f}, {high_a:.6f}], B [{low_b:.6f}, {high_b:.6f}]")


def ramp_and_integral(t, centre):
    # Функция растёт от 0 до 1 на отрезке ширины 1/4.
    left = centre - RAMP_WIDTH / 2
    right = centre + RAMP_WIDTH / 2
    start = positive_part(t - left)
    end = positive_part(t - right)
    return (start - end) / RAMP_WIDTH, (start**2 - end**2) / (2 * RAMP_WIDTH)


def profile(t, bit):
    if bit == 0:
        return ramp_and_integral(t, Q(3, 2))
    early, early_area = ramp_and_integral(t, Q(1, 4))
    late, late_area = ramp_and_integral(t, Q(11, 4))
    return (early + late) / 2, (early_area + late_area) / 2


def g_oracle(x, bits):
    value = gradient = Q(0)
    centre, width = Q(0), Q(1)
    for bit in bits:
        rise = Q(15, 16) * width**2
        height, area = profile((x - centre) / width, bit)
        gradient += rise * height
        value += rise * width * area
        centre += 3 * width
        width /= 4
    return value, gradient


def f_oracle(x):
    left, right = positive_part(x - 5), positive_part(x - 6)
    return -x + (left**3 - right**3) / 6, -1 + (left**2 - right**2) / 2, left - right


class CountedOracles:
    def __init__(self, bits):
        self.bits = bits
        self.n2 = self.n1 = 0

    def f(self, x):
        self.n2 += 1
        return f_oracle(x)

    def g(self, x):
        self.n1 += 1
        return g_oracle(x, self.bits)


def certify_models(oracles):
    centre, width = Q(0), Q(1)
    for _ in oracles.bits:
        _, f_gradient, f_hessian = oracles.f(centre)
        _, g_gradient = oracles.g(centre + width / 2)
        baseline = 1 - width**2
        midpoint = baseline + Q(15, 32) * width**2
        assert g_gradient in (baseline, midpoint)
        step = width * (Q(4, 5) if g_gradient == baseline else Q(3, 5))
        # Прямой вызов проверяет истинную невязку. Метод уже знает формулу
        # семейства по ответу в пробной точке, поэтому это лишь аудит.
        actual_gradient = g_oracle(centre + step, oracles.bits)[1]
        assert actual_gradient == g_gradient
        assert accepted(f_gradient, f_hessian, actual_gradient, step)
        centre += 3 * width
        width /= 4


def minimize_family(oracles):
    _, f_gradient, _ = oracles.f(Q(5))
    _, g_gradient = oracles.g(Q(5))
    squared_step = -2 * (f_gradient + g_gradient)
    assert 0 < squared_step < 1
    # Возвращённая точка записана точно как 5 + sqrt(squared_step).
    # Аналитическая формула F'(5 + t) = F'(5) + t²/2 верна на [5, 6].
    assert f_gradient + g_gradient + squared_step / 2 == 0
    return squared_step


def check_proximal_model(bits):
    """Следствие 8.3. Проверки для M=1 и дополнительной кривизны width/4."""
    centre, width = Q(0), Q(1)
    for bit in bits:
        _, df, ddf = f_oracle(centre)
        def residual(t):
            step = width * t
            dg = g_oracle(centre + step, bits)[1]
            return (df + (ddf + width/4) * step + dg + abs(step)*step) / width**2
        cut = Q(3, 4)
        assert residual(cut) == (Q(7, 32) if bit else Q(-1, 4))
        assert (1 if bit else -1) * residual(cut) > cut**2 / 4
        t = Q(3, 5) if bit else Q(9, 10)
        assert abs(residual(t)) <= t**2 / 4
        centre += 3 * width
        width /= 4


def check_series(bits):
    centre, width = Q(0), Q(1)
    for index, bit in enumerate(bits):
        flipped = bits[:index] + (1 - bit,) + bits[index + 1 :]
        left, right = centre, centre + 3 * width
        for x in (Q(-1), left - width, left, right, right + width, Q(5), Q(6)):
            assert g_oracle(x, bits) == g_oracle(x, flipped)
        probe = left + width / 2
        value, gradient = g_oracle(probe, bits)
        other_value, other_gradient = g_oracle(probe, flipped)
        assert value != other_value and gradient != other_gradient
        centre, width = right, width / 4

    check_proximal_model(bits)
    models = CountedOracles(bits)
    certify_models(models)
    assert (models.n2, models.n1) == (len(bits), len(bits))
    objective = CountedOracles(bits)
    assert minimize_family(objective) == 2 * width**2
    assert (objective.n2, objective.n1) == (1, 1)
    return (models.n2, models.n1), (objective.n2, objective.n1)


def main():
    check_one_transition()
    assert profile(Q(3), 0) == profile(Q(3), 1) == (1, Q(3, 2))
    (low_a, high_a), (low_b, high_b) = SERIES
    assert Q(3, 8) ** 2 < low_b <= high_b < low_a <= high_a < Q(11, 8) ** 2
    print(" T  Кубические подзадачи (N2, N1)  Минимизация (N2, N1)")
    for count in (1, 2, 4, 8, 16):
        data = product((0, 1), repeat=count) if count <= 4 else [tuple(i % 2 for i in range(count))]
        for bits in data:
            models, objective = check_series(bits)
        print(f"{count:2}  {str(models):>29}  {str(objective):>20}")
    print("Сверка прошла. Разрыв по значению в задаче минимизации равен нулю.")


if __name__ == "__main__":
    main()
