"""Генерация технического задания в формате DOCX.

Запуск: python scripts/build_tz.py
Результат: docs/ТЗ.docx
"""

from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

BASE_DIR = Path(__file__).resolve().parent.parent
OUTPUT = BASE_DIR / "docs" / "ТЗ.docx"

NAVY = RGBColor(0x1F, 0x3A, 0x5F)
ACCENT = RGBColor(0x2E, 0x86, 0xAB)
GREY = RGBColor(0x6B, 0x7A, 0x8C)

BODY_FONT = "Times New Roman"


def set_run_font(run, size: int = 12, bold: bool = False, color=None) -> None:
    run.font.name = BODY_FONT
    run.font.size = Pt(size)
    run.font.bold = bold
    if color is not None:
        run.font.color.rgb = color
    run._element.rPr.rFonts.set(qn("w:eastAsia"), BODY_FONT)


def add_paragraph(doc, text: str, *, size: int = 12, bold: bool = False,
                  align=WD_ALIGN_PARAGRAPH.JUSTIFY, space_after: int = 6,
                  color=None, first_line_indent: float | None = 1.25):
    paragraph = doc.add_paragraph()
    paragraph.alignment = align
    paragraph.paragraph_format.space_after = Pt(space_after)
    paragraph.paragraph_format.line_spacing = 1.5
    if first_line_indent is not None:
        paragraph.paragraph_format.first_line_indent = Cm(first_line_indent)
    run = paragraph.add_run(text)
    set_run_font(run, size=size, bold=bold, color=color)
    return paragraph


def add_heading(doc, text: str, level: int = 1) -> None:
    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.space_before = Pt(16 if level == 1 else 10)
    paragraph.paragraph_format.space_after = Pt(8)
    paragraph.paragraph_format.keep_with_next = True
    run = paragraph.add_run(text)
    set_run_font(
        run,
        size=16 if level == 1 else 13,
        bold=True,
        color=NAVY if level == 1 else ACCENT,
    )
    if level == 1:
        paragraph.paragraph_format.page_break_before = False
    # Настоящий стиль заголовка нужен для навигации и автосодержания.
    paragraph.style = doc.styles[f"Heading {level}"]


def add_bullets(doc, items: list[str]) -> None:
    for item in items:
        paragraph = doc.add_paragraph(style="List Bullet")
        paragraph.paragraph_format.space_after = Pt(3)
        paragraph.paragraph_format.line_spacing = 1.35
        run = paragraph.add_run(item)
        set_run_font(run, size=11.5)


def add_numbered(doc, items: list[str]) -> None:
    for item in items:
        paragraph = doc.add_paragraph(style="List Number")
        paragraph.paragraph_format.space_after = Pt(3)
        paragraph.paragraph_format.line_spacing = 1.35
        run = paragraph.add_run(item)
        set_run_font(run, size=11.5)


def shade_cell(cell, hex_color: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shading = OxmlElement("w:shd")
    shading.set(qn("w:val"), "clear")
    shading.set(qn("w:color"), "auto")
    shading.set(qn("w:fill"), hex_color)
    tc_pr.append(shading)


def add_table(doc, headers: list[str], rows: list[list[str]],
              widths: list[float] | None = None) -> None:
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = True
    header_cells = table.rows[0].cells
    for index, header in enumerate(headers):
        header_cells[index].text = ""
        paragraph = header_cells[index].paragraphs[0]
        run = paragraph.add_run(header)
        set_run_font(run, size=10.5, bold=True, color=RGBColor(0xFF, 0xFF, 0xFF))
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        shade_cell(header_cells[index], "1F3A5F")
    for row in rows:
        cells = table.add_row().cells
        for index, value in enumerate(row):
            cells[index].text = ""
            paragraph = cells[index].paragraphs[0]
            run = paragraph.add_run(str(value))
            set_run_font(run, size=10)
            paragraph.paragraph_format.space_after = Pt(2)
    if widths:
        for row in table.rows:
            for index, width in enumerate(widths):
                row.cells[index].width = Cm(width)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


def build_title_page(doc) -> None:
    for _ in range(5):
        doc.add_paragraph()
    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = title.add_run("ТЕХНИЧЕСКОЕ ЗАДАНИЕ")
    set_run_font(run, size=26, bold=True, color=NAVY)

    subtitle = doc.add_paragraph()
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = subtitle.add_run("AI-генератор коммерческих предложений")
    set_run_font(run, size=18, bold=True, color=ACCENT)

    line = doc.add_paragraph()
    line.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = line.add_run("Python · OpenAI API · PDF")
    set_run_font(run, size=12, color=GREY)

    for _ in range(8):
        doc.add_paragraph()

    info = doc.add_table(rows=4, cols=2)
    info.alignment = WD_TABLE_ALIGNMENT.CENTER
    values = [
        ("Версия документа", "1.0"),
        ("Дата", "08.12.2026"),
        ("Автор", "Команда разработки"),
        ("Статус", "К реализации"),
    ]
    for row, (key, value) in zip(info.rows, values):
        row.cells[0].text = ""
        row.cells[1].text = ""
        run_key = row.cells[0].paragraphs[0].add_run(key)
        set_run_font(run_key, size=11, bold=True, color=NAVY)
        run_value = row.cells[1].paragraphs[0].add_run(value)
        set_run_font(run_value, size=11)

    for _ in range(6):
        doc.add_paragraph()
    footer = doc.add_paragraph()
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = footer.add_run("2026")
    set_run_font(run, size=11, color=GREY)

    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)


