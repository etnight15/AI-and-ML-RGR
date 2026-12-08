"""Сборка отчёта по измеренным результатам варианта 34."""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import FIGURES_DIR, PROJECT_ROOT, REPORT_DIR, SRC_DIR  # noqa: E402

INIT_RU = {
    "zeros": "Нули",
    "small": "Малые N(0, 0,01)",
    "uniform": "U(0, 1)",
}


def fmt(value, digits: int = 1) -> str:
    if value is None:
        return "—"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "—"
    if not math.isfinite(number):
        return "—"
    sign = "−" if number < 0 else ""
    text = f"{abs(number):.{digits}f}".replace(".", ",")
    if "," in text:
        text = text.rstrip("0").rstrip(",")
    return sign + text


def mean(values: list[float]) -> float | None:
    if not values:
        return None
    return sum(values) / len(values)


def std(values: list[float]) -> float | None:
    if not values:
        return None
    center = mean(values)
    return math.sqrt(sum((item - center) ** 2 for item in values) / len(values))


def median(values: list[float]) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    mid = len(ordered) // 2
    if len(ordered) % 2:
        return float(ordered[mid])
    return (ordered[mid - 1] + ordered[mid]) / 2


def count_phrase(successes: int, total: int) -> str:
    if total <= 0:
        return "нет прогонов"
    if successes == total:
        return f"во всех {total} прогонах"
    if successes == 0:
        return f"ни в одном из {total} прогонов"
    return f"в {successes} из {total} прогонов"


def snippet(name: str) -> str:
    text = (SRC_DIR / "algorithms.py").read_text(encoding="utf-8")
    start = f"# BEGIN snippet {name}"
    end = f"# END snippet {name}"
    return text.split(start, 1)[1].split(end, 1)[0].strip("\n")


def shade(cell, color: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), color)
    shd.set(qn("w:val"), "clear")
    tc_pr.append(shd)


class Report:
    def __init__(self) -> None:
        self.doc = Document()
        self.fig_n = 0
        self.table_n = 0
        self._setup()

    def _setup(self) -> None:
        section = self.doc.sections[0]
        section.page_width = Cm(21)
        section.page_height = Cm(29.7)
        section.left_margin = Cm(3)
        section.right_margin = Cm(1.5)
        section.top_margin = Cm(2)
        section.bottom_margin = Cm(2)
        normal = self.doc.styles["Normal"]
        normal.font.name = "Times New Roman"
        normal.font.size = Pt(14)
        normal.font.color.rgb = RGBColor(0, 0, 0)
        normal._element.rPr.rFonts.set(qn("w:eastAsia"), "Times New Roman")
        footer = section.footer.paragraphs[0]
        footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
        self._run(footer, "— ", 12)
        self._page_field(footer)
        self._run(footer, " —", 12)

    def _font(self, run, size: int, bold: bool = False, name: str = "Times New Roman") -> None:
        run.font.name = name
        run._element.rPr.rFonts.set(qn("w:eastAsia"), name)
        run.font.size = Pt(size)
        run.bold = bold
        run.font.color.rgb = RGBColor(0, 0, 0)

    def _run(self, paragraph, text: str, size: int, bold: bool = False, name: str = "Times New Roman") -> None:
        run = paragraph.add_run(text)
        self._font(run, size, bold, name)

    def _page_field(self, paragraph) -> None:
        run = paragraph.add_run()
        self._font(run, 12)
        begin = OxmlElement("w:fldChar")
        begin.set(qn("w:fldCharType"), "begin")
        instr = OxmlElement("w:instrText")
        instr.set(qn("xml:space"), "preserve")
        instr.text = " PAGE "
        end = OxmlElement("w:fldChar")
        end.set(qn("w:fldCharType"), "end")
        run._r.append(begin)
        run._r.append(instr)
        run._r.append(end)

    def page(self) -> None:
        self.doc.add_page_break()

    def p(self, text: str, *, center: bool = False, indent: bool = True, size: int = 14, bold: bool = False, before: int = 0, after: int = 0) -> None:
        par = self.doc.add_paragraph()
        par.alignment = WD_ALIGN_PARAGRAPH.CENTER if center else WD_ALIGN_PARAGRAPH.JUSTIFY
        par.paragraph_format.first_line_indent = Cm(0 if center or not indent else 1.25)
        par.paragraph_format.line_spacing = 1.5
        par.paragraph_format.space_before = Pt(before)
        par.paragraph_format.space_after = Pt(after)
        self._run(par, text, size, bold)

    def h(self, text: str, level: int = 1) -> None:
        par = self.doc.add_heading(text, level=level)
        par.alignment = WD_ALIGN_PARAGRAPH.LEFT
        par.paragraph_format.first_line_indent = Cm(0)
        par.paragraph_format.line_spacing = 1.5
        par.paragraph_format.space_before = Pt(12)
        par.paragraph_format.space_after = Pt(6)
        for run in par.runs:
            self._font(run, 16 if level == 1 else 14, True)

    def bullet(self, text: str) -> None:
        par = self.doc.add_paragraph()
        par.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        par.paragraph_format.left_indent = Cm(1.25)
        par.paragraph_format.first_line_indent = Cm(0)
        par.paragraph_format.line_spacing = 1.5
        self._run(par, "– " + text, 14)

    def fig(self, path: Path, caption: str, width: float = 15.5) -> int | None:
        if not path.exists():
            return None
        self.fig_n += 1
        par = self.doc.add_paragraph()
        par.alignment = WD_ALIGN_PARAGRAPH.CENTER
        par.paragraph_format.first_line_indent = Cm(0)
        par.paragraph_format.space_before = Pt(8)
        run = par.add_run()
        run.add_picture(str(path), width=Cm(width))
        self.p(f"Рисунок {self.fig_n} — {caption}", center=True, indent=False, size=12, after=8)
        return self.fig_n

    def table(self, headers: list[str], rows: list[list[str]], caption: str) -> int:
        self.table_n += 1
        self.p(f"Таблица {self.table_n} — {caption}", center=True, indent=False, size=12, bold=True, before=8)
        table = self.doc.add_table(rows=1, cols=len(headers))
        table.style = "Table Grid"
        for cell, header in zip(table.rows[0].cells, headers):
            cell.text = ""
            par = cell.paragraphs[0]
            par.alignment = WD_ALIGN_PARAGRAPH.CENTER
            self._run(par, header, 10, True)
            shade(cell, "D9E2F3")
        for row in rows:
            cells = table.add_row().cells
            for cell, value in zip(cells, row):
                cell.text = ""
                par = cell.paragraphs[0]
                par.alignment = WD_ALIGN_PARAGRAPH.CENTER
                self._run(par, value, 10)
        self.p("", indent=False, size=6)
        return self.table_n

    def code(self, text: str, caption: str) -> None:
        self.p(caption, indent=False, size=12, bold=True, before=8)
        for line in text.splitlines():
            par = self.doc.add_paragraph()
            par.paragraph_format.first_line_indent = Cm(0)
            par.paragraph_format.line_spacing = 1.0
            par.paragraph_format.space_before = Pt(0)
            par.paragraph_format.space_after = Pt(0)
            self._run(par, line if line else " ", 9, name="Consolas")

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.doc.save(path)


def group(runs: list[dict], **filters) -> list[dict]:
    return [run for run in runs if all(run.get(key) == value for key, value in filters.items())]


