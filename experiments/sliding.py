"""Две схемы статьи, специализация линейной алгебры на размерность два."""

from dataclasses import dataclass
from decimal import Decimal as D, ROUND_CEILING
from functools import cache


@dataclass(frozen=True, slots=True)
class Vec:
    x: D
    y: D

    def __add__(self, other):
        return Vec(self.x + other.x, self.y + other.y)

    def __sub__(self, other):
        return Vec(self.x - other.x, self.y - other.y)

    def __mul__(self, scale):
        return Vec(self.x * scale, self.y * scale)

    def __truediv__(self, scale):
        return Vec(self.x / scale, self.y / scale)

    def norm(self):
        return (self.x * self.x + self.y * self.y).sqrt()


ZERO = Vec(D(0), D(0))
ONE = D(1)


def stage_length(scale):
    return ceil(scale ** (D(2) / 7))


def ceil(value):
    return int(value.to_integral_value(rounding=ROUND_CEILING))


@dataclass(frozen=True, slots=True)
class Symmetric:
    xx: D
    xy: D
    yy: D

    def apply(self, v):
        return Vec(self.xx * v.x + self.xy * v.y, self.xy * v.x + self.yy * v.y)

    def shifted(self, shift):
        return Symmetric(self.xx + shift, self.xy, self.yy + shift)


@dataclass
class Counts:
    n2: int = 0
    n1: int = 0
    systems: int = 0
    factors: int = 0
    shifts: int = 0
    rejected_shifts: int = 0
    rejected_models: int = 0
    rejected_radii: int = 0


class Factor:
    """Одно LDLᵀ-разложение и фактически выполненные решения с его факторами."""

    def __init__(self, matrix, counts):
        self.d1 = matrix.xx
        if self.d1 <= 0:
            raise ArithmeticError("Первая диагональ LDL должна быть положительной")
        self.lower = matrix.xy / self.d1
        self.d2 = matrix.yy - self.lower * matrix.xy
        if self.d2 <= 0:
            raise ArithmeticError("Вторая диагональ LDL должна быть положительной")
        self.counts = counts
        counts.factors += 1

    def solve(self, rhs):
        self.counts.systems += 1
        y = (rhs.y - self.lower * rhs.x) / self.d2
        return Vec(rhs.x / self.d1 - self.lower * y, y)


class Oracles:
    """Счётчики на границе чёрных ящиков. Ключ кеша — сама точка без округления."""

    def __init__(self, expensive, cheap):
        self.counts = counts = Counts()

        @cache
        def full_f(point):
            counts.n2 += 1
            return expensive(point)  # значение, градиент, гессиан

        @cache
        def first_g(point):
            counts.n1 += 1
            return cheap(point)      # значение, градиент

        self.f = full_f
        self.g = first_g


@dataclass(frozen=True)
class Problem:
    oracles: Oracles
    M: D
    Lg: D
    radius: D
    epsilon: D
    early_checks: bool = False


@dataclass(frozen=True)
class StageFunction:
    problem: Problem
    anchor: Vec
    mu: D
    slope: Vec | None  # None для F, иначе сохранённый градиент g в anchor

    def known_gradient(self, x):
        if self.slope is None:
            return ZERO
        return self.slope + (x - self.anchor) * self.mu

    def gradient(self, x):
        oracle = self.problem.oracles
        grad_f = oracle.f(x)[1]
        if self.slope is None:
            return grad_f + oracle.g(x)[1]
        return grad_f + self.known_gradient(x)


class TrialLimit(Exception):
    """Исчерпан предел моделей на стадию или сдвигов на одну модель."""


def shifted_step(fun, x, d, H, nu, ell, tau):
    """Вернуть s и градиент B_tau(s) после проверки относительного допуска."""
    oracle = fun.problem.oracles
    L = fun.problem.Lg if fun.slope is None else D(0)
    shifted = H.shifted(tau)
    if L == 0:
        linear = d if fun.slope is not None else d + oracle.g(x)[1]
        s = Factor(shifted, oracle.counts).solve(linear * -1)
        residual = linear + shifted.apply(s)
        if residual.norm() > s.norm() / (4096 * ell):
            raise ArithmeticError("Невязка сдвинутой системы превышает допуск")
        return s, residual

    factor = Factor(shifted.shifted(L), oracle.counts)

    def proximal(u):
        return factor.solve(u * L - d - oracle.g(x + u)[1])

    iterations = ceil(4 * (1 + L / (nu + tau)).sqrt())
    blocks = 0
    while 2**blocks < 8 + 65536 * ell * L:
        blocks += 1
    w = ZERO
    for block in range(1, blocks + 1):
        y = w
        theta = ONE
        for _ in range(iterations):
            next_w = proximal(y)
            next_theta = (1 + (1 + 4 * theta * theta).sqrt()) / 2
            y = next_w + (next_w - w) * ((theta - 1) / next_theta)
            w, theta = next_w, next_theta
        if block < blocks and not fun.problem.early_checks:
            continue
        # При неуспехе следующий блок стартует из w.
        s = proximal(w)
        residual = d + shifted.apply(s) + oracle.g(x + s)[1]
        if residual.norm() <= s.norm() / (4096 * ell):
            return s, residual
    raise ArithmeticError("Блоки FISTA исчерпаны до выполнения допуска")


