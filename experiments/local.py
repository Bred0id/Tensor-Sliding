"""Воспроизвести девять проб одной кубической модели из notes/mikhail.md."""

from decimal import Decimal as D, localcontext
from pathlib import Path

from sliding import ONE, ZERO, Oracles, Problem, StageFunction, Symmetric, Vec, shifted_step


def first_accepted_shift(B, h):
    direction = Vec(D('0.6'), D('0.8'))

    def expensive(x):
        positive = max(D(0), x.x)
        value = -h * (x.x + 2 * x.y) + B * x.y**2 / 2 + positive**3 / 6
        grad = Vec(-h + positive**2 / 2, -2 * h + B * x.y)
        return value, grad, Symmetric(positive, D(0), B)

    def cheap(x):
        positive = max(D(0), direction.x * x.x + direction.y * x.y)
        return 2 * positive**2, direction * (4 * positive)

    oracles = Oracles(expensive, cheap)
    _, d, hessian = oracles.f(ZERO)
    # При ell=1 сильная выпуклость локальной задачи даёт D_i <= ||grad A(0)||.
    distance_bound = d.norm()
    model = StageFunction(Problem(oracles, ONE, D(4), distance_bound, ONE), ZERO, D(0), None)
    H = hessian.shifted(ONE)
    tau = ONE / 32
    limit = max(tau, distance_bound * (1 + distance_bound / 2))
    attempts = 0
    while True:
        attempts += 1
        s, residual = shifted_step(model, ZERO, d, H, ONE, ONE, tau)
        length = s.norm()
        if attempts == 1 and length <= 2 * tau:
            ratio = 2 * (model.gradient(s) + s).norm() / length
            assert ratio <= 1, 'Ранний возврат нарушил истинный допуск'
            return attempts, 'истинная', ratio
        ratio = (residual + s * (length - tau)).norm() / length**2
        if ratio <= ONE / 4:
            return attempts, 'кубическая', ratio
        if tau >= limit:
            raise AssertionError('Предел сдвига достигнут без сертификата')
        tau *= D(17) / 16


def main():
    notes = Path(__file__).resolve().parents[1] / 'notes/mikhail.md'
    table = set(notes.read_text(encoding='utf-8').splitlines())
    print('B       h     сдвиги  проверка   отношение')
    with localcontext() as ctx:
        ctx.prec = 64
        for B, label in ((D(0), '0'), (D('1e6'), '10^6'), (D('1e10'), '10^{10}')):
            counts = []
            for h in map(D, ('0.01', '1', '4')):
                steps, kind, ratio = first_accepted_shift(B, h)
                counts.append(str(steps))
                assert (kind == 'истинная') == (h == D('0.01'))
                threshold = D('0.063') if kind == 'истинная' else D('0.248')
                assert ratio < threshold, (kind, ratio)
                print(f'{B:6g}  {h:4g}  {steps:6}  {kind:10}  {ratio:.6f}')
            row = ' | '.join([f'${label}$', *counts])
            if f'| {row} |' not in table:
                raise AssertionError(f'В таблице рабочих заметок отсутствует строка {row}')


if __name__ == '__main__':
    main()