def column(runs: list[dict], *path, pred=None) -> list[float]:
    values = []
    for run in runs:
        cursor = run
        ok = True
        for key in path:
            if not isinstance(cursor, dict) or key not in cursor or cursor[key] is None:
                ok = False
                break
            cursor = cursor[key]
        if ok and (pred is None or pred(run)):
            values.append(float(cursor))
    return values


def checkpoint_values(runs: list[dict], episode: str) -> list[float]:
    return column(runs, "checkpoints", episode, "eval_mean")


def successes(runs: list[dict], episode: str) -> int:
    return sum(1 for run in runs if run.get("checkpoints", {}).get(episode, {}).get("success"))


def seed_text(runs: list[dict]) -> str:
    values = sorted({int(run["seed"]) for run in runs})
    if not values:
        return "—"
    if len(values) == 1:
        return str(values[0])
    return f"{values[0]}–{values[-1]} ({len(values)} значений)"


def spread_phrase(values: list[float], scale: str = "cartpole") -> str:
    sigma = std(values)
    if sigma is None:
        return ""
    limit = 25 if scale == "cartpole" else 20
    if sigma < limit:
        return f"Разброс между зёрнами небольшой, СКО = {fmt(sigma)}."
    if sigma < limit * 3:
        return f"Разброс между зёрнами заметный, СКО = {fmt(sigma)}."
    return f"Оценка сильно зависит от зерна, СКО = {fmt(sigma)}."


