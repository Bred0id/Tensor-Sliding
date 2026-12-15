"""Проверка собранного комплекта по тексту PDF, программе и таблице эксперимента."""

import csv
import math
import re
import subprocess
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PDF = Path(sys.argv[1])


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def compact(text):
    return "".join(c for c in unicodedata.normalize("NFKC", text) if c.isalnum()).lower()


def pages(stem, mode="-layout"):
    raw = subprocess.check_output(
        ["pdftotext", mode, str(PDF / f"{stem}.pdf"), "-"], encoding="utf-8"
    )
    require("??" not in raw and "\ufffd" not in raw, f"Проверьте символы и ссылки в {stem}")
    return [compact(p) for p in raw.split("\f") if p.strip()]


def seconds(stamp):
    m, s = map(int, stamp.split(":"))
    require(0 <= s < 60, f"Некорректное время {stamp}")
    return 60 * m + s


article, slides, speech = pages("main"), pages("slides"), pages("speech")
# В таблице с несколькими колонками -layout может вставить между частями
# перенесённого слова всю соседнюю колонку. Сверяем также порядок отрисовки.
reading_order = pages("slides", "-raw")
require(len(slides) == len(reading_order), "Нарушен порядок страниц")
slides = [layout + "|" + raw for layout, raw in zip(slides, reading_order)]
paper = "".join(article)
speakers = ("Михаил Ходырев", "Андрей Коротченко")
for author in speakers:
    require(all(compact(author) in doc[0] for doc in (article, slides, speech)),
            f"Пропущен автор {author}")
for phrase in ("Теорема 6.1 (Раздельные оценки)", "Лемма 8.1 (Два несовместимых ответа)",
               "Теорема 8.2 (Запросы для заданных центров)", "Следствие 8.3 (Квадратичный штраф",
               "Вклад авторов", "On the Optimal Combination of Tensor Optimization Methods"):
    require(compact(phrase) in paper, f"В статье нет фрагмента {phrase}")

program = (ROOT / "talk/program.tex").read_text(encoding="utf-8")
lines = (ROOT / "talk/lines.tex").read_text(encoding="utf-8")
slots = [re.findall(r"\{([^{}]+)\}", row) for row in program.splitlines() if row.startswith(r"\slot")]
cues = re.findall(r"\\cue\{(\d+)\}", lines)
# Реплики и ремарки сверяем с PDF в порядке чтения. В хронометраж входят
# только реплики и необязательное пояснение. В формулах возможны индексы в скобках.
main_speech, _, reserve = lines.partition(r"\begin{reserve}")
sections = re.split(r"\\cue\{\d+\}", main_speech)[1:]
fragment = re.compile(r"\\(say|analogy|point)\{((?:[^{}]|\{[^{}]*\})+)\}")
speeches = [fragment.findall(part) for part in sections]
extra_slide = fragment.findall(reserve)
require(sum(map(len, speeches)) + len(extra_slide) ==
        sum(lines.count("\\" + tag + "{") for tag in ("say", "analogy", "point")),
        "Не все реплики и подсказки удалось прочитать")


def word_count(text):
    # Даты и формулу из заглавия Нестерова произносим целиком.
    for symbol, spoken in (("1983", "тысяча девятьсот восемьдесят третьего"),
                           ("2006", "две тысячи шестого"), ("2009", "две тысячи девятого"),
                           ("2013", "две тысячи тринадцатого"), ("2020", "две тысячи двадцатого"),
                           ("2022", "две тысячи двадцать второго"),
                           ("$O(1/k^2)$", "о большое от единицы на ка в квадрате")):
        text = text.replace(symbol, spoken)
    return len(re.findall(r"[A-Za-zА-Яа-яЁё]+|[0-9]+", text))


require(len(slides) - 1 == len(slots) == len(cues) == len(speeches) == 16, "Разошлись слайды и реплики")
for phrase in ("Известные методы и вклад работы", "Тензорный слайдинг", "Два требования к результату"):
    require(compact(phrase) in slides[-1], f"Слайд сравнения: отсутствует {phrase}. Извлечено: {reading_order[-1]}")

