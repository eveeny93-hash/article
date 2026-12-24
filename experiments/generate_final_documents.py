#!/usr/bin/env python3
"""Generate ARTICLE_FINAL.docx and REVIEWER_RESPONSE.docx from verified tables."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[1]
ENSEMBLES = ("Random Forest", "Градиентный бустинг")


def set_run_font(run, size=14, bold=False, italic=False):
    run.font.name = "Times New Roman"
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "Times New Roman")
    run.font.size = Pt(size)
    run.bold = bold
    run.italic = italic
    run.font.color.rgb = RGBColor(0, 0, 0)


def add_page_number(paragraph) -> None:
    run = paragraph.add_run()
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
    set_run_font(run, size=12)


def configure(document: Document) -> None:
    for section in document.sections:
        section.top_margin = Cm(2.0)
        section.bottom_margin = Cm(2.0)
        section.left_margin = Cm(2.0)
        section.right_margin = Cm(2.0)
        section.page_width = Cm(21.0)
        section.page_height = Cm(29.7)
        footer = section.footer
        footer.is_linked_to_previous = False
        paragraph = footer.paragraphs[0]
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        add_page_number(paragraph)
    style = document.styles["Normal"]
    style.font.name = "Times New Roman"
    style.font.size = Pt(14)
    style._element.rPr.rFonts.set(qn("w:eastAsia"), "Times New Roman")
    paragraph = style.paragraph_format
    paragraph.line_spacing_rule = WD_LINE_SPACING.ONE_POINT_FIVE
    paragraph.first_line_indent = Cm(1.25)
    paragraph.space_after = Pt(0)
    paragraph.space_before = Pt(0)


def add_p(document, text, *, bold=False, italic=False, center=False, first_line=True, size=14):
    paragraph = document.add_paragraph()
    paragraph.paragraph_format.line_spacing = 1.5
    paragraph.paragraph_format.first_line_indent = Cm(1.25) if first_line and not center else Cm(0)
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER if center else WD_ALIGN_PARAGRAPH.JUSTIFY
    run = paragraph.add_run(text)
    set_run_font(run, size=size, bold=bold, italic=italic)
    return paragraph


def add_h(document, text):
    return add_p(document, text, bold=True, first_line=False)


def add_formula(document, text: str, number: str | None = None) -> None:
    table = document.add_table(rows=1, cols=2)
    table.autofit = True
    left, right = table.rows[0].cells
    left.text = ""
    right.text = ""
    paragraph = left.paragraphs[0]
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paragraph.paragraph_format.first_line_indent = Cm(0)
    paragraph.paragraph_format.line_spacing = 1.5
    omath_para = OxmlElement("m:oMathPara")
    omath = OxmlElement("m:oMath")
    run = OxmlElement("m:r")
    text_node = OxmlElement("m:t")
    text_node.text = text
    run.append(text_node)
    omath.append(run)
    omath_para.append(omath)
    paragraph._p.append(omath_para)
    number_paragraph = right.paragraphs[0]
    number_paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    number_paragraph.paragraph_format.first_line_indent = Cm(0)
    number_paragraph.paragraph_format.line_spacing = 1.5
    if number:
        number_run = number_paragraph.add_run(f"({number})")
        set_run_font(number_run)
    for cell in (left, right):
        tc = cell._tc
        tc_pr = tc.get_or_add_tcPr()
        borders = OxmlElement("w:tcBorders")
        for edge in ("top", "left", "bottom", "right"):
            element = OxmlElement(f"w:{edge}")
            element.set(qn("w:val"), "nil")
            borders.append(element)
        tc_pr.append(borders)
    document.add_paragraph()


def add_figure(document, path: Path, caption: str, width_cm: float) -> None:
    if not path.exists():
        return
    paragraph = document.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paragraph.paragraph_format.first_line_indent = Cm(0)
    paragraph.paragraph_format.line_spacing = 1.5
    run = paragraph.add_run()
    run.add_picture(str(path), width=Cm(width_cm))
    add_p(document, caption, italic=True, center=True, first_line=False, size=12)


def add_ref(document, text: str) -> None:
    paragraph = add_p(document, text, first_line=False)
    paragraph.paragraph_format.left_indent = Cm(1.25)
    paragraph.paragraph_format.first_line_indent = Cm(-1.25)


def fmt(value, digits=1):
    if pd.isna(value):
        return "—"
    return f"{value:.{digits}f}".replace(".", ",")


def add_table(document, headers, rows, caption):
    add_p(document, caption, italic=True, first_line=False, size=12)
    table = document.add_table(rows=1 + len(rows), cols=len(headers))
    table.style = "Table Grid"
    for index, header in enumerate(headers):
        cell = table.rows[0].cells[index]
        cell.text = ""
        run = cell.paragraphs[0].add_run(header)
        set_run_font(run, size=12, bold=True)
    for row_index, row in enumerate(rows, start=1):
        for col_index, value in enumerate(row):
            cell = table.rows[row_index].cells[col_index]
            cell.text = ""
            run = cell.paragraphs[0].add_run(str(value))
            set_run_font(run, size=12)
    document.add_paragraph()


def load_all(directory: Path) -> pd.DataFrame:
    frames = [pd.read_csv(path) for path in sorted(directory.rglob("all_results.csv"))]
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def pooled_gain(part: pd.DataFrame, column: str) -> float:
    base = float(part["cost_pass_all"].sum())
    return 100.0 * (base - float(part[column].sum())) / base if base else float("nan")


def ensemble_window_gains(frame: pd.DataFrame) -> pd.DataFrame:
    part = frame[(frame["max_train"] == 20000) & (frame["model"].isin(ENSEMBLES))]
    rows = []
    for (task, model, n_pkts, seed), group in part.groupby(
        ["positive_labels", "model", "n_pkts", "seed"]
    ):
        rows.append(
            {
                "positive_labels": task,
                "model": model,
                "n_pkts": int(n_pkts),
                "seed": int(seed),
                "gain": pooled_gain(group, "cost_block_theory_realized"),
                "rho_avg": float(group["rho_avg"].mean()),
                "wait_median_ms": float(group["wait_median_ms"].mean()),
            }
        )
    seed_table = pd.DataFrame(rows)
    return seed_table.groupby(["positive_labels", "model", "n_pkts"], as_index=False).agg(
        gain=("gain", "mean"),
        rho_avg=("rho_avg", "mean"),
        wait_median_ms=("wait_median_ms", "mean"),
    )


def half_threshold_counts(frame: pd.DataFrame) -> dict:
    part = frame[(frame["n_pkts"] == 10) & (frame["max_train"] == 20000)]
    ensembles = part[part["model"].isin(ENSEMBLES)]
    return {
        "all_n": int(len(part)),
        "all_worse": int((part["cost_block_argmax"] > part["cost_pass_all"]).sum()),
        "all_equal": int((part["cost_block_argmax"] == part["cost_pass_all"]).sum()),
        "all_better": int((part["cost_block_argmax"] < part["cost_pass_all"]).sum()),
        "ens_n": int(len(ensembles)),
        "ens_worse": int((ensembles["cost_block_argmax"] > ensembles["cost_pass_all"]).sum()),
        "ens_better": int((ensembles["cost_block_argmax"] < ensembles["cost_pass_all"]).sum()),
    }


def sni_summary() -> pd.DataFrame:
    frames = []
    for path in sorted((ROOT / "results" / "run_cesnet-quic22").rglob("metadata_baselines.csv")):
        frames.append(pd.read_csv(path))
    frame = pd.concat(frames, ignore_index=True)
    part = frame[(frame["n_pkts"] == 10) & (frame["max_train"] == 20000)]
    return part.groupby(["positive_labels", "model"], as_index=False).agg(
        pr_auc=("pr_auc", "mean"),
        gain=("gain_tau_star_relative", "mean"),
    )

def tls100_comparison() -> pd.DataFrame:
    path = ROOT / "results" / "tls_100k_original_comparison.csv"
    return pd.read_csv(path) if path.exists() else pd.DataFrame()


def tls100_summary() -> pd.DataFrame:
    path = ROOT / "results" / "independent_tls_100k" / "summary_independent.csv"
    if not path.exists():
        return pd.DataFrame()
    frame = pd.read_csv(path)
    return frame[(frame["n_pkts"] == 10) & (frame["max_train"] == 20000)]


def article() -> Document:
    table1 = pd.read_csv(ROOT / "table_1.csv")
    table2 = pd.read_csv(ROOT / "table_2.csv")
    table3 = pd.read_csv(ROOT / "table_3.csv")
    sensitivity = pd.read_csv(ROOT / "cost_sensitivity_realized.csv")
    tls100_cmp = tls100_comparison()
    tls100 = tls100_summary()
    quic100 = load_all(ROOT / "results" / "run_cesnet-quic22")
    tls200 = load_all(ROOT / "results" / "run_cesnet-tls22")
    s1m = load_all(ROOT / "results" / "independent_quic_s1m")
    windows_quic = ensemble_window_gains(quic100)
    windows_tls = ensemble_window_gains(tls200)
    half_quic = half_threshold_counts(quic100)
    half_tls = half_threshold_counts(tls200)
    half_s1m = half_threshold_counts(s1m)
    sni = sni_summary()
    document = Document()
    configure(document)

    add_p(document, "УДК 004.056.53; 004.724; 007.52", first_line=False)
    add_p(
        document,
        "Журнал «Строительные и дорожные машины». Раздел: Робототехника. Научная специальность: 2.5.4. Роботы, мехатроника и робототехнические системы",
        first_line=False,
    )
    add_p(
        document,
        "Исследование алгоритмов классификации защищённого трафика TLS/QUIC для задач интеллектуальной блокировки на уровне серверного прокси",
        bold=True,
        center=True,
        first_line=False,
    )
    add_p(document, "Блинова Кристина Витальевна", center=True, first_line=False)
    add_p(
        document,
        "Студентка, ФГБОУ ВО «Поволжский государственный университет телекоммуникаций и информатики», 443090, г. Самара, Московское шоссе, д. 77, Россия, kristis-03@mail.ru",
        center=True,
        first_line=False,
    )
    add_p(document, "Волгин Вадим Николаевич", center=True, first_line=False)
    add_p(
        document,
        "Студент, ФГБОУ ВО «Поволжский государственный университет телекоммуникаций и информатики», 443090, г. Самара, Московское шоссе, д. 77, Россия, vadya.volgin@vk.com",
        center=True,
        first_line=False,
    )
    add_p(document, "Исмазиева Анастасия Галимбековна", center=True, first_line=False)
    add_p(
        document,
        "Студентка, ФГБОУ ВО «Поволжский государственный университет телекоммуникаций и информатики», 443090, г. Самара, Московское шоссе, д. 77, Россия, cmegumi@mail.ru",
        center=True,
        first_line=False,
    )
    add_p(document, "Баженов Артем Эдуардович", center=True, first_line=False)
    add_p(
        document,
        "Старший преподаватель; кафедра Программной Инженерии, ФГБОУ ВО «Поволжский государственный университет телекоммуникаций и информатики», 443090, г. Самара, Московское шоссе, д. 77, Россия, a.bazhenov@psuti.ru",
        center=True,
        first_line=False,
    )
    add_h(document, "Аннотация")
    add_p(
        document,
        "Рассматривается решение серверного прокси о блокировке потоков TLS 1.3 и QUIC по метаданным первых пакетов. "
        "Такое решение относится к интеллектуальной обработке информации в контуре управления автоматизированных и робототехнических систем. "
        "Цель работы — проверить, уменьшает ли порог, выбранный по цене ошибок и средней доле уже переданного потока, "
        "расчётные потери относительно пропуска всех потоков, если стоимость каждого тестового потока считается по его "
        "собственной доле. На открытых выборках CESNET-QUIC22 и CESNET-TLS22 выполнены бинарные задачи сервисных меток. "
        "Использованы временное разбиение, изотоническая калибровка вероятностей и выбор порога вне тестовой части. "
        "На экспорте CESNET-QUIC22 S из 1 000 000 потоков для задачи google-www расчёт по средней доле даёт положительный "
        "выигрыш Random Forest и градиентного бустинга, тогда как расчёт по пакетной доле каждого потока меняет знак на "
        "отрицательный. Заблокированные положительные потоки этой задачи к моменту решения уже передали большую часть "
        "пакетов. На крупных экспортах положительный знак сохраняется в шести из восьми пар «задача — ансамбль». Для TLS "
        "последовательность первых пакетов CESNET не содержит пакеты с нулевой полезной нагрузкой, поэтому оценки доли "
        "переданного и связанного с ней выигрыша трактуются как сценарные. Недельный перенос TLS с недели W-2021-40 на "
        "W-2021-41 сохранил положительный сценарный выигрыш во всех 20 запусках. Метки описывают сервисы, а не атаки. "
        "Результаты не подтверждают готовность автоматической блокировки без эксплуатационной проверки.",
    )
    add_p(
        document,
        "Ключевые слова: TLS 1.3, QUIC, зашифрованный трафик, классификация, серверный прокси, интеллектуальное управление, цена ошибок, доля переданного потока.",
        first_line=False,
    )
    add_p(
        document,
        "Study of TLS/QUIC Encrypted Traffic Classification Algorithms for Intelligent Blocking at the Server Proxy",
        bold=True,
        center=True,
        first_line=False,
    )
    add_p(document, "Blinova Kristina Vitalievna", center=True, first_line=False)
    add_p(
        document,
        "Student, Federal State Budgetary Educational Institution of Higher Education “Povolzhskiy State University of Telecommunications and Informatics”, 77 Moskovskoye Shosse, Samara, 443090, Russia, kristis-03@mail.ru",
        center=True,
        first_line=False,
    )
    add_p(document, "Volgin Vadim Nikolaevich", center=True, first_line=False)
    add_p(
        document,
        "Student, Federal State Budgetary Educational Institution of Higher Education “Povolzhskiy State University of Telecommunications and Informatics”, 77 Moskovskoye Shosse, Samara, 443090, Russia, vadya.volgin@vk.com",
        center=True,
        first_line=False,
    )
    add_p(document, "Ismazieva Anastasia Galimbekovna", center=True, first_line=False)
    add_p(
        document,
        "Student, Federal State Budgetary Educational Institution of Higher Education “Povolzhskiy State University of Telecommunications and Informatics”, 77 Moskovskoye Shosse, Samara, 443090, Russia, cmegumi@mail.ru",
        center=True,
        first_line=False,
    )
    add_p(document, "Bazhenov Artem Eduardovich", center=True, first_line=False)
    add_p(
        document,
        "Senior Lecturer; Department of Software Engineering, Federal State Budgetary Educational Institution of Higher Education “Povolzhskiy State University of Telecommunications and Informatics”, 77 Moskovskoye Shosse, Samara, 443090, Russia, a.bazhenov@psuti.ru",
        center=True,
        first_line=False,
    )
    add_h(document, "Abstract")
    add_p(
        document,
        "The paper studies a server-proxy decision to block TLS 1.3 and QUIC flows from early packet metadata. "
        "The decision belongs to intelligent information processing in the control loop of automated and robotic systems. "
        "The aim is to test whether a threshold chosen from error costs and the mean share of a flow already transmitted "
        "reduces estimated losses relative to passing all flows when the cost of every test flow is computed from its own "
        "transmitted share. Binary service-label tasks were evaluated on the public CESNET-QUIC22 and CESNET-TLS22 datasets. "
        "The protocol used temporal splitting, isotonic probability calibration and threshold selection outside the test part. "
        "On the 1,000,000-flow CESNET-QUIC22 S export, the mean-share calculation for google-www remains positive for Random "
        "Forest and gradient boosting, whereas the per-flow packet-share calculation changes the sign to negative. Blocked "
        "positive flows in this task had already transmitted most of their packets by decision time. Across the large exports, "
        "a positive sign remains in six of eight task–ensemble pairs. For TLS, the CESNET first-packet sequence omits "
        "zero-payload packets, so transmitted-share and gain values are treated as scenario estimates. Week-to-week TLS "
        "transfer from W-2021-40 to W-2021-41 kept a positive scenario gain in all 20 runs. The labels describe services "
        "rather than attacks. The results do not establish readiness for automatic blocking without operational validation.",
    )
    add_p(
        document,
        "Keywords: TLS 1.3, QUIC, encrypted traffic, classification, server proxy, intelligent control, error cost, transmitted-flow share.",
        first_line=False,
    )
    add_h(document, "Data availability")
    add_p(
        document,
        "The CESNET datasets are available through DataZoo: https://github.com/CESNET/cesnet-datazoo. Experiment scripts, source flow exports, checked tables and the independent recalculation are available at https://github.com/eveeny93-hash/article.",
    )

    add_h(document, "1. Введение")
    add_p(
        document,
        "Значительная часть пользовательских сервисов передаётся через TLS 1.3 и QUIC поверх UDP (Rescorla, 2018; Iyengar, Thomson, 2021; Thomson, Turner, 2021). Прокси, который не завершает шифрование, не видит полезную нагрузку и опирается на размеры, направления и интервалы первых пакетов. Решение принимается до завершения потока и является необратимым: часть данных уже передана, а ложная блокировка лишает пользователя легитимного ресурса. Поэтому важны не только показатели классификации, но и правило, превращающее вероятность в действие.",
    )
    add_p(
        document,
        "Для специальности 2.5.4 существенны методы интеллектуального управления и обработка информации в реальном времени в робототехнических и мехатронных системах. Автоматизированная строительная или дорожная машина обменивается сервисным и управляющим трафиком через защищённые соединения, а шлюз или серверный прокси должен решить, пропускать поток или ограничить его, не расшифровывая содержимое (Шоколов и др., 2026; Олейник и др., 2026). Настоящая работа рассматривает алгоритмы классификации и правило интеллектуальной блокировки для такого решения. Экспериментальная проверка выполнена на открытых выборках CESNET, где метки описывают сервисы, а не каналы управления конкретной машиной.",
    )
    add_p(
        document,
        "Цель работы — проверить, уменьшает ли порог по цене ошибок расчётные потери относительно пропуска всех потоков, если стоимость уже переданной части считается отдельно для каждого потока. Соотношение цены ложной блокировки и цены пропуска 20:1 остаётся сценарным допущением и не получено из эксплуатационной статистики. Научная новизна состоит в раздельной оценке порога по средней доле переданного и фактической доли каждого потока, в проверке согласованности пакетных счётчиков CESNET для TLS и QUIC и в воспроизводимом пересчёте главных таблиц из сохранённых вероятностей и исходных потоков.",
    )
    add_p(
        document,
        "Практическая постановка связана с интеллектуальной блокировкой на уровне серверного прокси: система должна решить, пропускать поток или ограничить его, не расшифровывая содержимое. Для такой задачи недостаточно высокой Accuracy. Если ложная блокировка дороже пропуска целевого потока, порог 0,5 может увеличивать суммарные потери. Кроме того, к моменту решения часть целевого потока уже прошла, поэтому экономия от блокировки зависит от доли оставшегося трафика. Эти два обстоятельства определяют модель стоимости, использованную ниже.",
    )
    add_p(
        document,
        "Работа не ставит задачу обнаружения вредоносной активности. Метки CESNET описывают сервисы. Полученные оценки относятся к расчётной стоимости решения на открытых выборках и не заменяют проверку на трафике конкретной сети.",
    )

    add_h(document, "2. Обзор литературы")
    add_p(
        document,
        "Классификация трафика перешла от портов и сигнатур к статистическим признакам и обучаемым моделям (Гетьман и др., 2017). Для прокси важна ранняя классификация по первым пакетам (Bernaille et al., 2006). Предобученные модели последовательностей, например ET-BERT (Lin et al., 2022), требуют отдельной оценки вычислительных затрат и здесь не рассматриваются. Для TLS открытые поля рукопожатия сочетают с метаданными потока (Anderson et al., 2018), однако Encrypted Client Hello сокращает доступность имени сервера (Rescorla et al., 2026). Для QUIC опубликована классификация сервисов на CESNET-QUIC22 (Luxemburk et al., 2023); для TLS исследована классификация с отказом от прогноза (Luxemburk, Čejka, 2023).",
    )
    add_p(
        document,
        "В решении прокси используются отказ при низкой уверенности (Chow, 1970), обучение с учётом цены ошибок (Elkan, 2001) и калибровка вероятностей (Guo et al., 2017; Zadrozny, Elkan, 2002). Временной тест должен идти позже обучения (Arp et al., 2022; Bergmeir, Benítez, 2012). Наборы CESNET распространяются через DataZoo (CESNET, 2026). Реализация опирается на scikit-learn (Pedregosa et al., 2011); интервалы по тестовым потокам связаны с бутстрэпом (Efron, Tibshirani, 1993), качество вероятностей — с показателем Брайера (Brier, 1950).",
    )
    add_p(
        document,
        "В большинстве работ по классификации защищённого трафика основным итогом остаются Accuracy, F1 или PR-AUC. Для прокси эти показатели описывают качество прогноза, но не стоимость необратимого действия. Если решение принимается после прохождения части потока, цена пропуска и цена блокировки зависят ещё и от того, какая доля соединения уже недоступна для ограничения. Поэтому в данной работе классификатор рассматривается как вход правила решения, а главным итогом служит расчётный выигрыш относительно пропуска всех потоков.",
    )
    add_p(
        document,
        "Для автоматизированных и автономных систем отдельно исследуются уязвимости контура управления и интеллектуальное обнаружение сетевых воздействий (Шоколов и др., 2026; Олейник и др., 2026). Эти работы показывают, что качество решающего правила зависит от строения обмена и от цены ложного решения. Здесь та же постановка применяется к ранней классификации TLS/QUIC: модель даёт вероятность, а прокси выбирает действие по цене ошибок и по уже переданной доле потока.",
    )

    add_h(document, "3. Материалы и методы")
    add_h(document, "3.1. Модель решения прокси")
    add_p(
        document,
        "Пусть p — откалиброванная вероятность целевого класса, c_лб — цена ложной блокировки, c_п — цена пропуска целевого потока. Без учёта уже переданной доли блокировка не хуже пропуска при p ≥ c_лб / (c_лб + c_п). Если к моменту решения прошла доля q, блокировка целевого потока предотвращает только остаток 1 − q, и порог повышается:",
    )
    add_formula(document, "τ(q) = c_лб / (c_лб + c_п (1 − q)).", "1")
    add_p(
        document,
        "Если для всех заблокированных положительных потоков используется одна средняя доля q_ср, оцененная по положительным потокам обучающей части, стоимость решения равна c_лб·FP + c_п·FN + c_п·q_ср·TP. Такой расчёт корректен только если заблокированные положительные потоки в среднем передали ту же долю, что и все положительные потоки обучающей части.",
    )
    add_p(
        document,
        "Для каждого потока i задаётся q_i = n_набл,i / n_полн,i после проверки неотрицательности и условия n_набл,i ≤ n_полн,i. Стоимость решения:",
    )
    add_formula(
        document,
        "C_i = c_лб, если поток ложно заблокирован; C_i = c_п·q_i, если целевой поток заблокирован; C_i = c_п, если целевой поток пропущен; иначе C_i = 0.",
        "2",
    )
    add_p(
        document,
        "База сравнения едина: пропуск всех потоков, C_pass,i = c_п для целевого потока и 0 иначе. Экономический выигрыш",
    )
    add_formula(document, "G = (Σ C_pass − Σ C_decision) / Σ C_pass · 100%.", "3")
    add_p(
        document,
        "Величины q безразмерны, стоимости выражены в условных единицах модели. Функции estimate_transmitted_fraction(), calculate_blocking_cost(), calculate_pass_cost() и calculate_economic_gain() реализованы в модуле расчёта стоимости. Для QUIC n_набл — число пакетов окна решения, n_полн = PACKETS + PACKETS_REV. На коротких потоках длина PPI совпадает с этим счётчиком, поэтому q является согласованной пакетной долей. Это всё ещё не измерение полезных байтов. Для TLS PPI не содержит пакеты с нулевой полезной нагрузкой, а PACKETS и PACKETS_REV их учитывают. Деление одного счётчика на другой даёт смешанную пакетную долю. Если ACK и полезный трафик нельзя разделить, такая оценка остаётся сценарной.",
    )
    add_p(
        document,
        "Иллюстративная матрица ошибок на 1000 потоках сохраняет методический смысл и не является измерением на CESNET. Пусть 200 потоков целевые, 800 легитимные, TP = 180, FP = 40, FN = 20, TN = 760. Тогда Accuracy = 0,94. При цене 20:1 блокировка по прогнозу даёт 40·20 + 20·1 = 820 условных единиц потерь, а пропуск всех соединений — 200. Высокая Accuracy не означает выгодного решения.",
    )
    add_table(
        document,
        ["", "Истинно целевой", "Истинно легитимный"],
        [["Предсказан целевой", "TP = 180", "FP = 40"], ["Предсказан легитимный", "FN = 20", "TN = 760"]],
        "Таблица 1. Условная матрица ошибок на 1000 потоках. Числа заданы для арифметической иллюстрации.",
    )

    add_h(document, "3.2. Данные")
    add_p(
        document,
        "Использованы CESNET-QUIC22 XS на 100 000 потоков, CESNET-QUIC22 S на 1 000 000 потоков, CESNET-TLS22 XS на 200 000 потоков с полем даты за 4–17 октября 2021 г. и повторно экспортированный CESNET-TLS22 XS на 100 000 потоков. Наборы получены через CESNET DataZoo (CESNET, 2026). Экспорты потоков, использованные в пересчёте, скрипты эксперимента и проверяемые таблицы размещены в репозитории авторов: https://github.com/eveeny93-hash/article (Блинова и др., 2026). Выборка TLS на 100 000 потоков восстановлена командой экспорта с seed 42 и порядком строк DataZoo: в TLS22 нет TIME_FIRST, а у этого экспорта нет поля даты. Основные TLS-таблицы текущей ревизии по-прежнему опираются на календарный экспорт 200 000 потоков.",
    )
    add_p(
        document,
        "Основные задачи: google-www и google-services для QUIC, google-www и office-365 для TLS. Дополнительно на TLS 200 000 потоков сохранены задачи microsoft-update и seznam-media. Окно решения — 10 пакетов и не более 500 мс. Обучение ограничено 20 000 потоками, seed 42, 43 и 44. Признаки строятся только из окна решения. Разбиение expanding walk-forward: обучение, настройка, калибровка, выбор порога и тест идут последовательно. Порог на тесте не подбирается. Вероятности калибруются изотонической регрессией на отдельной части.",
    )
    add_p(
        document,
        "Независимый пересчёт не читает готовый столбец выигрыша. Он берёт сохранённые вероятности тестовых потоков, восстанавливает решение p ≥ τ(q_ср) и заново считает q_i по исходному экспорту потоков. Недельный перенос обучается на W-2021-40 и проверяется на всей неделе W-2021-41, seed 42–46, обучение не более 30 000 потоков.",
    )
    add_p(
        document,
        "Прокси видит заголовки сетевого и транспортного уровней, размеры и направления пакетов и интервалы между ними. TLS 1.3 шифрует большую часть рукопожатия; открытым может оставаться ClientHello, но Encrypted Client Hello скрывает часть параметров, включая имя сервера (Rescorla, 2018; Rescorla et al., 2026). QUIC работает поверх UDP, использует TLS 1.3 и может мигрировать между путями, поэтому признаки собираются по соединению и временному окну (Iyengar, Thomson, 2021; Thomson, Turner, 2021). Решение принимается в момент td = min(tN, T), где N = 10, T = 500 мс. Пакеты после первого пропуска и пакеты позже T в признаки не входят.",
    )

    add_h(document, "3.3. Признаки, алгоритмы и схема проверки")
    add_p(
        document,
        "Признаки окна: число учтённых пакетов, число пакетов и байтов по направлениям, доля исходящих пакетов, среднее, максимум и стандартное отклонение размера, среднее и стандартное отклонение интервала, время последнего учтённого пакета и размеры первых десяти пакетов со знаком направления. Содержимое пакетов не используется. Полная длина потока в признаки не входит.",
    )
    add_p(
        document,
        "Сравнивались семь алгоритмов scikit-learn: Random Forest, SVM с RBF-ядром, k-NN, градиентный бустинг, MLP, логистическая регрессия и дерево решений. Для SVM, k-NN, MLP и логистической регрессии признаки стандартизовались. Гиперпараметры выбирались на части настройки по PR-AUC. Основной экономический показатель — выигрыш порога τ(q_ср) при фактической стоимости каждого потока. Порог τ* выбирается на пороговой части по стоимости со средней долей; на тесте его стоимость также может быть пересчитана по каждому потоку. Порог 0,5 сохраняется как контрольный вариант.",
    )
    add_p(
        document,
        "Для QUIC порядок потоков задаёт TIME_FIRST. Для TLS 200 000 потоков используется поле даты. Для TLS 100 000 потоков календарной даты нет, поэтому фолды режутся по порядку строк экспорта. Календарные границы фолдов сохранены в репозитории https://github.com/eveeny93-hash/article. Тестовые части не пересекаются с обучением, настройкой, калибровкой и выбором порога. Для QUIC S пересечение клиентских, ASN- и доменных групп между обучением и тестом составляет примерно 0,60–0,75, поэтому потоки нельзя считать независимыми наблюдениями разных пользователей.",
    )
    add_table(
        document,
        ["Выборка", "Фолд", "Обучение", "Тест"],
        [
            ["QUIC XS 100 000", "1", "2022-10-31…11-10", "2022-11-20…22"],
            ["QUIC XS 100 000", "3", "2022-10-31…11-15", "2022-11-25…28"],
            ["QUIC S 1 000 000", "1", "2022-10-31…11-10", "2022-11-21…22"],
            ["QUIC S 1 000 000", "3", "2022-10-31…11-15", "2022-11-25…28"],
            ["TLS 200 000", "1", "2021-10-04…09", "2021-10-14"],
            ["TLS 200 000", "3", "2021-10-04…11", "2021-10-17"],
            ["TLS 100 000", "1", "строки 0…69999", "строки 70000…79999"],
            ["TLS 100 000", "3", "строки 0…89999", "строки 90000…99999"],
        ],
        "Таблица 2. Границы крайних фолдов. Для TLS 100 000 указан порядок строк, потому что календарная дата в этом экспорте отсутствует.",
    )
    add_p(
        document,
        "Качество классификации оценивалось по PR-AUC, F1 и ECE. Экономический итог считался после калибровки и после фиксации порога. Для каждого seed и каждого тестового фолда сохранялись вероятности, решения и стоимости. Среднее и стандартное отклонение в таблицах рассчитаны по этим запускам, а не подобраны вручную.",
    )

    add_h(document, "4. Результаты")
    add_h(document, "4.1. Качество классификации")
    rows = []
    ensembles = table1[table1["model"].isin(list(ENSEMBLES))]
    ensembles = ensembles[ensembles["positive_labels"].isin(["google-www", "google-services", "office-365"])]
    for _, row in ensembles.iterrows():
        rows.append(
            [
                row["dataset"],
                row["positive_labels"],
                "RF" if row["model"] == "Random Forest" else "GB",
                fmt(row["pr_auc_mean"], 3),
                fmt(row["pr_auc_sd"], 3),
                fmt(row["f1_mean"], 3),
                fmt(row["ece_mean"], 4),
            ]
        )
    add_table(
        document,
        ["Выборка", "Задача", "Модель", "PR-AUC", "sd", "F1", "ECE"],
        rows,
        "Таблица 3. Качество ансамблей при N = 10 и обучении на 20 000 потоках. Среднее и стандартное отклонение рассчитаны по seed и фолдам.",
    )
    add_p(
        document,
        "На QUIC google-www качество ниже, чем на остальных основных задачах: PR-AUC Random Forest около 0,68, градиентного бустинга около 0,74. Это согласуется с малым и неустойчивым экономическим эффектом именно в этой задаче. В таблицах 3 и 4 дополнительно приведены значения повторного TLS-прогона на 100 000 потоках. Полные значения по семи алгоритмам приведены в дополнительных материалах репозитория https://github.com/eveeny93-hash/article (Блинова и др., 2026).",
    )
    rows = []
    others = table1[~table1["model"].isin(list(ENSEMBLES))]
    others = others[others["positive_labels"].isin(["google-www", "google-services", "office-365"])]
    for _, row in others.iterrows():
        rows.append(
            [
                row["dataset"].replace("CESNET-", ""),
                row["positive_labels"],
                row["model"],
                fmt(row["pr_auc_mean"], 3),
                fmt(row["f1_mean"], 3),
            ]
        )
    add_table(
        document,
        ["Выборка", "Задача", "Алгоритм", "PR-AUC", "F1"],
        rows,
        "Таблица 4. Остальные алгоритмы на тех же выборках. Эти модели не используются как основание для вывода об устойчивом экономическом выигрыше.",
    )
    add_p(
        document,
        "На QUIC google-www PR-AUC SVM, k-NN, логистической регрессии и MLP остаётся низким. На TLS google-www ансамбли заметно сильнее линейных и ядерных моделей. Эти различия относятся к классификации сервисных меток и сами по себе не обосновывают блокировку. ECE ансамблей текущего прогона не превышает 0,011, однако низкое ECE не служит основанием для блокировки.",
    )
    sni_rows = []
    for _, row in sni.iterrows():
        sni_rows.append(
            [
                row["positive_labels"],
                row["model"],
                fmt(row["pr_auc"], 5),
                fmt(100.0 * row["gain"]),
            ]
        )
    add_table(
        document,
        ["Задача", "Метод", "PR-AUC", "Выигрыш при τ*, %"],
        sni_rows,
        "Таблица 5. Диагностические методы SNI-only и ASN-only на QUIC XS 100 000, N = 10, обучение 20 000.",
    )
    add_p(
        document,
        "SNI-результат не является независимой проверкой: в описаниях CESNET домен участвует в формировании сервисных меток, а доступность SNI прокси к моменту решения не проверялась. Если имя сервера скрыто, остаются модели по размерам пакетов, и их выигрыш ниже. ASN-only ничего не блокирует.",
    )
    add_figure(
        document,
        ROOT / "figures" / "reliability_diagram_s1m_google_www.png",
        "Рисунок 1. Диаграмма надёжности, QUIC google-www, 1 000 000 потоков. Источник: сохранённые вероятности повторного прогона в репозитории https://github.com/eveeny93-hash/article.",
        12.5,
    )

    add_h(document, "4.2. Порог 0,5")
    add_p(
        document,
        f"Стоимость порога 0,5 в текущих прогонах использует фактическую пакетную долю потока. На QUIC XS 100 000 при N = 10 и обучении на 20 000 потоках потери выше пропуска всех потоков в {half_quic['all_worse']} из {half_quic['all_n']} сочетаний, равны пропуску в {half_quic['all_equal']} и ниже пропуска в {half_quic['all_better']}. У ансамблей потери выше пропуска во всех {half_quic['ens_n']} сочетаниях. На QUIC S 1 000 000 ансамбли проигрывают пропуску во всех {half_s1m['ens_n']} сочетаниях. На TLS 200 000 картина иная: из {half_tls['all_n']} сочетаний потери выше пропуска в {half_tls['all_worse']}, равны в {half_tls['all_equal']} и ниже в {half_tls['all_better']}; у ансамблей порог 0,5 хуже пропуска в {half_tls['ens_worse']} из {half_tls['ens_n']} и лучше в {half_tls['ens_better']}. Поэтому вывод о почти повсеместной невыгодности порога 0,5 нельзя переносить на TLS 200 000 без оговорки. Эти TLS-стоимости остаются сценарными из-за смешанных счётчиков.",
    )

    add_h(document, "4.3. Экономический выигрыш по фактической доле потока")
    rows = []
    for _, row in table2.iterrows():
        if row["positive_labels"] not in {"google-www", "google-services", "office-365"}:
            continue
        rows.append(
            [
                row["dataset"].replace("CESNET-", ""),
                row["positive_labels"],
                "RF" if row["model"] == "Random Forest" else "GB",
                fmt(row["gain_mean_rho_percent"]),
                fmt(row["gain_realized_percent"]),
                fmt(row["gain_realized_sd"]),
                fmt(row["rho_mean_blocked_positive"], 2),
            ]
        )
    add_table(
        document,
        ["Выборка", "Задача", "Модель", "G, ср. доля, %", "G, факт. доля, %", "sd", "q блок. полож."],
        rows,
        "Таблица 6. Выигрыш относительно пропуска всех потоков, %. Для TLS фактическая доля получена из смешанных пакетных счётчиков и является сценарной.",
    )
    add_p(
        document,
        "На CESNET-QUIC22 S из 1 000 000 потоков расчёт по средней доле для google-www даёт +3,12% для Random Forest и +1,56% для градиентного бустинга. Независимый пересчёт по вероятностям и исходным потокам дал −1,14% и −2,66% при фактической пакетной доле. Средняя доля положительных потоков около 0,51, тогда как заблокированные положительные потоки уже передали в среднем 0,878 и 0,831. Поэтому блокировка снимает меньший остаток вреда, чем предполагал расчёт по средней доле.",
    )
    add_p(
        document,
        "На повторном прогоне QUIC XS из 100 000 потоков задача google-www также не даёт устойчивого положительного эффекта: Random Forest −3,62%, градиентный бустинг +0,18%. На задаче google-services знак остаётся положительным.",
    )
    if not tls100_cmp.empty:
        def cmp_row(positive, model):
            part = tls100_cmp[(tls100_cmp["positive_labels"] == positive) & (tls100_cmp["model"] == model)].iloc[0]
            return part

        rf_www = cmp_row("google-www", "Random Forest")
        gb_www = cmp_row("google-www", "Градиентный бустинг")
        rf_off = cmp_row("office-365", "Random Forest")
        gb_off = cmp_row("office-365", "Градиентный бустинг")
        add_p(
            document,
            "Повторный экспорт TLS на 100 000 потоков позволяет проверить исходные табличные значения той выборки. "
            f"При seed 42, N = 10 и обучении на 20 000 потоках расчёт по средней доле дал "
            f"{fmt(rf_www['new_mean_rho_percent'])}% и {fmt(gb_www['new_mean_rho_percent'])}% на google-www "
            f"и {fmt(rf_off['new_mean_rho_percent'])}% и {fmt(gb_off['new_mean_rho_percent'])}% на office-365. "
            f"Исходная статья сообщала {fmt(rf_www['original_reported_mean_rho_percent'])}%, "
            f"{fmt(gb_www['original_reported_mean_rho_percent'])}%, "
            f"{fmt(rf_off['original_reported_mean_rho_percent'])}% и "
            f"{fmt(gb_off['original_reported_mean_rho_percent'])}%. "
            "Стоимость пропуска совпала: 877 и 1032. Сами проценты совпали не полностью; расхождение составляет "
            f"{fmt(rf_www['mean_rho_minus_original_pp'])}, {fmt(gb_www['mean_rho_minus_original_pp'])}, "
            f"{fmt(rf_off['mean_rho_minus_original_pp'])} и {fmt(gb_off['mean_rho_minus_original_pp'])} п.п. "
            "Числа не подгонялись. По смешанной пакетной доле каждого потока тот же seed 42 дал "
            f"{fmt(rf_www['new_realized_percent'])}% и {fmt(gb_www['new_realized_percent'])}% на google-www "
            f"и {fmt(rf_off['new_realized_percent'])}% и {fmt(gb_off['new_realized_percent'])}% на office-365.",
        )
    if not tls100.empty:
        def sum_row(positive, model):
            return tls100[(tls100["positive_labels"] == positive) & (tls100["model"] == model)].iloc[0]

        rf_www_s = sum_row("google-www", "Random Forest")
        gb_www_s = sum_row("google-www", "Градиентный бустинг")
        rf_off_s = sum_row("office-365", "Random Forest")
        gb_off_s = sum_row("office-365", "Градиентный бустинг")
        add_p(
            document,
            "По трём seed 42–44 на TLS 100 000 смешанная доля каждого потока дала "
            f"{fmt(rf_www_s['gain_realized_percent'])}% ± {fmt(rf_www_s['gain_realized_sd'])} и "
            f"{fmt(gb_www_s['gain_realized_percent'])}% ± {fmt(gb_www_s['gain_realized_sd'])} на google-www, "
            f"{fmt(rf_off_s['gain_realized_percent'])}% ± {fmt(rf_off_s['gain_realized_sd'])} и "
            f"{fmt(gb_off_s['gain_realized_percent'])}% ± {fmt(gb_off_s['gain_realized_sd'])} на office-365. "
            "Эти TLS-оценки остаются сценарными. На 64 313 коротких потоках этой выборки длина PPI меньше агрегатного счётчика во всех случаях; среднее число неучтённых пакетов 10,50.",
        )
    add_p(
        document,
        "Для восьми пар на TLS 200 000 и QUIC 1 000 000 фактический или сценарный выигрыш положителен в шести парах: TLS google-www, TLS office-365 и QUIC google-services у обоих ансамблей. Отрицательны обе модели на QUIC google-www. TLS-значения остаются сценарными из-за смешанных счётчиков. Дополнительные TLS-задачи microsoft-update и seznam-media сохранены в дополнительных материалах репозитория https://github.com/eveeny93-hash/article (Блинова и др., 2026); seznam-media у Random Forest даёт лишь 0,14%.",
    )
    add_figure(
        document,
        ROOT / "figures" / "threshold_cost_curve_s1m_google_www.png",
        "Рисунок 2. Стоимость на тесте в зависимости от порога при фактической пакетной доле, QUIC google-www, 1 000 000 потоков. Источник: сохранённые вероятности и исходный экспорт потоков в репозитории https://github.com/eveeny93-hash/article.",
        15.5,
    )

    add_h(document, "4.4. Счётчики TLS и доля переданного")
    add_p(
        document,
        "Проверка CESNET-TLS22 показала следующее. Во всех 129 743 коротких потоках экспорта 200 000 длина PPI строго меньше PACKETS + PACKETS_REV; среднее число неучтённых пакетов 10,50, медиана 10. Минимальный ненулевой размер пакета PPI равен 1 байту, то есть пустые пакеты в последовательность не входят. В выборке DataZoo из 5 000 потоков PPI_LEN совпадает с числом ненулевых элементов SIZE, но во всех проверенных потоках PPI_LEN меньше агрегатного пакетного счётчика; среднее число неучтённых пакетов в этой выборке равно 228,4, потому что выборка включает и длинные потоки. Флагов ACK и полного счётчика полезных байтов потока в доступных полях нет.",
    )
    add_p(
        document,
        "На тех же коротких TLS-потоках средняя смешанная доля окна 10 пакетов равна 0,427, а сценарная доля по пакетам полезной нагрузки внутри PPI равна 0,880. Смешанный подсчёт занижает долю уже переданного и поэтому может завышать экономию от блокировки. Для длинных TLS-потоков полное число пакетов полезной нагрузки неизвестно, потому что PPI ограничен 30 элементами. Отношение полезных байтов окна к L3-байтам потока также не является измерением: числитель и знаменатель имеют разный смысл. На QUIC S все 609 794 коротких потока имеют PPI_LEN, равный агрегатному счётчику, поэтому пакетная доля внутренне согласована.",
    )
    add_table(
        document,
        ["Сценарий", "n", "Средняя величина", "Статус"],
        [
            ["TLS, смешанные пакетные счётчики", "200 000", "0,343", "не полезные байты"],
            ["TLS, короткие потоки, смешанная доля окна", "129 743", "0,427", "занижена относительно PPI"],
            ["TLS, короткие потоки, доля пакетов PPI", "129 743", "0,880", "сценарий, не измерение"],
            ["QUIC S, пакетные счётчики", "1 000 000", "0,417", "согласованная пакетная доля"],
        ],
        "Таблица 7. Сравнение способов оценки доли переданного. Сценарные величины не являются измерением полезного объёма.",
    )
    add_p(
        document,
        "Сравнение способов оценки доли переданного выполнено на одних и тех же потоках и сохранено в дополнительных материалах репозитория https://github.com/eveeny93-hash/article (Блинова и др., 2026).",
    )

    add_h(document, "4.5. Чувствительность к цене ошибок")
    add_p(
        document,
        "Чувствительность пересчитана независимо: для каждого отношения цен берётся теоретический порог τ(q_ср), а стоимость каждого тестового потока считается по его собственной доле. При 20:1 эти значения совпадают с таблицей 6.",
    )
    sens_rows = []
    main_sens = sensitivity[
        sensitivity["positive_labels"].isin(["google-www", "google-services", "office-365"])
        & sensitivity["dataset"].isin(["CESNET-QUIC22 S 1m", "CESNET-TLS22 200k", "CESNET-QUIC22 XS 100k"])
    ]
    for dataset in ["CESNET-QUIC22 S 1m", "CESNET-QUIC22 XS 100k", "CESNET-TLS22 200k"]:
        part = main_sens[main_sens["dataset"] == dataset]
        for task in ["google-www", "google-services", "office-365"]:
            for model, short in (("Random Forest", "RF"), ("Градиентный бустинг", "GB")):
                series = part[(part["positive_labels"] == task) & (part["model"] == model)]
                if series.empty:
                    continue
                values = [
                    fmt(float(series[series["cost_ratio_fp_fn"] == ratio]["gain_realized_percent"].iloc[0]))
                    for ratio in (5.0, 10.0, 20.0, 50.0, 100.0)
                ]
                sens_rows.append([dataset.replace("CESNET-", ""), task, short, *values])
    add_table(
        document,
        ["Выборка", "Задача", "Модель", "5:1", "10:1", "20:1", "50:1", "100:1"],
        sens_rows,
        "Таблица 8. Выигрыш порога τ(q_ср) при фактической доле потока, %. TLS-значения сценарные.",
    )
    add_p(
        document,
        "На QUIC S google-www расчёт по средней доле при 20:1 остаётся слабо положительным, а расчёт по фактической доле отрицателен у обоих ансамблей. При отношении 5:1 фактический выигрыш остаётся слабо положительным (0,1% и 1,2%), а при 10:1, 20:1, 50:1 и 100:1 он отрицателен у обоих ансамблей. На QUIC google-services знак сохраняется положительным на всём проверенном диапазоне. TLS-чувствительность нельзя читать как измеренную экономию.",
    )
    add_figure(
        document,
        ROOT / "figures" / "cost_sensitivity_s1m_realized.png",
        "Рисунок 3. Выигрыш порога τ(q_ср) при фактической доле потока в зависимости от отношения цен, QUIC S. Источник: независимый пересчёт чувствительности в репозитории https://github.com/eveeny93-hash/article.",
        15.5,
    )

    add_h(document, "4.6. Окно наблюдения")
    win_rows = []
    for source, dataset in ((windows_quic, "QUIC XS 100k"), (windows_tls, "TLS 200k")):
        part = source[source["positive_labels"].isin(["google-www", "google-services", "office-365"])]
        for _, row in part.iterrows():
            win_rows.append(
                [
                    dataset,
                    row["positive_labels"],
                    "RF" if row["model"] == "Random Forest" else "GB",
                    str(int(row["n_pkts"])),
                    fmt(row["wait_median_ms"], 1),
                    fmt(row["rho_avg"], 2),
                    fmt(row["gain"]),
                ]
            )
    add_table(
        document,
        ["Выборка", "Задача", "Модель", "N", "tмед, мс", "q_ср", "G факт., %"],
        win_rows,
        "Таблица 9. Окно наблюдения: медианное время до решения, средняя доля и выигрыш по фактической доле. TLS-выигрыш сценарный.",
    )
    add_p(
        document,
        "На QUIC google-www увеличение окна повышает среднюю долю переданного, и фактический выигрыш при N = 10, 20 и 30 не становится устойчиво положительным. На QUIC google-services наибольший выигрыш получен при N = 10. На TLS значения остаются сценарными. Универсального оптимального окна текущий пересчёт не устанавливает. Время до решения измерено офлайн и в стоимость не включено.",
    )

    add_h(document, "4.7. Недельный перенос")
    rows = []
    for _, row in table3.iterrows():
        rows.append(
            [
                row["positive_labels"],
                "RF" if row["model"] == "Random Forest" else "GB",
                fmt(row["pr_auc_mean"], 3),
                fmt(row["pr_auc_sd"], 3),
                fmt(row["gain_realized_mixed_counters_percent"]),
                fmt(row["gain_realized_mixed_counters_sd"]),
            ]
        )
    add_table(
        document,
        ["Задача", "Модель", "PR-AUC", "sd", "G смеш., %", "sd"],
        rows,
        "Таблица 10. Перенос W-2021-40 → W-2021-41, N = 10, пять seed. Выигрыш TLS рассчитан по смешанным пакетным счётчикам.",
    )
    add_p(
        document,
        "Недельный перенос сохранил положительный сценарный выигрыш во всех 20 запусках. Получены 21,3% (sd 6,3), 27,1% (sd 3,6), 14,2% (sd 2,0) и 12,2% (sd 8,0). Для градиентного бустинга на office-365 один из seed дал лишь 1,57%. Разброс по seed велик, проверена одна пара недель, а TLS-доля остаётся смешанной. Поэтому вывод о календарном переносе формулируется только для этого повторённого сценарного расчёта.",
    )
    add_p(
        document,
        "Измеренная офлайн-задержка Random Forest в текущих прогонах составляет около 15,6 мс на QUIC XS, 19,4 мс на QUIC S и 14,8 мс на TLS 200 000. Эта величина характеризует время вывода модели в вычислительной среде эксперимента и не описывает пропускную способность реального прокси.",
    )

    add_h(document, "5. Обсуждение")
    add_p(
        document,
        "Главный содержательный результат состоит в том, что малый положительный выигрыш на QUIC google-www следует из расчёта по средней доле, а не из свойств самих заблокированных потоков. Когда стоимость считается по каждому потоку, модель блокирует уже почти завершённые целевые соединения, и расчётный выигрыш меняет знак. Для задач с меньшей фактической долей заблокированных потоков, например QUIC google-services, положительный знак сохраняется, но величина уменьшается.",
    )
    add_p(
        document,
        "TLS-результаты нельзя читать так же, как QUIC. Смешанные счётчики занижают долю переданного, поэтому сценарный выигрыш TLS, вероятно, завышен. Пока CESNET не даёт разделения ACK и полезного объёма, практический вывод для TLS должен оставаться ограниченным. Даже согласованная пакетная доля QUIC не равна доле полезных байтов.",
    )
    add_p(
        document,
        "Сравнение алгоритмов показывает, что экономический эффект нельзя выводить из одного показателя качества. Ансамбли дают более высокое PR-AUC, чем линейные и ядерные модели, но на QUIC google-www даже ансамбли не обеспечивают устойчивого положительного выигрыша при цене 20:1. Порог 0,5 на QUIC остаётся хуже пропуска всех потоков, что согласуется с высокой ценой ложной блокировки. На TLS 200 000 порог 0,5 иногда оказывается лучше пропуска, однако эти стоимости получены по смешанным счётчикам и не могут служить основанием для эксплуатационного решения.",
    )
    add_p(
        document,
        "Недельный перенос TLS показывает, что положительный сценарный выигрыш может сохраняться на следующей календарной неделе. Вместе с тем разброс по seed и проверка только одной пары недель не позволяют говорить об устойчивом временном обобщении. Автоматическая блокировка по полученным оценкам не рекомендуется без проверки на трафике конкретной сети, измерения реальных цен ошибок и эксплуатационных испытаний.",
    )
    add_p(
        document,
        "Для робототехнической или мехатронной системы полученное правило можно рассматривать как модуль супервизорного решения на шлюзе: классификатор обрабатывает ранние метаданные, а порог учитывает цену ошибки и уже прошедшую часть потока. Такой модуль относится к обработке информации в реальном времени, однако текущие выборки CESNET не содержат трафика конкретной строительной или дорожной машины. Поэтому практический перенос на контур управления машины требует отдельного измерения задержки, цены ложной блокировки и состава сервисных потоков.",
    )

    add_h(document, "6. Ограничения")
    add_p(
        document,
        "Повторный экспорт TLS на 100 000 потоков не имеет поля даты, поэтому его фолды следуют порядку строк, а не календарю. Исходные TLS-значения 14,9% и 15,4% на этой выборке точно не воспроизвелись. TLS-доля переданного не измеряет полезный объём. Метки CESNET описывают сервисы и не являются разметкой каналов управления роботом или строительной машиной. Цены 20:1 не получены из эксплуатационной статистики. Потоки QUIC пересекаются по клиентам, ASN и доменам между обучением и тестом. Недельный перенос проверен на одной паре недель и только для TLS. Повтор в другой аппаратной среде не выполнялся. Готовность промышленной блокировки результатами не подтверждается.",
    )

    add_h(document, "7. Заключение")
    add_p(
        document,
        "Расчёт по фактической пакетной доле меняет знак выигрыша на QUIC google-www: вместо примерно +3,1% и +1,5% получены −1,14% и −2,66% на выборке 1 000 000 потоков. Положительный знак на крупных экспортах сохраняется в шести из восьми пар «задача — ансамбль». Для TLS доля переданного по смешанным счётчикам занижена, и связанные с ней выводы должны формулироваться как сценарные. Таблицы качества, выигрыша и недельного переноса воспроизводятся из сохранённых результатов и отдельных seed, размещённых в репозитории https://github.com/eveeny93-hash/article. Практическая значимость ограничена расчётной оценкой на открытых выборках CESNET и не равна готовности автоматической блокировки.",
    )

    add_h(document, "Финансирование")
    add_p(document, "Исследование выполнено без привлечения внешнего финансирования.")
    add_h(document, "Вклад авторов")
    add_p(
        document,
        "Все авторы ознакомились с рукописью и согласны с её содержанием. Детализированное распределение вклада по CRediT авторы подтверждают при подаче.",
    )
    add_h(document, "Конфликт интересов")
    add_p(document, "Авторы заявляют об отсутствии конфликта интересов.")
    add_h(document, "Доступность данных и кода")
    add_p(
        document,
        "Наборы CESNET доступны через DataZoo: https://github.com/CESNET/cesnet-datazoo. Скрипты эксперимента, исходные экспорты потоков, проверяемые таблицы и независимый пересчёт размещены в открытом репозитории: https://github.com/eveeny93-hash/article (Блинова и др., 2026).",
    )
    add_h(document, "Этическое одобрение")
    add_p(
        document,
        "Исследование использует открытые обезличенные наборы сетевых потоков и не включает эксперименты с участием людей или животных.",
    )
    add_h(document, "Использование искусственного интеллекта")
    add_p(
        document,
        "При подготовке рукописи применялись средства автоматической проверки кода и сверки таблиц. Численные результаты получены расчётом по исходным потокам и сохранённым вероятностям. Авторы несут ответственность за содержание статьи.",
    )

    add_h(document, "Список литературы")
    references = [
        "Блинова К. В., Волгин В. Н., Исмазиева А. Г., Баженов А. Э. Материалы эксперимента по классификации TLS/QUIC [Электронный ресурс]. URL: https://github.com/eveeny93-hash/article (дата обращения: 24.12.2026).",
        "Гетьман А. И., Маркин Ю. В., Объеденков Д. О., Евстропов Е. Ф. Обзор задач и методов их решения в области классификации сетевого трафика // Труды Института системного программирования РАН. 2017. Т. 29, вып. 3. С. 117–150. DOI: 10.15514/ISPRAS-2017-29(3)-8.",
        "Олейник Д. С., Борткевич Н. А., Цебин Г. И., Зверев Д. Ю., Акулов А. П. Интеллектуальное обнаружение сетевых вторжений в инфраструктуру управления автономными системами на основе методов машинного обучения // Строительные и дорожные машины. 2026. Т. 70, № 9. С. 117–128. DOI: 10.25726/z2443-8212-2210-v.",
        "Шоколов Е. С., Харламов В. Н., Филиппов Ф. Д., Туровец П. К. Анализ уязвимостей автоматизированных систем управления строительной техникой и методах предотвращения несанкционированного управления // Строительные и дорожные машины. 2026. Т. 70, № 9. С. 62–73. DOI: 10.25726/p7653-5951-6451-y.",
        "Anderson B., Paul S., McGrew D. Deciphering malware’s use of TLS (without decryption) // Journal of Computer Virology and Hacking Techniques. 2018. Vol. 14. P. 195–211. DOI: 10.1007/s11416-017-0306-6.",
        "Arp D., Quiring E., Pendlebury F., Warnecke A., Pierazzi F., Wressnegger C., Cavallaro L., Rieck K. Dos and don’ts of machine learning in computer security // 31st USENIX Security Symposium. 2022. P. 3971–3988. URL: https://www.usenix.org/conference/usenixsecurity22/presentation/arp (дата обращения: 24.12.2026).",
        "Bergmeir C., Benítez J. M. On the use of cross-validation for time series predictor evaluation // Information Sciences. 2012. Vol. 191. P. 192–213. DOI: 10.1016/j.ins.2011.12.028.",
        "Bernaille L., Teixeira R., Akodkenou I., Soule A., Salamatian K. Traffic classification on the fly // ACM SIGCOMM Computer Communication Review. 2006. Vol. 36, no. 2. P. 23–26. DOI: 10.1145/1129582.1129589.",
        "Brier G. W. Verification of forecasts expressed in terms of probability // Monthly Weather Review. 1950. Vol. 78, no. 1. P. 1–3.",
        "CESNET DataZoo [Электронный ресурс]. URL: https://github.com/CESNET/cesnet-datazoo (дата обращения: 24.12.2026).",
        "Chow C. K. On optimum recognition error and reject tradeoff // IEEE Transactions on Information Theory. 1970. Vol. 16, no. 1. P. 41–46. DOI: 10.1109/TIT.1970.1054406.",
        "Efron B., Tibshirani R. J. An introduction to the bootstrap. New York: Chapman & Hall, 1993. 436 p.",
        "Elkan C. The foundations of cost-sensitive learning // Proceedings of the 17th International Joint Conference on Artificial Intelligence. 2001. P. 973–978.",
        "Guo C., Pleiss G., Sun Y., Weinberger K. Q. On calibration of modern neural networks // Proceedings of the 34th International Conference on Machine Learning. PMLR 70. 2017. P. 1321–1330.",
        "Iyengar J., Thomson M. QUIC: A UDP-based multiplexed and secure transport. RFC 9000. IETF, 2021. DOI: 10.17487/RFC9000.",
        "Lin X., Xiong G., Gou G., Li Z., Shi J., Yu J. ET-BERT: A contextualized datagram representation with pre-training transformers for encrypted traffic classification // Proceedings of the ACM Web Conference 2022. P. 633–642. DOI: 10.1145/3485447.3512217.",
        "Luxemburk J., Čejka T. Fine-grained TLS services classification with reject option // Computer Networks. 2023. Vol. 220. 109467. DOI: 10.1016/j.comnet.2022.109467.",
        "Luxemburk J., Hynek K., Čejka T., Lukačovič A., Šiška P. CESNET-QUIC22: A large one-month QUIC network traffic dataset from backbone lines // Data in Brief. 2023. Vol. 46. 108888. DOI: 10.1016/j.dib.2023.108888.",
        "Pedregosa F., Varoquaux G., Gramfort A., Michel V., Thirion B., Grisel O., Blondel M., Prettenhofer P., Weiss R., Dubourg V., Vanderplas J., Passos A., Cournapeau D., Brucher M., Perrot M., Duchesnay E. Scikit-learn: Machine learning in Python // Journal of Machine Learning Research. 2011. Vol. 12. P. 2825–2830.",
        "Rescorla E. The Transport Layer Security (TLS) Protocol Version 1.3. RFC 8446. IETF, 2018. DOI: 10.17487/RFC8446.",
        "Rescorla E., Oku K., Sullivan N., Wood C. A. TLS Encrypted Client Hello. RFC 9849. IETF, 2026. DOI: 10.17487/RFC9849.",
        "Thomson M., Turner S. Using TLS to secure QUIC. RFC 9001. IETF, 2021. DOI: 10.17487/RFC9001.",
        "Zadrozny B., Elkan C. Transforming classifier scores into accurate multiclass probability estimates // Proceedings of the 8th ACM SIGKDD International Conference on Knowledge Discovery and Data Mining. 2002. P. 694–699. DOI: 10.1145/775047.775151.",
    ]
    for item in references:
        add_ref(document, item)

    add_h(document, "References")
    english = [
        "Anderson, B., Paul, S., & McGrew, D. (2018). Deciphering malware’s use of TLS (without decryption). Journal of Computer Virology and Hacking Techniques, 14, 195–211. https://doi.org/10.1007/s11416-017-0306-6",
        "Arp, D., Quiring, E., Pendlebury, F., Warnecke, A., Pierazzi, F., Wressnegger, C., Cavallaro, L., & Rieck, K. (2022). Dos and don’ts of machine learning in computer security. 31st USENIX Security Symposium, 3971–3988. https://www.usenix.org/conference/usenixsecurity22/presentation/arp",
        "Bergmeir, C., & Benítez, J. M. (2012). On the use of cross-validation for time series predictor evaluation. Information Sciences, 191, 192–213. https://doi.org/10.1016/j.ins.2011.12.028",
        "Bernaille, L., Teixeira, R., Akodkenou, I., Soule, A., & Salamatian, K. (2006). Traffic classification on the fly. ACM SIGCOMM Computer Communication Review, 36(2), 23–26. https://doi.org/10.1145/1129582.1129589",
        "Blinova, K. V., Volgin, V. N., Ismazieva, A. G., & Bazhenov, A. E. (2026). Materials of the TLS/QUIC classification experiment. GitHub. https://github.com/eveeny93-hash/article",
        "Brier, G. W. (1950). Verification of forecasts expressed in terms of probability. Monthly Weather Review, 78(1), 1–3.",
        "CESNET. (2026). CESNET DataZoo. https://github.com/CESNET/cesnet-datazoo",
        "Chow, C. K. (1970). On optimum recognition error and reject tradeoff. IEEE Transactions on Information Theory, 16(1), 41–46. https://doi.org/10.1109/TIT.1970.1054406",
        "Efron, B., & Tibshirani, R. J. (1993). An introduction to the bootstrap. Chapman & Hall.",
        "Elkan, C. (2001). The foundations of cost-sensitive learning. Proceedings of the 17th International Joint Conference on Artificial Intelligence, 973–978.",
        "Get'man, A. I., Markin, Yu. V., Obiedkov, D. O., & Evstropov, E. F. (2017). Obzor zadach i metodov ikh resheniya v oblasti klassifikatsii setevogo trafika [Review of tasks and methods for their solution in network traffic classification]. Trudy Instituta sistemnogo programmirovaniya RAN, 29(3), 117–150. https://doi.org/10.15514/ISPRAS-2017-29(3)-8",
        "Guo, C., Pleiss, G., Sun, Y., & Weinberger, K. Q. (2017). On calibration of modern neural networks. Proceedings of the 34th International Conference on Machine Learning, PMLR 70, 1321–1330.",
        "Iyengar, J., & Thomson, M. (2021). QUIC: A UDP-based multiplexed and secure transport (RFC 9000). IETF. https://doi.org/10.17487/RFC9000",
        "Lin, X., Xiong, G., Gou, G., Li, Z., Shi, J., & Yu, J. (2022). ET-BERT: A contextualized datagram representation with pre-training transformers for encrypted traffic classification. Proceedings of the ACM Web Conference 2022, 633–642. https://doi.org/10.1145/3485447.3512217",
        "Luxemburk, J., & Čejka, T. (2023). Fine-grained TLS services classification with reject option. Computer Networks, 220, 109467. https://doi.org/10.1016/j.comnet.2022.109467",
        "Luxemburk, J., Hynek, K., Čejka, T., Lukačovič, A., & Šiška, P. (2023). CESNET-QUIC22: A large one-month QUIC network traffic dataset from backbone lines. Data in Brief, 46, 108888. https://doi.org/10.1016/j.dib.2023.108888",
        "Oleynik, D. S., Bortkevich, N. A., Tsebin, G. I., Zverev, D. Yu., & Akulov, A. P. (2026). Intellektual'noe obnaruzhenie setevykh vtorzheniy v infrastrukturu upravleniya avtonomnymi sistemami na osnove metodov mashinnogo obucheniya [Intelligent detection of network intrusions in the control infrastructure of autonomous systems based on machine learning methods]. Stroitel'nye i dorozhnye mashiny, 70(9), 117–128. https://doi.org/10.25726/z2443-8212-2210-v",
        "Pedregosa, F., Varoquaux, G., Gramfort, A., Michel, V., Thirion, B., Grisel, O., Blondel, M., Prettenhofer, P., Weiss, R., Dubourg, V., Vanderplas, J., Passos, A., Cournapeau, D., Brucher, M., Perrot, M., & Duchesnay, E. (2011). Scikit-learn: Machine learning in Python. Journal of Machine Learning Research, 12, 2825–2830.",
        "Rescorla, E. (2018). The Transport Layer Security (TLS) Protocol Version 1.3 (RFC 8446). IETF. https://doi.org/10.17487/RFC8446",
        "Rescorla, E., Oku, K., Sullivan, N., & Wood, C. A. (2026). TLS Encrypted Client Hello (RFC 9849). IETF. https://doi.org/10.17487/RFC9849",
        "Shokolov, E. S., Kharlamov, V. N., Filippov, F. D., & Turovets, P. K. (2026). Analiz uyazvimostey avtomatizirovannykh sistem upravleniya stroitel'noy tekhnikoy i metodakh predotvrashcheniya nesanktsionirovannogo upravleniya [Vulnerability analysis of automated control systems of construction equipment and methods for preventing unauthorized control]. Stroitel'nye i dorozhnye mashiny, 70(9), 62–73. https://doi.org/10.25726/p7653-5951-6451-y",
        "Thomson, M., & Turner, S. (2021). Using TLS to secure QUIC (RFC 9001). IETF. https://doi.org/10.17487/RFC9001",
        "Zadrozny, B., & Elkan, C. (2002). Transforming classifier scores into accurate multiclass probability estimates. Proceedings of the 8th ACM SIGKDD International Conference on Knowledge Discovery and Data Mining, 694–699. https://doi.org/10.1145/775047.775151",
    ]
    for item in english:
        add_ref(document, item)
    return document


def reviewer_response() -> Document:
    document = Document()
    configure(document)
    add_p(document, "Ответ рецензенту", bold=True, center=True, first_line=False)
    add_p(
        document,
        "Авторы благодарят рецензента за конкретные замечания. Ниже приведены исходные формулировки, результат проверки и изменения в коде и статье. Контрольные числа рецензента использовались только для сопоставления и не записывались в код.",
    )

    add_h(document, "Замечание 1. Экономический выигрыш QUIC google-www")
    add_p(document, "Исходное замечание. Один из результатов меняет знак. Выигрыш считается так, будто каждый поток блокируется при средней доле переданного. На QUIC google-www модель блокирует потоки, переданные уже на 83–88%, а не на 51%. С фактической долей выигрыш +3,1% (Random Forest) и +1,5% (бустинг) превращается в −1,1% и −2,7%. Этот расчёт есть в CSV авторов, но в статье о нём ни слова. Утверждение «знак эффекта сохраняется во всех 8 парах» при таком расчёте неверно: остаётся 6 из 8.")
    add_p(document, "Позиция авторов. Замечание принимается.")
    add_p(document, "Что проверено. Выполнен независимый пересчёт по сохранённым вероятностям и исходному parquet CESNET-QUIC22 S на 1 000 000 потоков для Random Forest и градиентного бустинга, двух задач, seed 42–44 и трёх тестовых фолдов. Дополнительно пересчитаны текущие прогоны QUIC 100 000, TLS 200 000 и TLS 100 000, включая все seed и фолды. Чувствительность к отношению цен также пересчитана по фактической доле.")
    add_p(document, "Что изменено в коде. Добавлены src/cost_model.py, experiments/independent_gain_recalc.py и experiments/realized_cost_sensitivity.py. Выигрыш восстанавливается из вероятностей, а не из готового столбца CSV. Средняя доля больше не используется как стоимость каждого заблокированного потока.")
    add_p(document, "Какие эксперименты выполнены. Повторно обучены ансамбли на S-1m с сохранением вероятностей; выполнен независимый пересчёт; результаты сверены с исходным CSV S-1m и с контрольными значениями рецензента.")
    add_p(document, "Численные результаты. На S-1m google-www средняя доля даёт +3,12% и +1,56%, фактическая пакетная доля даёт −1,14% и −2,66%. Средняя доля заблокированных положительных потоков равна 0,878 и 0,831. На восьми парах TLS 200 000 и QUIC 1 000 000 положительны шесть пар; отрицательны обе модели на QUIC google-www. На текущем QUIC 100 000 фактический выигрыш google-www равен −3,62% и +0,18%.")
    add_p(document, "Изменения в статье. Переписаны аннотация, модель стоимости, результаты, обсуждение и заключение. Утверждение о восьми положительных парах удалено. Отрицательные результаты сохранены. Раздел 4.3 и таблица 6 сообщают оба способа расчёта.")

    add_h(document, "Замечание 2. Доля переданного TLS-трафика")
    add_p(document, "Исходное замечание. Доля переданного для TLS занижена. Пустые пакеты вроде ACK есть в общем счётчике CESNET, но не в последовательности первых пакетов. Авторы делят одно на другое, поэтому экономия от блокировки, скорее всего, завышена.")
    add_p(document, "Позиция авторов. Замечание принимается.")
    add_p(document, "Что проверено. Исследованы total_packets, PPI, направления, размеры, короткие потоки и выборка DataZoo TLS. ACK-флагов и полного payload-счётчика в доступных полях нет.")
    add_p(document, "Что изменено в коде. Реализованы согласованные функции стоимости; аудит вынесен в experiments/tls_counter_audit.py. Смешанные счётчики больше не называются полезным объёмом.")
    add_p(document, "Какие эксперименты выполнены. На 200 000 TLS-потоках все 129 743 коротких потока имеют PPI короче агрегатного счётчика, среднее число неучтённых пакетов 10,50. На тех же коротких потоках смешанная доля окна равна 0,427, сценарная доля по пакетам полезной нагрузки PPI равна 0,880. На QUIC короткие потоки согласованы.")
    add_p(document, "Численные результаты. Достоверное разделение ACK и полезного трафика по текущим полям невозможно. TLS-выигрыш в таблицах помечен как сценарный.")
    add_p(document, "Изменения в статье. Методика, результаты TLS, ограничения и заключение переписаны. Сценарная оценка не выдаётся за измерение. Добавлена таблица 7 сопоставления методик на одних и тех же потоках.")

    add_h(document, "Замечание 3. Невоспроизводимость таблиц")
    add_p(document, "Исходное замечание. Главные таблицы нельзя проверить. В репозитории нет результатов основного прогона на 100 000 потоков (таблицы 1 и 2) и недельного переноса (таблица 3), хотя статья обещает CSV.")
    add_p(document, "Позиция авторов. Замечание принимается в части отсутствия полного проверяемого комплекта на момент исходной подачи.")
    add_p(document, "Что проверено. Проверены all_results.csv, pooled_results.csv, table_models.csv, table_windows.csv, fold_boundaries.csv, manifest.json, rho_sensitivity.csv, cost_sensitivity.csv и отдельные seed. Таблицы 1–3 текущей ревизии собраны программно.")
    add_p(document, "Что изменено в коде. Добавлены experiments/weekly_holdout.py, experiments/build_submission_tables.py и каталог per_seed/. Среднее и стандартное отклонение считаются из отдельных запусков.")
    add_p(document, "Какие эксперименты выполнены. Недельный перенос повторён на пяти seed. Текущий QUIC-прогон 100 000 потоков и TLS-прогон 200 000 потоков сохранены вместе с вероятностями. Дополнительно заново экспортирован CESNET-TLS22 на 100 000 потоков с seed 42 и выполнен полный прогон с сохранением вероятностей.")
    add_p(document, "Численные результаты. Таблица 10 больше не использует ранее опубликованные 33,2 / 28,4 / 20,5 / 14,7%. Повтор дал 21,3 / 27,1 / 14,2 / 12,2%. На повторном TLS-экспорте 100 000 потоков стоимость пропуска совпала с исходной таблицей: 877 и 1032. При seed 42 расчёт по средней доле дал 15,81% и 25,07% на google-www и 14,78% и 11,83% на office-365. Исходные 14,9 / 24,2 / 15,4 / 12,4% точно не воспроизвелись. По смешанной пакетной доле каждого потока seed 42 дал 14,53 / 23,79 / 12,76 / 9,96%.")
    add_p(document, "Изменения в статье. Таблицы заменены воспроизводимыми значениями. Неподтверждённые утверждения о недельном переносе сняты.")
    return document


def main() -> int:
    article_path = ROOT / "ARTICLE_FINAL.docx"
    response_path = ROOT / "REVIEWER_RESPONSE.docx"
    article().save(article_path)
    reviewer_response().save(response_path)
    print(f"Wrote {article_path}")
    print(f"Wrote {response_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