def build(summary: dict) -> Report:
    report = Report()
    meta = summary["meta"]
    runs = summary["runs"]
    cart = meta["cartpole"]
    acro = meta["acrobot"]
    n_cart = int(meta["n_eval_cartpole"])
    n_acro = int(meta["n_eval_acrobot"])
    degrees = cart["theta_threshold_radians"] * 180 / math.pi
    degree_text = str(int(round(degrees))) if abs(degrees - round(degrees)) < 0.05 else fmt(degrees, 1)

    rs = group(runs, group="rs_cartpole")
    hc = group(runs, group="hc_init")
    noise_runs = group(runs, group="hc_noise")
    pg = group(runs, group="pg")
    ac = group(runs, group="rs_acrobot")

    report.p("Министерство науки и высшего образования Российской Федерации", center=True, indent=False, size=14)
    report.p("[Наименование образовательной организации]", center=True, indent=False)
    report.p("[Факультет / институт]", center=True, indent=False)
    report.p("[Кафедра]", center=True, indent=False, after=18)
    report.p("РАСЧЁТНО-ГРАФИЧЕСКАЯ РАБОТА", center=True, indent=False, bold=True, before=18)
    report.p("по дисциплине «Системы искусственного интеллекта и машинное обучение»", center=True, indent=False, before=8)
    report.p("Тема: «Алгоритмы обучения с подкреплением на средах CartPole и Acrobot»", center=True, indent=False, before=12)
    report.p("Вариант 34. Среда CartPole и восхождение на вершину", center=True, indent=False, before=6, after=18)
    report.p("Выполнил: студент группы __________ ________________________", center=True, indent=False, before=12)
    report.p("Проверил: ______________________________________", center=True, indent=False, before=6, after=18)
    report.p("[Город] — 2026", center=True, indent=False, before=24)

    report.page()
    report.h("Содержание")
    for line in [
        "1. Введение",
        "2. Описание задачи и постановки эксперимента",
        "3. Процесс обучения и эксперименты",
        "4. Интерпретация результатов",
        "5. Тестирование и демонстрация работы",
        "6. Заключение",
        "Список использованных источников",
        "7. Приложения",
    ]:
        report.p(line, indent=False)

    report.page()
    report.h("1. Введение")
    report.p(
        "Обучение с подкреплением подбирает поведение по награде, которую среда выдаёт за действия. "
        "Готовой таблицы правильных ответов нет: агент сам проходит эпизоды, запоминает, какие действия увеличили суммарную награду, и меняет свою стратегию. "
        "В этой работе стратегия задаётся матрицей весов. Состояние среды умножается на матрицу, и номер наибольшей компоненты становится действием."
    )
    report.p(
        "Цель работы — освоить три базовых алгоритма из книги Лю Ю. (Х.) «Обучение с подкреплением на PyTorch» на среде CartPole-v1 "
        "и применить случайный поиск к более сложной среде Acrobot-v1. "
        "Вариант 34 требует отдельно сравнить способы инициализации весов при восхождении на вершину: нулевую матрицу и малые случайные значения. "
        "Рядом с ними оставлен старт из книги, равномерное распределение U(0, 1), чтобы было с чем сравнивать."
    )
    report.p("Задачи работы:")
    report.bullet("описать состояния, действия, награду и условия остановки CartPole-v1 и Acrobot-v1;")
    report.bullet("реализовать случайный поиск, восхождение на вершину и градиент стратегии для линейной политики;")
    report.bullet("для случайного поиска изменить число эпизодов, для восхождения — уровень шума и инициализацию, для градиента стратегии — скорость обучения и длину обучения;")
    report.bullet("повторить каждый запуск и оценить устойчивость по контрольной выборке одних и тех же начальных состояний;")
    report.bullet("решить Acrobot-v1 случайным поиском и показать работу сохранённых политик в окне программы.")
    report.p(
        "Объект исследования — алгоритмы поиска политики без модели среды. "
        "Предмет — влияние инициализации весов, шума, длины поиска и скорости обучения на награду в CartPole-v1 и результат случайного поиска в Acrobot-v1."
    )
    versions = (
        f"Расчёты выполнены в Python {meta['python']}, Gymnasium {meta['gymnasium']}, PyTorch {meta['torch']}, NumPy {meta['numpy']}. "
        f"Платформа: {meta['platform']}."
    )
    report.p(versions)

    report.page()
    report.h("2. Описание задачи и постановки эксперимента")
    report.h("2.1. Среда CartPole-v1", 2)
    report.p(
        "Тележка едет по горизонтальному рельсу, на ней шарнирно закреплён шест. В каждый момент можно толкнуть тележку влево или вправо. "
        "Цель — как можно дольше удерживать шест близко к вертикали, не увозя тележку за границы участка."
    )
    report.p(
        f"Состояние — четыре числа: положение тележки x, её скорость, угол шеста θ и угловая скорость. "
        f"Эпизод обрывается, если |x| превышает {fmt(cart['x_threshold'], 1)} м или |θ| превышает {degree_text}° "
        f"({fmt(cart['theta_threshold_radians'], 3)} рад), а также по достижении {cart['max_episode_steps']} шагов. "
        f"За каждый шаг до остановки даётся награда +1, поэтому максимальная награда эпизода равна {cart['max_episode_steps']}. "
        f"В Gymnasium среда считается решённой, если средняя награда достигает {fmt(cart['reward_threshold'], 0)}."
    )
    report.p(
        f"Физические параметры взяты из установленной версии среды: масса тележки {fmt(cart['masscart'], 1)} кг, "
        f"масса шеста {fmt(cart['masspole'], 1)} кг, половина длины шеста {fmt(cart['length'], 1)} м, "
        f"ускорение свободного падения {fmt(cart['gravity'], 1)} м/с², модуль силы {fmt(cart['force_mag'], 0)} Н, "
        f"шаг интегрирования {fmt(cart['tau'], 2)} с. Действие 0 толкает тележку влево, действие 1 — вправо."
    )
    report.p(
        "В книге рецепты записаны для CartPole-v0: там эпизод длится не больше 200 шагов, а порог решения — средняя награда 195. "
        "В актуальном Gymnasium осталась версия v1 с потолком 500 и порогом 475. Алгоритмы те же, горизонт длиннее, "
        "поэтому удачный эпизод даёт больший вклад в обновление градиента стратегии, чем в примерах книги."
    )
    n_policy = report.fig(FIGURES_DIR / "scheme_policy.png", "Линейная политика: от состояния к действию")
    if n_policy:
        report.p(
            f"На рисунке {n_policy} показана политика, общая для всех трёх алгоритмов. "
            "Матрица W имеет размер 4×2. Вектор состояния умножается на неё, и выбирается столбец с большей оценкой. "
            "Такая политика детерминированная: в одном и том же состоянии действие не разыгрывается случайно. "
            "Исключение — обучение градиентом стратегии, где на время эпизода действие берётся из распределения softmax. "
            "После обучения для показа и для основной оценки снова используется argmax."
        )

    report.h("2.2. Случайный поиск", 2)
    report.p(
        "Случайный поиск не улучшает веса постепенно. Каждый эпизод создаёт новую матрицу из независимых величин U(0, 1), "
        "прогоняет её в среде и запоминает, если награда строго выше лучшей. Эпизоды друг от друга не зависят, "
        "их можно было бы считать параллельно. Кривая награды отдельного эпизода поэтому не имеет восходящего тренда. "
        "Прогресс виден только по огибающей: лучшей награде с начала прогона."
    )
    report.p(
        "В книге лучшая награда до первого эпизода равна нулю. Для CartPole это безопасно, потому что награда неотрицательна. "
        "В программе она равна минус бесконечности. На CartPole поведение совпадает с книгой, а на Acrobot ноль нельзя оставлять: "
        "там награда отрицательная, и ноль навсегда остался бы «лучшим» результатом, хотя ни один эпизод его не достигал."
    )

    report.h("2.3. Восхождение на вершину", 2)
    report.p(
        "Восхождение на вершину переносит удачные веса в следующий эпизод. Берётся текущая лучшая матрица, к ней прибавляется шум, "
        "кандидат прогоняется в среде. Если его награда не ниже лучшей, кандидат становится новой точкой. Иначе остаётся прежняя матрица. "
        "Шум в рецепте книги неотрицательный: каждая компонента равна noise · U(0, 1). Веса таким шагом умеют только расти."
    )
    n_hill = report.fig(FIGURES_DIR / "scheme_hill.png", "Один шаг восхождения на вершину")
    if n_hill:
        report.p(
            f"Рисунок {n_hill} фиксирует этот цикл. Стартовая матрица сама по себе в эпизоде не оценивается: "
            "уже на первом шаге к ней прибавляется шум, и в среду попадает возмущённый вариант. "
            "Поэтому инициализация задаёт область, из которой поиск делает первые шаги, а не готовую политику."
        )
    report.p(
        "Сравниваются три старта. Нулевая матрица — все веса равны нулю; первое действие при нулевых оценках было бы «влево», "
        "но оценивается уже матрица с малым положительным шумом. Малые случайные значения — независимые нормальные величины со средним 0 и стандартным отклонением 0,01, "
        "среди них есть отрицательные. Равномерный старт U(0, 1) — тот, с которого начинается рецепт в книге, его масштаб около единицы."
    )
    report.p(
        "В книге есть два варианта шума. В первом noise_scale фиксирован. Во втором после удачного шага он делится на два, но не опускается ниже 10⁻⁴, "
        "а после неудачного удваивается, но не поднимается выше 2. Основное сравнение инициализаций сделано на адаптивном варианте: "
        "именно его книга доводит до устойчивого удержания шеста. Отдельная серия с фиксированным шумом 0,01, 0,1 и 0,5 показывает, "
        "что меняется, если уровень шума не подстраивается. Принятие кандидата нестрогое, как в книге: достаточно награды не хуже текущей. "
        "У CartPole-v1 награда ограничена 500, поэтому после первого полного эпизода любой следующий полный эпизод снова заменяет веса."
    )

    report.h("2.4. Градиент стратегии", 2)
    report.p(
        "Градиент стратегии оценивает не одну матрицу, а вероятностную политику. Линейные оценки проходят через softmax и задают вероятности двух действий. "
        "Во время эпизода действие разыгрывается из этого распределения. После эпизода веса сдвигаются в сторону действий, которые встретились в удачных шагах."
    )
    report.p(
        "Рецепт книги считает градиент вручную, без автоматического дифференцирования. Для softmax производная логарифма вероятности выбранного действия по матрице весов равна "
        "внешнему произведению состояния и вектора (e_a − π), где e_a — вектор с единицей на месте выбранного действия. "
        "Поскольку каждый шаг CartPole приносит +1 и дисконта в рецепте нет, оставшаяся награда на шаге i равна полной награде эпизода минус i. "
        "Скорость обучения в книге равна 0,001. Здесь рядом с ней проверены 0,0001 и 0,01. "
        "Старт весов — U(0, 1), как в рецепте. Инициализация в этом алгоритме не была предметом варианта, поэтому её не варьировали."
    )

    report.h("2.5. Среда Acrobot-v1", 2)
    report.p(
        "Acrobot — это два звена, соединённые шарниром. Первое звено подвешено, момент можно прикладывать только ко второму шарниру. "
        "Нужно раскачать конструкцию так, чтобы конец второго звена поднялся выше заданной высоты. "
        "Высота считается как −cos θ₁ − cos(θ₁ + θ₂); цель достигнута, когда это значение больше 1."
    )
    lengths = ""
    if "LINK_LENGTH_1" in acro:
        lengths = (
            f" Длины звеньев — {fmt(acro['LINK_LENGTH_1'], 0)} и {fmt(acro['LINK_LENGTH_2'], 0)}, "
            f"массы — {fmt(acro['LINK_MASS_1'], 0)} и {fmt(acro['LINK_MASS_2'], 0)}, шаг модели {fmt(acro.get('dt'), 2)} с."
        )
    torque = acro.get("AVAIL_TORQUE", [-1, 0, 1])
    torque_text = ", ".join(fmt(item, 0) for item in torque)
    report.p(
        f"Состояние шестимерное: косинус и синус первого угла, косинус и синус второго угла, две угловые скорости. "
        f"Действий три, доступные моменты: {torque_text}.{lengths} "
        f"Пока цель не достигнута, каждый шаг даёт награду −1. Эпизод не длиннее {acro['max_episode_steps']} шагов, "
        f"поэтому худшая награда равна −{acro['max_episode_steps']}. "
        f"Среда считается решённой при средней награде не ниже {fmt(acro['reward_threshold'], 0)}: цель нужно достигать быстрее чем за 100 шагов в среднем."
    )
    report.p(
        "Для Acrobot по варианту 34 реализован тот же случайный поиск. Матрица весов имеет размер 6×3 и по-прежнему заполняется из U(0, 1). "
        "Политика линейная: три действия разделяются гиперплоскостями в пространстве углов и скоростей. "
        "Поиск сохраняет матрицу с наибольшей наградой одного эпизода, а контроль проверяет, поднимает ли она звено из других начальных положений."
    )

    report.page()
    report.h("3. Процесс обучения и эксперименты")
    report.h("3.1. Протокол", 2)
    report.p(
        f"Каждая конфигурация CartPole повторена на {len(rs) or len(hc)} зёрнах. "
        f"Для трёх инициализаций восхождения взяты одни и те же зёрна {seed_text(hc)}: "
        "номера начальных состояний эпизодов тогда совпадают, и разница относится к стартовым весам, а не к другой последовательности положений шеста. "
        f"Случайный поиск CartPole использует зёрна {seed_text(rs)}, фиксированный шум — {seed_text(noise_runs)}, "
        f"градиент стратегии — {seed_text(pg)}, Acrobot — {seed_text(ac)}."
    )
    report.p(
        f"После поиска политика оценивается отдельно от обучения. Для CartPole это {n_cart} эпизодов, для Acrobot — {n_acro}. "
        "Начальные состояния контроля одинаковы для всех политик одной среды, зерна контроля не пересекаются с зёрнами обучения. "
        f"Успех на CartPole — средняя контрольная награда не ниже {fmt(cart['reward_threshold'], 0)}. "
        f"Успех на Acrobot — средняя контрольная награда не ниже {fmt(acro['reward_threshold'], 0)}. "
        "Обучение может один раз получить высокую награду за счёт удачного начального угла. Контроль показывает, держится ли это на других стартах."
    )
    report.p(
        "Для восхождения дополнительно сохраняются веса того эпизода, где награда впервые достигла 500. "
        "Их оценка сравнивается с оценкой весов в конце прогона. Так видно, как нестрогое принятие меняет уже найденную политику."
    )

    report.h("3.2. Конфигурации", 2)
    rs_eps = rs[0]["episodes"] if rs else "—"
    hc_eps = hc[0]["episodes"] if hc else "—"
    noise_eps = noise_runs[0]["episodes"] if noise_runs else "—"
    pg_eps = pg[0]["episodes"] if pg else "—"
    ac_eps = ac[0]["episodes"] if ac else "—"
    report.table(
        ["Серия", "Что меняется", "Эпизодов", "Повторов"],
        [
            ["Случайный поиск, CartPole", "длина поиска 100, 500 и 1000", str(rs_eps), str(len(rs))],
            ["Восхождение, адаптивный шум 0,01", "инициализация: нули, N(0, 0,01), U(0, 1)", str(hc_eps), str(len(hc))],
            ["Восхождение, малый старт", "фиксированный шум 0,01, 0,1 и 0,5", str(noise_eps), str(len(noise_runs))],
            ["Градиент стратегии", "скорость 0,0001, 0,001 и 0,01", str(pg_eps), str(len(pg))],
            ["Случайный поиск, Acrobot", "длина поиска 100, 500 и 1000", str(ac_eps), str(len(ac))],
        ],
        "Конфигурации экспериментов",
    )
    report.p(
        "Длина поиска у случайного поиска — это один прогон на максимальное число эпизодов. "
        "Оценки для 100 и 500 эпизодов сняты с лучших весов, найденных к этому моменту, а не с отдельных коротких запусков. "
        "То же сделано для контрольных точек градиента стратегии и восхождения: вес на промежуточном эпизоде оценивается так, как если бы поиск там остановили."
    )

    report.h("3.3. Сводные результаты", 2)
    write_rs_table(report, rs)
    write_hc_table(report, hc)
    write_noise_table(report, noise_runs)
    write_pg_table(report, pg)
    write_acro_table(report, ac)

    report.page()
    report.h("4. Интерпретация результатов")
    report.h("4.1. Случайный поиск на CartPole", 2)
    write_rs_text(report, rs)
    report.h("4.2. Инициализация весов при восхождении на вершину", 2)
    write_hc_text(report, hc)
    report.h("4.3. Уровень шума", 2)
    write_noise_text(report, noise_runs, hc)
    report.h("4.4. Градиент стратегии", 2)
    write_pg_text(report, pg)
    report.h("4.5. Сравнение трёх алгоритмов", 2)
    write_compare_text(report, rs, hc, pg)
    report.h("4.6. Случайный поиск на Acrobot-v1", 2)
    write_acro_text(report, ac)

    report.page()
    report.h("5. Тестирование и демонстрация работы")
    report.p(
        "Сохранённые матрицы загружаются в окно программы. В списке есть случайный поиск, три инициализации восхождения, "
        "градиент стратегии с той скоростью обучения, которая дала лучшую контрольную оценку, и политика Acrobot. "
        "Кнопка «Запустить эпизод» создаёт среду, считает действие по матрице и показывает кадр. "
        "Для градиента стратегии можно снять отметку «Жадное действие» и разыгрывать softmax, как во время обучения. "
        "Остальные политики детерминированные, отметка на них не влияет. Рядом выводятся шаг, накопленная награда и название действия."
    )
    report.p("Запуск окна: файл «Запуск.bat» или команда python src/app.py из каталога работы.")
    gui = report.fig(FIGURES_DIR / "gui.png", "Окно демонстрации на эпизоде CartPole", width=16)
    if gui:
        report.p(f"Рисунок {gui} — кадр работающего окна во время эпизода.")
    strips = [
        ("frames_cartpole_hc.png", "CartPole, восхождение на вершину с малыми начальными весами"),
        ("frames_cartpole_rs.png", "CartPole, политика случайного поиска"),
        ("frames_cartpole_pg.png", "CartPole, жадное действие градиента стратегии"),
        ("frames_acrobot.png", "Acrobot, лучшая политика случайного поиска"),
    ]
    shown = []
    for filename, caption in strips:
        number = report.fig(FIGURES_DIR / filename, caption, width=16)
        if number:
            shown.append(str(number))
    if shown:
        report.p(
            "Рисунки "
            + ", ".join(shown)
            + " собраны из одного контрольного эпизода каждой политики: начало, две промежуточные точки и участок ближе к концу. "
            "Подпись на кадре — номер шага и накопленная награда. Короткие ролики этих эпизодов лежат в каталоге demo."
        )
    report.p(
        "Если шест на серии кадров остаётся поднятым до подписи с наградой в сотни, политика удерживает его на этом начальном состоянии. "
        "Если награда обрывается на десятках, этот конкретный старт для сохранённой матрицы неудачный: контрольное среднее из раздела 4 как раз усредняет такие различия."
    )

    report.page()
    report.h("6. Заключение")
    write_conclusion(report, rs, hc, noise_runs, pg, ac, cart, acro)
    report.p(
        "Практическим результатом является программа на Python: обучение трёх алгоритмов, сохранение матриц, графики и окно просмотра эпизодов. "
        "Повторный полный расчёт запускается файлом «Эксперименты.bat»."
    )

    report.page()
    report.h("Список использованных источников")
    sources = [
        "Лю Ю. (Х.) Обучение с подкреплением на PyTorch: сборник рецептов / пер. с англ. А. А. Слинкина. — М.: ДМК Пресс, 2020. — 282 с.",
        "Sutton R. S., Barto A. G. Reinforcement Learning: An Introduction. — 2nd ed. — Cambridge: MIT Press, 2018. — 548 p.",
        "Williams R. J. Simple statistical gradient-following algorithms for connectionist reinforcement learning // Machine Learning. — 1992. — Vol. 8, № 3–4. — P. 229–256.",
        "Farama Foundation. Gymnasium: CartPole, Acrobot. — URL: https://gymnasium.farama.org (дата обращения: 08.12.2026).",
    ]
    for index, source in enumerate(sources, start=1):
        report.p(f"{index}. {source}", indent=False)

    report.page()
    report.h("7. Приложения")
    report.p(
        "Ниже приведены фрагменты, по которым воспроизводятся эксперименты. Полные файлы лежат в каталоге src: "
        "algorithms.py — алгоритмы, experiments.py — серии и контроль, app.py — окно просмотра."
    )
    report.code(snippet("run_episode"), "Приложение А. Линейная политика и один эпизод")
    report.code(snippet("random_search"), "Приложение Б. Случайный поиск")
    report.code(snippet("hill_climbing"), "Приложение В. Восхождение на вершину и инициализация весов")
    report.code(snippet("policy_gradient"), "Приложение Г. Градиент стратегии")
    return report