def proximal_task(fun, centre, ell, models_left):
    """Сертификат ell ||grad A(u)|| <= ||u-centre||/2, включая неудачные модели."""
    problem = fun.problem
    oracle = problem.oracles
    counts = oracle.counts
    nu = fun.mu + 1 / ell
    first_shift = 1 / (32 * ell)
    dmax = 168 * problem.radius
    last_shift = max(first_shift, problem.M * dmax * (1 + problem.M * ell * dmax / 2))
    x = centre
    for used in range(1, models_left + 1):
        _, grad_f, hessian = oracle.f(x)
        qgrad = fun.known_gradient(x)
        d = grad_f + qgrad + (x - centre) / ell
        H = hessian.shifted(nu)
        b = d if fun.slope is not None else d + oracle.g(x)[1]
        if b == ZERO:
            return x, fun.gradient(x), used
        tau = first_shift
        while True:
            counts.shifts += 1
            s, shifted_residual = shifted_step(fun, x, d, H, nu, ell, tau)
            norm_s = s.norm()
            early = tau == first_shift and problem.M * norm_s <= 2 * tau
            cubic = shifted_residual + s * (problem.M * norm_s - tau)
            if early or cubic.norm() <= problem.M * norm_s**2 / 4:
                break
            counts.rejected_shifts += 1
            if tau >= last_shift:
                raise TrialLimit("сетка сдвигов")
            tau *= D(17) / 16

        u = x + s
        grad = fun.gradient(u)
        true_residual = grad + (u - centre) / ell
        if ell * true_residual.norm() <= (u - centre).norm() / 2:
            return u, grad, used
        if early or norm_s == 0:
            raise ArithmeticError("Не выполнен сертификат раннего возврата")
        counts.rejected_models += 1
        x = x - true_residual / (problem.M * norm_s)
    raise TrialLimit("модели стадии")


def accelerated_stage(fun, start, xi, steps, observe=None):
    """Одна стадия с весами omega_i, включая её общий предел построений."""
    u = v = start
    S = D(0)
    limit = ceil((1 + 12 * D(3).sqrt() * (D(7) / 2)**2) * steps)
    for i in range(1, steps + 1):
        weight = xi * i**2 * D(i).sqrt()
        next_S = S + weight
        centre = v + (u - v) * (S / next_S)
        u, grad, used = proximal_task(fun, centre, weight**2 / next_S, limit)
        limit -= used
        v = v - grad * weight
        S = next_S
        if observe is not None:
            observe(i, u, centre, weight**2 / next_S)
    return u, grad


def direct(problem, start, observe):
    xi = min(1 / (problem.M * problem.radius), problem.radius**2 / problem.epsilon)
    m = stage_length(7 * problem.radius**2 / (4 * xi * problem.epsilon))
    fun = StageFunction(problem, start, D(0), None)
    return accelerated_stage(fun, start, xi, m, observe)[0]


def reverse_prox(fun, lam, initial_grad):
    problem = fun.problem
    oracle = problem.oracles
    z = fun.anchor

    def newton(w, grad):
        return Factor(oracle.f(w)[2].shifted(1 / lam), oracle.counts).solve(grad * -1)

    def accepted(w, grad):
        return lam * grad.norm() <= (w - z).norm() / 4

    zeta = 1 + 6 * problem.M * lam * problem.radius
    lower = newton(z, initial_grad).norm() / zeta
    target = lower / (32 * zeta**3)
    rho = lower
    while True:
        w = z
        r = rho
        try:
            while True:
                xi = min(1 / (problem.M * r), 14 * lam)
                m = max(1, stage_length(14 * problem.M * lam * r))
                w, grad = accelerated_stage(fun, w, xi, m)
                # Уже известный истинный градиент h, без вызова g внутри.
                if problem.early_checks and accepted(w, grad):
                    return w
                if r / 2 <= target:
                    y = w + newton(w, grad)
                    if accepted(y, fun.gradient(y)):
                        return y
                    break
                r /= 2
        except TrialLimit:
            pass
        oracle.counts.rejected_radii += 1
        if rho >= zeta**3 * lower:
            raise ArithmeticError("Сертификат не достигнут на заведомо достаточном радиусе")
        rho *= 2


def reverse(problem, start, observe):
    lam = 1 / (4 * max(problem.Lg, problem.epsilon / problem.radius**2))
    K = ceil((2 * problem.radius**2 / (lam * problem.epsilon)).sqrt())
    oracle = problem.oracles
    A = D(0)
    v = y = start
    for k in range(1, K + 1):
        a = (lam + (lam**2 + 4 * lam * A).sqrt()) / 2
        z = v + (y - v) * (A / (A + a))
        fun = StageFunction(problem, z, 1 / lam, oracle.g(z)[1])
        initial_grad = fun.gradient(z)
        if initial_grad == ZERO:
            observe(k, z, z, lam)
            return z
        y = reverse_prox(fun, lam, initial_grad)
        grad = oracle.f(y)[1] + oracle.g(y)[1]
        v = v - grad * a
        A += a
        observe(k, y, z, lam)
    return y


def select_branch(problem):
    """Сравнение G <= P без обратного возведения округлённого M в степень 2/7."""
    G = (problem.Lg * problem.radius**2 / problem.epsilon).sqrt()
    boundary = problem.epsilon * G**3 * G.sqrt() / problem.radius**3
    return reverse if problem.M >= boundary else direct
