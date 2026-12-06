"""Сквозной опыт. Запуск из корня: python experiments/run.py --check."""

import argparse
import csv
import io
import sys
from dataclasses import asdict
from decimal import Decimal as D, getcontext, localcontext
from pathlib import Path

from sliding import Oracles, Problem, Symmetric, Vec, direct, reverse, select_branch

HERE = Path(__file__).resolve().parent
START = Vec(D(1), D(0))
EPSILON = D("0.01")
SCALES = (3, 10, 30, 100)
PRECISION = 256
TABLE = HERE.parent / "paper/mikhail/sections/07-table.tex"


def gap(M, x):
    # Значение F-F* у наблюдателя. Решатель не получает эту функцию.
    return M * (abs(x.x)**3 + abs(x.y)**3) / 6 + (x.x + x.y)**2 / 4


def audit_point(M, x, centre, step, frozen):
    """Независимая проверка принятой точки напрямую из формул тестовой семьи."""
    with localcontext() as ctx:
        ctx.prec += 40
        displacement = x - centre
        length = displacement.norm()
        cubic = Vec(x.x * abs(x.x), x.y * abs(x.y)) * (M / 2)

        def relative_residual(linearization):
            common = (linearization.x + linearization.y) / 2
            gradient = cubic + Vec(common, common)
            residual = (gradient * step + displacement).norm()
            if length == 0:
                if residual != 0:
                    raise AssertionError("Ненулевая невязка при нулевом шаге")
                return D(0)
            return residual / length

        hpe = relative_residual(x)
        outer = relative_residual(centre) if frozen else None
        if hpe > D("0.5") or (frozen and outer > D("0.25")):
            raise AssertionError("Проверка внешнего сертификата не прошла")
        return gap(M, x), hpe, outer


def make_oracles(M):
    def expensive(x):
        u = x.x + x.y
        value = M * (abs(x.x)**3 + abs(x.y)**3) / 6 + u
        grad = Vec(1 + M * x.x * abs(x.x) / 2, 1 + M * x.y * abs(x.y) / 2)
        return value, grad, Symmetric(M * abs(x.x), D(0), M * abs(x.y))

    def cheap(x):
        u = x.x + x.y
        return u**2 / 4 - u, Vec(u / 2 - 1, u / 2 - 1)

    return Oracles(expensive, cheap)


def run_case(scale, method, early_checks):
    p = D(scale)
    M = EPSILON * p**3 * p.sqrt()
    oracle = make_oracles(M)
    problem = Problem(oracle, M, D(1), D(1), EPSILON, early_checks)
    algorithm = direct if method == "baseline" else select_branch(problem)
    history = []
    first_hit = False

    def observe(k, x, centre, step):
        nonlocal first_hit
        delta, hpe, outer = audit_point(M, x, centre, step, algorithm == reverse)
        counters = asdict(oracle.counts)
        hit = delta <= EPSILON and not first_hit
        first_hit |= hit
        old = history[-1] if history else {}
        if k != len(history) + 1 or any(v < old.get(key, 0) for key, v in counters.items()):
            raise AssertionError("Нарушен порядок точек или счётчиков")
        n2k = counters["n2"] - old.get("n2", 0)
        if algorithm == reverse and counters["n1"] - old.get("n1", 0) > 2:
            raise AssertionError("Более двух новых градиентов g на внешнем шаге")
        history.append(dict(P=scale, method=method, branch=algorithm.__name__,
                            schedule="early" if early_checks else "fixed", digits=getcontext().prec, k=k,
                            gap=f"{delta:.12E}", hpe_ratio=f"{hpe:.12E}",
                            frozen_ratio=f"{outer:.12E}" if outer is not None else "",
                            first=int(hit), final=0, n2k=n2k, **counters))

    solution = algorithm(problem, START, observe)
    last = history[-1]
    last["final"] = 1
    if gap(M, solution) > EPSILON or not first_hit:
        raise AssertionError("Заданная точность не достигнута")
    if sum(row["n2k"] for row in history) != oracle.counts.n2:
        raise AssertionError("Пошаговая сумма дорогих запросов неверна")
    if last["n2"] != oracle.counts.n2 or last["n1"] != oracle.counts.n1:
        raise AssertionError("После последней записи обнаружены дополнительные запросы")
    if algorithm == reverse and (last["k"] > 29 or last["n1"] > 58):
        raise AssertionError("Нарушен внешний бюджет")
    if method == "switch" and (algorithm == reverse) != (scale >= 10):
        raise AssertionError("Неверное переключение ветвей")
    return history