def write_rs_table(report: Report, runs: list[dict]) -> None:
    if not runs:
        return
    episodes = sorted(runs[0]["checkpoints"], key=int)
    rows = []
    for episode in episodes:
        values = checkpoint_values(runs, episode)
        rows.append(
            [
                episode,
                fmt(mean(values)),
                fmt(std(values)),
                f"{successes(runs, episode)}/{len(runs)}",
                fmt(mean(column(runs, "train_best")), 0),
                fmt(mean(column(runs, "time_sec"))),
            ]
        )
    report.table(
        ["Эпизодов", "Контроль, среднее", "СКО", "Успехов", "Лучшая награда обучения", "Время, с"],
        rows,
        "Случайный поиск на CartPole при разной длине поиска",
    )


def write_hc_table(report: Report, runs: list[dict]) -> None:
    if not runs:
        return
    rows = []
    for init in ("zeros", "small", "uniform"):
        for run in sorted(group(runs, init=init), key=lambda item: item["seed"]):
            final = (run.get("final_eval") or {}).get("eval_mean")
            first = (run.get("first_full_eval") or {}).get("eval_mean")
            rows.append(
                [
                    INIT_RU[init],
                    str(run["seed"]),
                    "—" if run.get("solved_at") is None else str(run["solved_at"]),
                    fmt(first),
                    fmt(final),
                    "да" if (run.get("final_eval") or {}).get("success") else "нет",
                ]
            )
    report.table(
        ["Старт", "Зерно", "Эпизод награды 500", "Оценка этих весов", "Оценка итога", "Успех итога"],
        rows,
        "Восхождение на вершину: пять прогонов каждой инициализации",
    )