# Во время показа на экране видны только отсылки к нашей статье.
# Полные названия источников должны звучать в репликах, а не только в сносках.
screen = "".join(slides)
urls = subprocess.check_output(["pdfinfo", "-url", str(PDF / "slides.pdf")], encoding="utf-8")
for url in re.findall(r"https?://\S+", urls):
    require(url.endswith("/Tensor-Sliding/blob/main/TensorSliding-paper.pdf"),
            f"Проверьте внешнюю ссылку в презентации: {url}")
for number, surname, year, title in (
        (3, "Ковалёва", "2022", "The First Optimal Acceleration of High-Order Methods"),
        (3, "Нестерова", "1983", "Метод решения задачи выпуклого программирования"),
        (3, "Камзолова", "2020", "On the Optimal Combination of Tensor Optimization Methods"),
        (4, "Монтейру", "2013", "An Accelerated Hybrid Proximal Extragradient Method"),
        (5, "Поляка", "2006", "Cubic regularization of Newton method"),
        (6, "Иванова", "2022", "Oracle Complexity Separation in Convex Optimization"),
        (7, "Бека", "2009", "A Fast Iterative Shrinkage-Thresholding Algorithm")):
    spoken = compact(" ".join(t for tag, t in speeches[number - 1] if tag == "say"))
    require(all(compact(s) in spoken for s in (surname, year, title)),
            f"Проверьте устную ссылку на работу «{title}» в репликах к слайду {number}")
    require(compact(title) not in screen, f"Название работы осталось на слайде: {title}")