def all_runs(scales, early_checks):
    rows = []
    for p in scales:
        base = run_case(p, "baseline", early_checks)
        switch = run_case(p, "switch", early_checks)
        if p < 10:
            if [dict(r, method="switch") for r in base] != switch:
                raise AssertionError("При P<G обе программы должны совпасть")
        rows.extend(base)
        rows.extend(switch)
    return rows


def serialize(rows):
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=rows[0], lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue()


def summary(rows):
    for row in rows:
        if row["first"] or row["final"]:
            phase = "first" if row["first"] else "final"
            print(f'{row["P"]:3} {row["method"]:8} {row["branch"]:7} {row["schedule"]:5} {phase:5} '
                  f'{row["k"]:2} {D(row["gap"]):.4E} {row["n2"]:5} {row["n1"]:7} {row["systems"]:7}')


def article_table(rows):
    def integer(number):
        return f"{number:,}".replace(",", r"\,")

    lines = [
        "% Generated by experiments/run.py --write",
        r"\begin{tabular}{r l r r r r r}",
        r"\toprule",
        r"$P$ & Вложение & $k$ & $F(y_k)-F^\star$ & $N_2$ & $N_1$ & $S_{\rm lin}$ \\",
    ]
    for checkpoint, title in [("first", "Первая принятая точка с разрывом до $0.01$"),
                              ("final", "После всех предписанных внешних шагов")]:
        lines.extend([r"\midrule", r"\multicolumn{7}{l}{\itshape " + title + r"} \\"])
        for r in rows:
            if not r[checkpoint] or r["schedule"] != "fixed":
                continue
            if r["P"] < 10 and r["method"] == "switch":
                continue
            method = "обе схемы" if r["P"] < 10 else (
                "прямое" if r["branch"] == "direct" else "обратное")
            mantissa, exponent = f"{D(r['gap']):.2E}".split("E")
            delta = rf"${mantissa}\cdot10^{{{int(exponent)}}}$"
            fields = [str(r["P"]), method, str(r["k"]), delta]
            fields.extend(f"${integer(r[key])}$" for key in ("n2", "n1", "systems"))
            lines.append(" & ".join(fields) + r" \\")
    lines.extend([r"\bottomrule", r"\end{tabular}"])
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--check", action="store_true", help="сверить CSV и таблицу статьи")
    group.add_argument("--write", action="store_true", help="обновить CSV и таблицу статьи")
    parser.add_argument("--precision", type=int, default=PRECISION, help="десятичных значащих цифр")
    parser.add_argument("--scales", nargs="+", type=int, default=list(SCALES))
    parser.add_argument("--early-checks", action="store_true", help="проверять сертификаты после блоков и стадий")
    args = parser.parse_args()
    if args.precision < 16 or any(p <= 0 for p in args.scales):
        parser.error("нужны положительные P и хотя бы 16 цифр")
    if (args.check or args.write) and (tuple(args.scales) != SCALES or args.precision != PRECISION or args.early_checks):
        parser.error("проверка и запись используют параметры эталонного опыта")
    with localcontext() as ctx:
        ctx.prec = args.precision
        rows = all_runs(args.scales, args.early_checks)
        if args.check or args.write:
            rows.extend(all_runs([30], True))  # Контроль досрочных сертификатов.
    print("  P method   branch  mode  phase  k        gap    N2      N1   S_lin")
    summary(rows)
    result = HERE / "results.csv"
    content = serialize(rows)
    if args.write:
        result.write_bytes(content.encode())
        TABLE.write_bytes(article_table(rows).encode())
    elif args.check:
        if result.read_text(encoding="utf-8") != content:
            sys.exit("Числа отличаются от сохранённого протокола")
        if TABLE.read_text(encoding="utf-8") != article_table(rows):
            sys.exit("Таблица статьи отличается от протокола")
        print(f"Проверено внешних точек: {len(rows)}")


if __name__ == "__main__":
    main()