def write_noise_table(report: Report, runs: list[dict]) -> None:
    if not runs:
        return
    episodes = sorted(runs[0]["checkpoints"], key=int)
    rows = []
    noises = sorted({float(run["noise"]) for run in runs})
    for noise in noises:
        subset = [run for run in runs if float(run["noise"]) == noise]
        solved = [run["solved_at"] for run in subset if run.get("solved_at")]
        row = [fmt(noise, 2), "—" if not solved else fmt(median(solved), 0), f"{len(solved)}/{len(subset)}"]
        for episode in episodes:
            values = checkpoint_values(subset, episode)
            row.append(fmt(mean(values)))
        rows.append(row)
    headers = ["Шум", "Медиана эпизода 500", "Достигли 500"] + [f"Контроль на {ep}" for ep in episodes]
    report.table(headers, rows, "Фиксированный шум при малых начальных весах")


def write_pg_table(report: Report, runs: list[dict]) -> None:
    if not runs:
        return
    rates = sorted({float(run["lr"]) for run in runs})
    episodes = sorted({key for run in runs for key in run.get("checkpoints", {})}, key=int)
    rows = []
    for rate in rates:
        subset = [run for run in runs if float(run["lr"]) == rate]
        for episode in episodes:
            values = checkpoint_values(subset, episode)
            stochastic = column(subset, "stochastic_eval", "eval_mean") if episode == episodes[-1] else []
            rows.append(
                [
                    fmt(rate, 4),
                    episode,
                    fmt(mean(values)),
                    fmt(std(values)),
                    fmt(mean(stochastic)) if stochastic else "—",
                    f"{successes(subset, episode)}/{len(subset)}",
                    fmt(mean(column(subset, "time_sec"))),
                ]
            )
    report.table(
        ["Скорость", "Эпизод", "Жадный контроль", "СКО", "Сэмплирование", "Успехов", "Время, с"],
        rows,
        "Градиент стратегии: скорость обучения и длина обучения",
    )


def write_acro_table(report: Report, runs: list[dict]) -> None:
    if not runs:
        return
    episodes = sorted(runs[0]["checkpoints"], key=int)
    rows = []
    for episode in episodes:
        values = checkpoint_values(runs, episode)
        rows.append(
            [
                episode,
                fmt(mean(values)),
                fmt(std(values)),
                fmt(min(values) if values else None),
                fmt(max(values) if values else None),
                f"{successes(runs, episode)}/{len(runs)}",
            ]
        )
    report.table(
        ["Эпизодов", "Контроль, среднее", "СКО", "Минимум", "Максимум", "Успехов"],
        rows,
        "Случайный поиск на Acrobot-v1",
    )


def write_rs_text(report: Report, runs: list[dict]) -> None:
    if not runs:
        return
    n_curve = report.fig(FIGURES_DIR / "rs_cartpole.png", "Случайный поиск на CartPole: лучшая награда и награды одного прогона")
    n_bar = report.fig(FIGURES_DIR / "bars_rs.png", "Контрольная награда случайного поиска после 100, 500 и 1000 эпизодов", width=14)
    train_mean = mean(column(runs, "train_mean"))
    episodes = sorted(runs[0]["checkpoints"], key=int)
    parts = []
    if n_curve:
        parts.append(
            f"На рисунке {n_curve} слева — средняя по зёрнам огибающая лучшей награды, полоса — стандартное отклонение. "
            "Справа — награды отдельных эпизодов одного прогона."
        )
    parts.append(
        f"Средняя награда всех эпизодов поиска равна {fmt(train_mean)}. "
        "Она невелика, потому что почти каждая случайная матрица роняет шест в первые десятки шагов. "
        "Отдельные эпизоды не становятся лучше с номером: новый эпизод снова берёт случайные веса. Растёт только запомненный максимум."
    )
    bits = []
    for episode in episodes:
        values = checkpoint_values(runs, episode)
        bits.append(
            f"к эпизоду {episode} контроль в среднем {fmt(mean(values))}, успех {count_phrase(successes(runs, episode), len(runs))}"
        )
    parts.append("Если остановить поиск и проверить найденные веса, " + "; ".join(bits) + ".")
    parts.append(spread_phrase(checkpoint_values(runs, episodes[-1])))
    early = checkpoint_values(runs, episodes[0])
    late = checkpoint_values(runs, episodes[-1])
    if mean(early) is not None and mean(late) is not None and mean(late) - mean(early) < 10:
        parts.append(
            "Дополнительные эпизоды после первой сотни почти не меняют контроль: удачная матрица обычно находится рано, "
            "а дальнейшие пробы её не заменяют, пока не превзойдут рекорд. Рекорд ограничен 500, поэтому после первого полного эпизода матрица замирает."
        )
    elif mean(late) is not None and mean(early) is not None:
        parts.append(
            f"Удлинение поиска поднимает контроль с {fmt(mean(early))} до {fmt(mean(late))}: "
            "среди большего числа случайных матриц чаще встречается та, которая держит шест и на контрольных стартах."
        )
    report.p(" ".join(part for part in parts if part))
    if n_bar:
        report.p(f"Рисунок {n_bar} показывает те же контрольные средние столбиками, усы — стандартное отклонение по зёрнам.")