require(len(speech) == 4, "Для каждого докладчика нужны две страницы по четыре слайда")
for index, page in enumerate(speech):
    first = 4 * index + 1
    last_slide = first + 3
    headline = speakers[index // 2] + f" Слайды {first}–{last_slide}"
    require(compact(headline) in page, f"Неверная шапка на странице {index + 1} текста")
    require(compact("Источники по слайдам") in page, f"Пропущены источники на странице {index + 1}")
require(compact("Слайд 17") in speech[-1] and extra_slide and
        compact(" ".join(phrase for _, phrase in extra_slide)) in speech[-1],
        "Проверьте подсказки и ответ для резервного слайда")
for n, parts in enumerate([*speeches, extra_slide], 1):
    require(any(tag == "point" for tag, _ in parts), f"Нет подсказок для слайда {n}")
    require(all(j > 0 and parts[j - 1][0] == "say" for j, (tag, _) in enumerate(parts) if tag == "point"),
            f"Подсказка должна следовать за репликой на слайде {n}")

counts, extras, durations, last = [0, 0], [0, 0], [0, 0], 0
for i, ((n, author, start, stop, title, ref), cue, parts) in enumerate(zip(slots, cues, speeches)):
    require(any(tag == "say" for tag, _ in parts), f"Пропущена речь для слайда {n}")
    printed = " ".join(phrase for _, phrase in parts)
    text = " ".join(phrase for tag, phrase in parts if tag != "point")
    who = i // 8
    a, b = seconds(start), seconds(stop)
    require(n == cue == str(i + 1) and author == speakers[who], f"Порядок выступления у {n}")
    require(a == last and b > a, f"Пропуск в расписании у {n}")
    last = b
    page = speech[i // 4]
    for phrase in (author, title):
        require(compact(phrase) in slides[i] and compact(phrase) in page, f"Подпись {n}: {phrase}. Извлечено: {reading_order[i]}")
    if i:
        require(compact(ref) in slides[i], f"Проверьте ссылку слайда {n} на статью")
    require(compact(printed) in page and compact(title + start + stop) in page,
            f"Реплика, подсказка или время на слайде {n}")
    count = word_count(text)
    extra = sum(word_count(phrase) for tag, phrase in parts if tag == "analogy")
    english = sum(word_count(t) for t in re.findall(r"«([A-Za-z][^»]*)»", text))
    needed = (count - english) * 60 / 100 + english * 60 / 80 + 5
    require(needed <= b - a, f"Слайд {n} занимает {needed:.1f} с, включая чтение названий и паузу 5 с")
    counts[who] += count - extra
    extras[who] += extra
    durations[who] += b - a

require(durations == [480, 480] and last == 960, "Проверьте хронометраж обоих блоков")
require(max(counts) <= 1.05 * min(counts), "Слишком различаются объёмы реплик")

with (ROOT / "experiments/results.csv").open(encoding="utf-8") as src:
    rows = list(csv.DictReader(src))
    first = [row for row in rows if row["schedule"] == "fixed" and row["first"] == "1"]
obs = {row["branch"]: row for row in first if row["P"] == "100"}
for key, name in (("direct", "Прямое"), ("reverse", "Обратное")):
    row = obs[key]
    numbers = "".join(row[k] for k in ("k", "n2", "n1", "systems"))
    require(compact(name) + numbers in slides[6], f"Слайд 7 не совпадает с CSV для {key}")

# Две ломаные на слайде 7. Абсциссы равны log(P/3), ординаты заданы в тысячах.
chart = (ROOT / "talk/systems.tex").read_text(encoding="utf-8")
curves = re.findall(r"\\draw\[(?:ocean|rust),[^]]*line width=[^]]+\]([^;]+);", chart)
require(len(curves) == 2, "Проверить линии графика на слайде 7")
for curve, method in zip(curves, ("baseline", "switch")):
    coords = re.findall(r"\(([\d.]+),([\d.]+)\)", curve)
    data = sorted((int(r["P"]), int(r["systems"])) for r in first if r["method"] == method)
    require(len(coords) == len(data) == 4, f"Проверить число точек для {method}")
    for (x, y), (scale, systems) in zip(coords, data):
        require(abs(float(x) - math.log(scale / 3)) < 0.00051 and round(float(y) * 1000) == systems,
                f"Слайд 7 не совпадает с CSV при P={scale}, метод {method}")

# Порог и полный запуск дают разные сравнения. Сверяем обе строки.
for flag in ("first", "final"):
    trial = {row["branch"]: row for row in rows
             if row["P"] == "100" and row["schedule"] == "fixed" and row[flag] == "1"}
    reverse = trial["reverse"]
    data = trial["direct"]["systems"] + reverse["systems"] + reverse["k"] + reverse["n1"]
    require(data in slides[7], f"Слайд 8 не совпадает с CSV для {flag}")
for field in ("hpe_ratio", "frozen_ratio"):
    ratios = [float(row[field]) for row in rows if row[field]]
    peak = compact(f"{max(ratios):.5f}")
    require(peak in slides[7] and str(len(ratios)) in slides[7],
            f"На слайде 8 неверный максимум или число проверок {field}")

# В теореме 8.2 ограничен только N1. Для N2 проверяем счётчик реализации.
centres = (1, 2, 4, 8, 16)
for label, pairs in (
        ("Смещения во всех центрах", [(t, t) for t in centres]),
        ("Минимум по производным в 5", [(1, 1)] * len(centres)),
        ("Минимум по формуле при известном T", [(0, 0)] * len(centres))):
    require(compact(label) + "".join(f"{a}{b}" for a, b in pairs) in slides[14],
            f"Проверьте строку слайда 15 «{label}»")
require("планынаследующийсеместр" in slides[15], "Нет планов на следующий семестр")

print(f"Проверено страниц: статья {len(article)}, слайды {len(slides)-1} и один резервный, текст {len(speech)}")
for name, count, optional, duration in zip(speakers, counts, extras, durations):
    print(f"{name} — основной текст {count}, с аналогиями {count + optional} слов, "
          f"{duration // 60}:{duration % 60:02d}")
print(f"Всего {last // 60}:{last % 60:02d}. Расчёт при 100 словах в минуту для речи "
      "и 80 для английских названий с паузами от 5 с на слайд. Фактическая речь не измерялась.")