def build_document() -> None:
    doc = Document()

    section = doc.sections[0]
    section.top_margin = Cm(2)
    section.bottom_margin = Cm(2)
    section.left_margin = Cm(3)
    section.right_margin = Cm(1.5)

    normal = doc.styles["Normal"]
    normal.font.name = BODY_FONT
    normal.font.size = Pt(12)
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), BODY_FONT)

    for level in (1, 2):
        style = doc.styles[f"Heading {level}"]
        style.font.name = BODY_FONT
        style.font.color.rgb = NAVY if level == 1 else ACCENT
        style.font.size = Pt(16 if level == 1 else 13)
        style.font.bold = True

    build_title_page(doc)

    add_heading(doc, "1. Название и описание проекта", 1)
    add_paragraph(
        doc,
        "Название проекта: AI-генератор коммерческих предложений "
        "(ai-cp-generator).",
        first_line_indent=0,
    )
    add_paragraph(
        doc,
        "Проект представляет собой консольное приложение на Python, которое "
        "автоматически формирует персонализированные коммерческие предложения "
        "(КП) для клиентов. Исходные данные читаются из CSV- или Excel-файла, "
        "текст предложения генерируется языковой моделью OpenAI, после чего "
        "документ верстается в PDF с фирменным оформлением и сохраняется в "
        "отдельную папку компании. Все действия фиксируются в журнале и "
        "сводном CSV-логе.",
    )
    add_paragraph(
        doc,
        "Ключевая идея — убрать ручную работу менеджера: вместо двух часов на "
        "подготовку одного КП система выполняет тот же объём за несколько минут "
        "и сохраняет единый стандарт качества.",
    )

    add_heading(doc, "1.1. Цель проекта", 2)
    add_paragraph(
        doc,
        "Сократить время подготовки коммерческого предложения с 2 часов до "
        "5 минут, увеличить количество обрабатываемых запросов в 10 раз и "
        "стандартизировать качество предложений за счёт AI-персонализации.",
    )

    add_heading(doc, "1.2. Задачи проекта", 2)
    add_numbered(
        doc,
        [
            "Реализовать чтение и валидацию данных клиентов из CSV и XLSX.",
            "Интегрировать OpenAI API и сформировать промпт, ограничивающий "
            "модель прайс-листом и бюджетом клиента.",
            "Добавить автоматическую вёрстку PDF с поддержкой кириллицы и "
            "фирменным оформлением.",
            "Организовать хранение файлов по папкам компаний и логирование.",
            "Подготовить документацию, тесты, демонстрационные данные и "
            "инструкцию по развёртыванию.",
        ],
    )

    add_heading(doc, "2. Целевая аудитория и её боли", 1)
    add_paragraph(
        doc,
        "Основные пользователи продукта — сотрудники и руководители небольших "
        "и средних компаний, которые регулярно отправляют клиентам коммерческие "
        "предложения.",
    )
    add_table(
        doc,
        ["Сегмент", "Как использует продукт", "Ключевая боль"],
        [
            [
                "Менеджеры по продажам",
                "Готовят КП по входящим заявкам, ведут сделки",
                "2 часа на одно предложение, заявки теряются, нет времени на "
                "персонализацию",
            ],
            [
                "Малый и средний бизнес",
                "Руководитель или универсальный сотрудник закрывает продажи сам",
                "Нет выделенного маркетолога, предложения выглядят по-разному",
            ],
            [
                "Digital- и консалтинговые агентства",
                "Массово отвечают на тендеры и запросы",
                "Рост объёма заявок требует пропорционального роста штата",
            ],
            [
                "Фрилансеры и подрядчики",
                "Отправляют КП после знакомства с клиентом",
                "Низкая скорость ответа снижает конверсию в сделку",
            ],
        ],
        widths=[3.8, 5.5, 6.7],
    )
    add_paragraph(doc, "Типовые боли, которые закрывает проект:", first_line_indent=0)
    add_bullets(
        doc,
        [
            "Долгая ручная подготовка документов и потеря заявок из-за задержки "
            "ответа.",
            "Разное качество и оформление КП у разных сотрудников.",
            "Отсутствие персонализации: клиент получает общий шаблон без учёта "
            "его задачи и бюджета.",
            "Риск ошибок в ценах и итоговых суммах при ручном расчёте.",
            "Нет прозрачной истории: кто, когда и какое КП отправил.",
        ],
    )

    add_heading(doc, "3. Функциональные требования", 1)
    add_paragraph(
        doc,
        "Продукт должен выполнять полный цикл обработки без ручного "
        "вмешательства: от чтения файла до готового PDF и записи в лог.",
    )
    add_heading(doc, "3.1. Входные данные", 2)
    add_bullets(
        doc,
        [
            "Поддерживаемые форматы: CSV (UTF-8, UTF-8 BOM, cp1251; разделители "
            "«,», «;», табуляция, «|») и Excel (.xlsx, .xls).",
            "Обязательные колонки: company_name (название компании), "
            "contact_person (контактное лицо), needs (потребности), budget "
            "(бюджет).",
            "Необязательные колонки: contact_position, email, phone, notes.",
            "Бюджет принимается в форматах «150000», «150 000», «150000,00», "
            "«150 000 ₽», «150 тыс.».",
            "Строки с ошибками пропускаются с предупреждением; одна плохая "
            "строка не должна останавливать обработку остальных.",
        ],
    )

    add_heading(doc, "3.2. Генерация текста", 2)
    add_bullets(
        doc,
        [
            "Используется OpenAI Chat Completions API, модель задаётся в .env "
            "(по умолчанию gpt-4o-mini), ответ — строгий JSON.",
            "Модель обязана выбирать услуги только из прайс-листа "
            "data/services.json и не придумывать цены.",
            "Сумма позиций не должна превышать бюджет клиента; лишние позиции "
            "отбрасываются программно.",
            "Ответ содержит: приветствие, анализ потребности, описание решения, "
            "перечень услуг с ценами, выгоды и призыв к действию.",
            "Предусмотрены ретраи с задержкой при ошибках 429/5xx и таймаутах.",
            "При недоступности API или невалидном ответе формируется "
            "детерминированное КП по шаблону — процесс не прерывается.",
        ],
    )

    add_heading(doc, "3.3. Формирование PDF", 2)
    add_bullets(
        doc,
        [
            "Формат A4, поля 2 см, шрифт с поддержкой кириллицы (DejaVu Sans).",
            "Структура документа: шапка с реквизитами и номером КП, блок данных "
            "клиента, разделы «Ваша задача», «Предлагаемое решение», «Состав и "
            "стоимость работ», «Почему это выгодно», призыв к действию и подпись.",
            "Таблица услуг с итоговой суммой, переносом длинных строк и "
            "чередованием фона строк.",
            "Футер с нумерацией «Страница X из Y» и дисклеймером о вымышленных "
            "данных.",
        ],
    )

    add_heading(doc, "3.4. Сохранение и логирование", 2)
    add_bullets(
        doc,
        [
            "PDF сохраняется в output/<безопасное имя компании>/КП_<компания>_"
            "<дата>_<время>.pdf.",
            "Имя папки и файла очищается от запрещённых символов Windows и "
            "ограничивается по длине.",
            "Лог приложения: logs/proposals.log с ротацией файлов.",
            "Сводный лог: logs/proposals.csv с полями timestamp, company, "
            "contact, email, budget, total_price, pdf_path, status, model, "
            "tokens, cost_usd, error.",
        ],
    )

    add_heading(doc, "3.5. Интерфейс командной строки", 2)
    add_paragraph(
        doc,
        "Запуск: python -m src.main --input data/clients.csv --outdir output "
        "--limit 5 --dry-run. Параметр --dry-run отключает обращение к OpenAI и "
        "формирует шаблонное КП, что позволяет проверить работу без ключа и "
        "без расходов на API. По завершении выводится сводка: обработано, "
        "успешно, фолбэков, ошибок, оценка стоимости API и время выполнения.",
        first_line_indent=0,
    )

    add_heading(doc, "3.6. Используемые технологии", 2)
    add_table(
        doc,
        ["Компонент", "Технология", "Назначение"],
        [
            ["Язык", "Python 3.11+", "Основная реализация"],
            ["Данные", "pandas, openpyxl", "Чтение CSV/XLSX и валидация"],
            ["AI", "openai SDK", "Генерация текста предложения"],
            ["PDF", "reportlab", "Вёрстка документа"],
            ["Конфигурация", "python-dotenv", "Хранение ключей в .env"],
            ["Документация", "python-docx", "Генерация настоящего ТЗ"],
            ["Тесты", "pytest", "Проверка модулей без вызовов API"],
        ],
        widths=[3.2, 4.5, 8.3],
    )

    add_heading(doc, "4. Ограничения и риски", 1)
    add_paragraph(
        doc,
        "Все ограничения зафиксированы до начала разработки. Риски, связанные "
        "с внешними сервисами, снижаются программными фолбэками.",
    )
    add_table(
        doc,
        ["Риск / ограничение", "Вероятность", "Влияние", "Меры снижения"],
        [
            [
                "Не задан или отозван ключ OpenAI",
                "Средняя",
                "Высокое",
                "Проверка ключа при старте, понятная ошибка, режим --dry-run",
            ],
            [
                "Лимиты API (429) и сетевые сбои",
                "Средняя",
                "Среднее",
                "3 ретрая с задержкой, таймаут 60 с, шаблонный фолбэк",
            ],
            [
                "Модель выдумывает услуги или цены",
                "Средняя",
                "Высокое",
                "Жёсткий прайс-лист, программная замена цен и отбрасывание "
                "неизвестных позиций",
            ],
            [
                "Стоимость токенов превышает ожидания",
                "Низкая",
                "Среднее",
                "Ограничение max_tokens, дешёвая модель по умолчанию, оценка "
                "стоимости в логе и сводке",
            ],
            [
                "Некорректные или неполные входные данные",
                "Высокая",
                "Среднее",
                "Валидация колонок и строк, пропуск ошибок с логом, поддержка "
                "кодировок",
            ],
            [
                "Кириллица отображается некорректно в PDF",
                "Низкая",
                "Среднее",
                "Встроенный DejaVu Sans, автоматический поиск системного шрифта",
            ],
            [
                "Персональные данные попадают в репозиторий",
                "Средняя",
                "Высокое",
                "Только вымышленные данные, .env в .gitignore, дисклеймер в "
                "документе",
            ],
            [
                "Нет графического интерфейса",
                "Высокая",
                "Низкое",
                "CLI покрывает сценарий; развитие UI вынесено за рамки проекта",
            ],
            [
                "Бюджет проекта ограничен",
                "Средняя",
                "Среднее",
                "Open-source библиотеки, отсутствие платных сервисов кроме API, "
                "режим --dry-run для демонстрации",
            ],
        ],
        widths=[4.2, 2.2, 2.0, 7.6],
    )
    add_paragraph(
        doc,
        "Допущения: доступ к OpenAI API оплачен заказчиком; входные файлы "
        "содержат только вымышленные или обезличенные данные; итоговое КП "
        "проверяется менеджером перед отправкой клиенту.",
    )

    add_heading(doc, "5. Критерии приёмки и формат сдачи", 1)
    add_table(
        doc,
        ["Критерий", "Как проверяется"],
        [
            [
                "Проект запускается по инструкции README на чистой машине",
                "Установка зависимостей, запуск --dry-run",
            ],
            [
                "CSV и XLSX обрабатываются, ошибочные строки не роняют программу",
                "Демонстрационный файл и автотесты",
            ],
            [
                "На каждую компанию создаётся папка и PDF с персонализированным "
                "текстом",
                "Проверка output/ и визуальный просмотр PDF",
            ],
            [
                "Логи proposals.log и proposals.csv заполняются",
                "Проверка файлов после запуска",
            ],
            [
                "Кириллица, таблица цен и итоговая сумма корректны",
                "Визуальная проверка PDF",
            ],
            [
                "Тесты проходят",
                "pytest -q",
            ],
            [
                "Секреты не попадают в репозиторий",
                "Проверка .gitignore и истории git",
            ],
        ],
        widths=[8.2, 7.8],
    )
    add_paragraph(doc, "Материалы проекта:", first_line_indent=0)
    add_bullets(
        doc,
        [
            "Ссылка на открытый GitHub-репозиторий с кодом и README.md.",
            "Скриншоты и скринкаст: запуск, обработка CSV, структура output/, "
            "открытый PDF, логи, режим --dry-run и обработка ошибок.",
            "Демонстрационные PDF на вымышленных клиентах.",
            "Настоящее техническое задание в формате DOCX.",
        ],
    )

    doc.core_properties.title = "Техническое задание: AI-генератор коммерческих предложений"
    doc.core_properties.author = "Команда разработки"
    doc.core_properties.subject = "Автоматизация подготовки коммерческих предложений"

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    doc.save(OUTPUT)
    print(f"ТЗ сохранено: {OUTPUT}")


if __name__ == "__main__":
    build_document()