def write_hc_text(report: Report, runs: list[dict]) -> None:
    if not runs:
        return
    n_curve = report.fig(FIGURES_DIR / "hc_init.png", "Восхождение на вершину при трёх инициализациях весов")
    n_noise = report.fig(FIGURES_DIR / "hc_noise_scale.png", "Как адаптивный шум меняется по ходу прогона", width=14)
    n_drift = report.fig(FIGURES_DIR / "hc_drift.png", "Контроль весов первого полного эпизода и весов в конце прогона", width=14)
    n_bar = report.fig(FIGURES_DIR / "bars_init.png", "Итоговая контрольная награда трёх инициализаций", width=14)
    sentences = []
    if n_curve:
        sentences.append(
            f"Рисунок {n_curve} слева сглаживает награду кандидата окном в 15 эпизодов, справа показывает лучшую награду с начала прогона. "
            "Правые кривые выходят на 500 и дальше не растут: это потолок среды."
        )
    order = []
    for init in ("zeros", "small", "uniform"):
        subset = group(runs, init=init)
        solved = [run["solved_at"] for run in subset if run.get("solved_at")]
        final = column(subset, "final_eval", "eval_mean")
        first = column(subset, "first_full_eval", "eval_mean")
        order.append((median(solved) if solved else 10**9, init, subset, solved, final, first))
    order.sort()
    fastest = order[0]
    slowest = order[-1]
    sentences.append(
        f"Быстрее всего награда 500 впервые появляется при старте «{INIT_RU[fastest[1]]}»: медиана эпизода {fmt(median(fastest[3]), 0)}. "
        f"Дольше всех до неё идёт «{INIT_RU[slowest[1]]}», медиана {fmt(median(slowest[3]), 0)}."
        if fastest[3] and slowest[3]
        else "Не во всех прогонах награда 500 была достигнута."
    )
    for _median_solved, init, subset, solved, final, first in order:
        sentences.append(
            f"Старт «{INIT_RU[init]}»: потолок достигнут {count_phrase(len(solved), len(subset))}"
            + (f", медиана эпизода {fmt(median(solved), 0)}" if solved else "")
            + f". Контроль весов этого эпизода — {fmt(mean(first))}, контроль итоговых весов — {fmt(mean(final))}. "
            + spread_phrase(final)
        )
    report.p(" ".join(sentences))
    if n_noise:
        report.p(
            f"На рисунке {n_noise} виден адаптивный шум. Пока кандидаты не улучшают рекорд, шум растёт до двух и поиск делает крупные шаги. "
            "После серии улучшений шум падает к 10⁻⁴, и матрица почти перестаёт меняться, пока очередной полный эпизод снова не будет принят."
        )
    if n_drift:
        gaps = []
        for _median_solved, init, _subset, _solved, final, first in order:
            if mean(final) is not None and mean(first) is not None:
                gaps.append((init, mean(final) - mean(first)))
        if gaps and mean([item[1] for item in gaps]) > 15:
            report.p(
                f"Рисунок {n_drift} сравнивает две матрицы одного и того же прогона. "
                "Контроль итоговых весов выше контроля весов первого полного эпизода. "
                "Первый эпизод с наградой 500 часто оказывается удачным стартом шеста: на остальных контрольных положениях та же матрица держится хуже. "
                "Дальше алгоритм принимает любой новый эпизод с наградой 500. Часть этих замен попадает в более устойчивую область, и средняя оценка растёт. "
                "По отдельным зёрнам в таблице видно и обратное: замена может опустить оценку. Нестрогое принятие при потолке 500 не гарантирует, что новая матрица лучше на других стартах."
            )
        elif gaps and mean([item[1] for item in gaps]) < -15:
            report.p(
                f"Рисунок {n_drift} сравнивает две матрицы одного прогона. "
                "Итоговая оценка ниже оценки первого полного эпизода. После награды 500 алгоритм продолжает принимать любой новый эпизод с той же наградой, "
                "а положительный шум сдвигает веса. Матрица, которая один раз дошла до 500, на других начальных углах держит шест хуже."
            )
        elif gaps:
            report.p(
                f"Рисунок {n_drift} показывает, что контроль итоговых весов остаётся рядом с контролем первого полного эпизода. "
                "На этих зёрнах замена матрицы при повторной награде 500 не сдвинула среднюю оценку."
            )
    if n_bar:
        report.p(f"Рисунок {n_bar} сводит итоговый контроль. Усы — стандартное отклонение пяти зёрен.")
    report.p(
        "Нулевой старт и малые нормальные веса лежат в одной области малых чисел: первый шум имеет масштаб 0,01. "
        "Разница между ними в знаке: у малых нормальных весов часть компонент отрицательна, а шум книги умеет их только увеличивать. "
        "Равномерный старт U(0, 1) начинается на другом масштабе, поэтому первые кандидаты — это уже крупные веса плюс малая добавка. "
        "Адаптивное удвоение шума после неудач выводит поиск из неудачной области: все три старта в этой серии находят эпизод с наградой 500. "
        "Скорость выхода к этому эпизоду как раз и есть измеренный эффект инициализации."
    )


def write_noise_text(report: Report, runs: list[dict], hc: list[dict]) -> None:
    if not runs:
        return
    n_curve = report.fig(FIGURES_DIR / "hc_noise.png", "Лучшая награда при фиксированном шуме и малых начальных весах", width=14)
    noises = sorted({float(run["noise"]) for run in runs})
    bits = []
    for noise in noises:
        subset = [run for run in runs if float(run["noise"]) == noise]
        solved = [run["solved_at"] for run in subset if run.get("solved_at")]
        final_ep = sorted(subset[0]["checkpoints"], key=int)[-1]
        values = checkpoint_values(subset, final_ep)
        bits.append(
            f"при шуме {fmt(noise, 2)} медиана первого полного эпизода {fmt(median(solved), 0) if solved else '—'}, "
            f"итоговый контроль {fmt(mean(values))}, успех {count_phrase(successes(subset, final_ep), len(subset))}"
        )
    text = "Фиксированный шум не уменьшается после удач и не растёт после неудач. " + bits[0][:1].upper() + bits[0][1:]
    if len(bits) > 1:
        text += "; " + "; ".join(bits[1:])
    text += "."
    drops = []
    for noise in noises:
        subset = [run for run in runs if float(run["noise"]) == noise]
        episodes = sorted(subset[0]["checkpoints"], key=int)
        if len(episodes) < 2:
            continue
        early = mean(checkpoint_values(subset, episodes[0]))
        late = mean(checkpoint_values(subset, episodes[-1]))
        if early is not None and late is not None and late < early - 15:
            drops.append(f"при шуме {fmt(noise, 2)} контроль падает с {fmt(early)} на эпизоде {episodes[0]} до {fmt(late)} в конце")
    if drops:
        text += " " + "; ".join(drops).capitalize() + ". Поиск уже находил матрицу с высокой контрольной оценкой, а затем заменял её новым эпизодом с наградой 500. Фиксированный положительный шум при таком принятии уводит веса."
    if n_curve:
        text = f"Рисунок {n_curve} показывает огибающую лучшей награды. " + text
    small_adapt = group(hc, init="small")
    if small_adapt:
        solved = [run["solved_at"] for run in small_adapt if run.get("solved_at")]
        text += (
            f" Тот же малый старт с адаптивным шумом, стартующим с 0,01, достигает награды 500 "
            f"{count_phrase(len(solved), len(small_adapt))}"
            + (f", медиана эпизода {fmt(median(solved), 0)}" if solved else "")
            + ". При адаптации неудачные шаги увеличивают шум, а серия улучшений уменьшает его, поэтому к высокому рекорду поиск подходит уже мелкими шагами."
        )
    report.p(text)


def write_pg_text(report: Report, runs: list[dict]) -> None:
    if not runs:
        return
    n_curve = report.fig(FIGURES_DIR / "pg_returns.png", "Награда эпизода градиента стратегии, скользящее среднее по 20 эпизодам", width=14)
    n_bar = report.fig(FIGURES_DIR / "bars_pg.png", "Жадная контрольная награда при трёх скоростях обучения", width=14)
    rates = sorted({float(run["lr"]) for run in runs})
    episodes = sorted({key for run in runs for key in run.get("checkpoints", {})}, key=int)
    sentences = []
    if n_curve:
        sentences.append(
            f"На рисунке {n_curve} каждая линия — среднее по зёрнам сглаженной награды эпизода. "
            "Это награда вероятностной политики: действие каждый шаг разыгрывается из softmax, поэтому кривая ниже жадного контроля из таблицы. "
            "В отличие от случайного поиска веса здесь одни и те же и обновляются после каждого прохода, так что кривая со временем меняется."
        )
    best_rate = None
    best_value = -1.0
    for rate in rates:
        subset = [run for run in runs if float(run["lr"]) == rate]
        last = episodes[-1]
        values = checkpoint_values(subset, last)
        stochastic = column(subset, "stochastic_eval", "eval_mean")
        solved = [run["solved_at"] for run in subset if run.get("solved_at")]
        if mean(values) is not None and mean(values) > best_value:
            best_value = mean(values)
            best_rate = rate
        early = checkpoint_values(subset, episodes[0]) if len(episodes) > 1 else []
        sentence = (
            f"При скорости {fmt(rate, 4)} к эпизоду {last} жадный контроль равен {fmt(mean(values))}, "
            f"успех {count_phrase(successes(subset, last), len(subset))}."
        )
        if early:
            sentence += f" На эпизоде {episodes[0]} тот же показатель был {fmt(mean(early))}."
        if stochastic:
            sentence += f" Если действие по-прежнему разыгрывать из softmax, контроль равен {fmt(mean(stochastic))}."
        if solved:
            sentence += f" Первый эпизод с наградой 500 появляется в медиане на шаге {fmt(median(solved), 0)}."
        sentence += " " + spread_phrase(values)
        sentences.append(sentence)
    report.p(" ".join(sentences))
    if best_rate is not None:
        report.p(
            f"По жадному контролю в конце {episodes[-1]} эпизодов выше остальных скорость {fmt(best_rate, 4)}. "
            "По пути лидер другой. У книжной скорости 0,001 на промежуточной точке оценка выше, чем в конце: "
            "политика успевает получить эпизоды с наградой 500, а следующие обновления её портят. "
            "Причина в рецепте: оставшаяся награда не вычитает базовый уровень и при длинном эпизоде CartPole-v1 доходит до нескольких сотен. "
            "Шаг 0,001, подобранный в книге для потолка 200, на потолке 500 становится крупным. "
            "Скорость 0,0001 к последнему эпизоду всё ещё растёт и не успевает разрушить веса, но порога 475 за 500 эпизодов не берёт. "
            "Скорость 0,01 даёт ещё более крупные шаги, и контрольная оценка скачет от зерна к зерну. "
            "Сэмплирование из softmax во всех трёх случаях ниже жадного argmax: случайное действие чаще роняет шест, чем действие с максимальной вероятностью."
        )
    if n_bar:
        report.p(f"Рисунок {n_bar} сравнивает итоговый жадный контроль. Сэмплирование из softmax в столбики не входит, оно указано в таблице.")


def write_compare_text(report: Report, rs: list[dict], hc: list[dict], pg: list[dict]) -> None:
    def last_values(runs: list[dict]) -> list[float]:
        if not runs or not runs[0].get("checkpoints"):
            return []
        episode = sorted(runs[0]["checkpoints"], key=int)[-1]
        return checkpoint_values(runs, episode)

    rs_mean = mean(last_values(rs))
    hc_by_init = []
    for init in ("zeros", "small", "uniform"):
        values = column(group(hc, init=init), "final_eval", "eval_mean")
        hc_by_init.append((mean(values), init))
    hc_best = max(hc_by_init, key=lambda item: item[0] if item[0] is not None else -1)
    pg_by_rate = []
    for rate in sorted({float(run["lr"]) for run in pg}):
        subset = [run for run in pg if float(run["lr"]) == rate]
        if not subset or not subset[0].get("checkpoints"):
            continue
        episode = sorted(subset[0]["checkpoints"], key=int)[-1]
        pg_by_rate.append((mean(checkpoint_values(subset, episode)), rate))
    pg_best = max(pg_by_rate, key=lambda item: item[0] if item[0] is not None else -1) if pg_by_rate else (None, None)
    rs_time = mean(column(rs, "time_sec"))
    hc_time = mean(column(group(hc, init=hc_best[1]), "time_sec")) if hc_best[1] else None
    pg_time = mean(column([run for run in pg if pg_best[1] is not None and float(run["lr"]) == pg_best[1]], "time_sec"))
    report.p(
        f"На CartPole случайный поиск к концу серии держит контроль {fmt(rs_mean)} при среднем времени прогона {fmt(rs_time)} с. "
        f"Лучшая инициализация восхождения — «{INIT_RU.get(hc_best[1], '—')}», контроль {fmt(hc_best[0])}, время {fmt(hc_time)} с. "
        f"Лучшая скорость градиента стратегии — {fmt(pg_best[1], 4)}, жадный контроль {fmt(pg_best[0])}, время {fmt(pg_time)} с."
    )
    report.p(
        "Случайный поиск на этой задаче быстро находит матрицу с наградой 500 в обучении: пространство весов восьмимерное, а линейных политик, которые хотя бы на одном старте доходят до потолка, много. "
        "Контроль при этом разный. Поиск не использует опыт предыдущего эпизода и после рекорда 500 матрицу больше не меняет, даже если на других стартах она слабая. "
        "Восхождение тратит эпизоды на локальные шаги. После первой награды 500 нестрогое принятие вместе с односторонним шумом продолжает двигать веса: на адаптивном шуме контроль в среднем вырос, на фиксированном иногда упал. "
        "Градиент стратегии меняет одну матрицу после каждого эпизода. Кривая награды показывает само обучение. На CartPole-v1 без базовой линии это обучение к 500-му эпизоду неустойчиво: промежуточная политика бывает сильнее итоговой."
    )
    solved_search = (rs_mean or 0) >= 475 or (hc_best[0] or 0) >= 475
    solved_pg = (pg_best[0] or 0) >= 475
    if solved_search and not solved_pg:
        report.p(
            "Порог 475 по средней контрольной награде берут конфигурации поиска, а итоговые веса градиента стратегии за 500 эпизодов его не берут. "
            "Для демонстрации удержания шеста поэтому используются матрицы случайного поиска и восхождения. "
            "Градиент стратегии в этой серии отвечает на другой вопрос: как скорость обучения и длина серии сдвигают одну и ту же линейную softmax-политику."
        )
    else:
        report.p(
            "Порог решения по лучшей конфигурации каждого метода виден в таблице раздела 3. "
            "Случайный поиск отвечает, существует ли удачная линейная матрица. "
            "Восхождение показывает роль старта и шума. Градиент стратегии показывает роль скорости обучения."
        )


def write_acro_text(report: Report, runs: list[dict]) -> None:
    if not runs:
        return
    n_curve = report.fig(FIGURES_DIR / "acrobot_rs.png", "Случайный поиск на Acrobot: лучшая награда и один прогон")
    episodes = sorted(runs[0]["checkpoints"], key=int)
    last = episodes[-1]
    values = checkpoint_values(runs, last)
    solved = [run["solved_at"] for run in runs if run.get("solved_at")]
    train_mean = mean(column(runs, "train_mean"))
    sentences = []
    if n_curve:
        sentences.append(
            f"Рисунок {n_curve} устроен так же, как график случайного поиска на CartPole. "
            "Слева растёт лучшая награда, справа отдельные эпизоды остаются в основном около −500: это эпизоды, которые так и не подняли конец звена и были оборваны по лимиту шагов."
        )
    sentences.append(
        f"Средняя награда всех эпизодов обучения равна {fmt(train_mean)}. "
        f"К эпизоду {last} контроль лучших весов в среднем {fmt(mean(values))}, "
        f"от {fmt(min(values) if values else None)} до {fmt(max(values) if values else None)}. "
        f"Порог −100 пройден {count_phrase(successes(runs, last), len(runs))}."
    )
    if solved:
        sentences.append(
            f"В обучении награда не хуже −100 впервые встретилась {count_phrase(len(solved), len(runs))}, "
            f"медиана такого эпизода — {fmt(median(solved), 0)}."
        )
    else:
        sentences.append("За отведённые эпизоды ни одно зерно не получило в обучении награду −100 или выше.")
    if len(episodes) > 1:
        early = checkpoint_values(runs, episodes[0])
        sentences.append(
            f"На промежуточной остановке в {episodes[0]} эпизодов контроль был {fmt(mean(early))}. "
            + (
                "Дальнейший поиск улучшил сохранённую матрицу."
                if mean(values) is not None and mean(early) is not None and mean(values) > mean(early) + 5
                else "Дальнейшие случайные матрицы почти не улучшили контроль."
            )
        )
    sentences.append(spread_phrase(values, scale="acrobot"))
    sentences.append(
        "Линейная политика для Acrobot проводит границы между тремя действиями в шестимерном пространстве углов и скоростей. "
        "Она не хранит отдельную программу раскачки: удачной должна оказаться сама матрица. "
        f"В этой серии контроль лежит между {fmt(min(values) if values else None)} и {fmt(max(values) if values else None)}. "
        "Лучшая награда одного обучающего эпизода выше контрольного среднего: короткий удачный старт заменяет матрицу, "
        "а на других начальных углах подъём занимает больше шагов."
    )
    report.p(" ".join(sentences))


def write_conclusion(report: Report, rs, hc, noise_runs, pg, ac, cart, acro) -> None:
    def last_mean(runs: list[dict]) -> float | None:
        if not runs or not runs[0].get("checkpoints"):
            return None
        episode = sorted(runs[0]["checkpoints"], key=int)[-1]
        return mean(checkpoint_values(runs, episode))

    init_rows = []
    for init in ("zeros", "small", "uniform"):
        subset = group(hc, init=init)
        solved = [run["solved_at"] for run in subset if run.get("solved_at")]
        init_rows.append((median(solved) if solved else None, mean(column(subset, "final_eval", "eval_mean")), init, len(solved), len(subset)))
    ranked = sorted(init_rows, key=lambda item: (item[0] is None, item[0] if item[0] is not None else 10**9))
    leader = ranked[0]
    report.p(
        "Вариант 34 выполнен на CartPole-v1 и Acrobot-v1. "
        f"Три инициализации восхождения на вершину доходят до награды {fmt(cart['max_episode_steps'], 0)} "
        f"{count_phrase(leader[3], leader[4]) if leader[3] == leader[4] else 'с разной устойчивостью'}. "
        f"По медиане первого полного эпизода впереди старт «{INIT_RU[leader[2]]}» ({fmt(leader[0], 0)} эпизодов). "
        f"Итоговый контроль этой серии — {fmt(leader[1])}. "
        "Нули и малые случайные веса задают разные знаки и разный масштаб первых шагов; равномерный старт книги начинает поиск из другой области. "
        "Адаптивный шум сглаживает эту разницу к концу прогона, но не стирает её в скорости выхода на потолок."
    )
    report.p(
        f"Случайный поиск на CartPole при полной длине серии даёт контроль {fmt(last_mean(rs))}. "
        "Кривая отдельных эпизодов при этом не обучается: метод хранит рекорд и после награды 500 его не пересматривает. "
        "Часть таких рекордов на контроле не дотягивает до 475, что видно по разбросу зёрен. "
        "Фиксированный шум при восхождении тоже доходит до полных эпизодов, но к концу серии может заменить удачную матрицу. "
        "Адаптивное уменьшение шума после улучшений этому мешает меньше. "
        "Градиент стратегии обновляет одну матрицу каждый эпизод. Скорость 0,0001 к 500-му эпизоду ещё набирает награду и даёт лучший итоговый жадный контроль в этой сетке, "
        "скорость 0,001 из книги раньше выходит на высокие эпизоды и затем теряет качество, скорость 0,01 остаётся неустойчивой. "
        "Без вычитания базового уровня награды рецепт книги на горизонте 500 шагов требует меньшей скорости или ранней остановки."
    )
    ac_last = last_mean(ac)
    ac_success = 0
    if ac and ac[0].get("checkpoints"):
        episode = sorted(ac[0]["checkpoints"], key=int)[-1]
        ac_success = successes(ac, episode)
    report.p(
        f"На Acrobot-v1 случайный поиск линейной политики даёт средний контроль {fmt(ac_last)} "
        f"и проходит порог {fmt(acro['reward_threshold'], 0)} {count_phrase(ac_success, len(ac))}. "
        "Задача труднее балансировки шеста: действий три, награда до цели только штрафует время, а линейная матрица не задаёт явную программу раскачки. "
        "Повторные зёрна здесь нужны по условию работы: один удачный эпизод не доказывает, что матрица поднимает звено из других начальных положений."
    )
    report.p(
        "Для дальнейшего разбора естественно заменить нестрогое принятие в восхождении на строгое или на среднее по нескольким эпизодам, "
        "добавить симметричный шум обоих знаков и сравнить линейную политику Acrobot с сетью, у которой больше параметров. "
        "Градиент стратегии можно дополнить базовой линией вычитания средней награды: в рецепте книги её нет, и дисперсия обновления остаётся высокой."
    )


def main() -> None:
    summary_path = REPORT_DIR / "summary.json"
    if not summary_path.exists():
        raise SystemExit("Нет report/summary.json. Сначала запустите src/experiments.py")
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    report = build(summary)
    output = PROJECT_ROOT / "РГР_Вариант34.docx"
    report.save(output)
    print(f"Отчёт: {output}")


if __name__ == "__main__":
    main()
