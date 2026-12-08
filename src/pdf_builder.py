"""Вёрстка коммерческого предложения в PDF через reportlab."""

from __future__ import annotations

import io
import logging
from datetime import datetime
from html import escape
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_JUSTIFY, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import (
    HRFlowable,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from .ai_generator import ProposalContent
from .config import Settings
from .data_loader import Client

logger = logging.getLogger(__name__)

NAVY = colors.HexColor("#1F3A5F")
ACCENT = colors.HexColor("#2E86AB")
SOFT_BLUE = colors.HexColor("#EAF4FA")
LIGHT = colors.HexColor("#F4F7FB")
BORDER = colors.HexColor("#D5DEE8")
GREY = colors.HexColor("#6B7A8C")
DARK = colors.HexColor("#22303F")
WHITE = colors.white

_FONT_CACHE: dict[str, tuple[str, str]] = {}


def _register_fonts(fonts_dir: Path) -> tuple[str, str]:
    """Зарегистрировать шрифт с поддержкой кириллицы и вернуть его имена."""
    cache_key = str(fonts_dir)
    if cache_key in _FONT_CACHE:
        return _FONT_CACHE[cache_key]

    candidates = [
        (fonts_dir / "DejaVuSans.ttf", fonts_dir / "DejaVuSans-Bold.ttf"),
        (Path("C:/Windows/Fonts/arial.ttf"), Path("C:/Windows/Fonts/arialbd.ttf")),
        (Path("C:/Windows/Fonts/segoeui.ttf"), Path("C:/Windows/Fonts/segoeuib.ttf")),
    ]
    for regular, bold in candidates:
        if not regular.exists():
            continue
        if not bold.exists():
            bold = regular
        try:
            pdfmetrics.registerFont(TTFont("ProposalFont", str(regular)))
            pdfmetrics.registerFont(TTFont("ProposalFont-Bold", str(bold)))
            _FONT_CACHE[cache_key] = ("ProposalFont", "ProposalFont-Bold")
            logger.debug("Используется шрифт: %s", regular)
            return "ProposalFont", "ProposalFont-Bold"
        except Exception as exc:  # pragma: no cover
            logger.warning("Не удалось зарегистрировать шрифт %s: %s", regular, exc)

    logger.warning(
        "Шрифт с кириллицей не найден. Положите DejaVuSans.ttf в assets/fonts."
    )
    _FONT_CACHE[cache_key] = ("Helvetica", "Helvetica-Bold")
    return "Helvetica", "Helvetica-Bold"


class _NumberedCanvas(canvas.Canvas):
    """Canvas с нумерацией страниц и дисклеймером в футере."""

    def __init__(self, *args, **kwargs) -> None:
        self._font_name = kwargs.pop("font_name", "Helvetica")
        super().__init__(*args, **kwargs)
        self._saved_page_states: list[dict] = []

    def showPage(self) -> None:  # noqa: N802 - API reportlab
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self) -> None:
        total_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self._draw_footer(total_pages)
            super().showPage()
        super().save()

    def _draw_footer(self, total_pages: int) -> None:
        self.saveState()
        self.setStrokeColor(BORDER)
        self.setLineWidth(0.6)
        self.line(20 * mm, 16 * mm, A4[0] - 20 * mm, 16 * mm)
        self.setFont(self._font_name, 7.5)
        self.setFillColor(GREY)
        self.drawString(
            20 * mm,
            11 * mm,
            "Документ сгенерирован автоматически. Данные клиентов вымышлены.",
        )
        self.drawRightString(
            A4[0] - 20 * mm,
            11 * mm,
            f"Страница {self._pageNumber} из {total_pages}",
        )
        self.restoreState()


class PdfBuilder:
    """Собирает PDF-коммерческое предложение из готового контента."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.font, self.font_bold = _register_fonts(settings.fonts_dir)
        self.styles = self._build_styles()

    # ---------------------------------------------------------------- стили
    def _build_styles(self) -> dict[str, ParagraphStyle]:
        return {
            "brand": ParagraphStyle(
                "brand",
                fontName=self.font_bold,
                fontSize=16,
                leading=19,
                textColor=NAVY,
            ),
            "brand_sub": ParagraphStyle(
                "brand_sub",
                fontName=self.font,
                fontSize=7.5,
                leading=10,
                textColor=GREY,
            ),
            "doc_meta": ParagraphStyle(
                "doc_meta",
                fontName=self.font,
                fontSize=8.5,
                leading=12,
                textColor=GREY,
                alignment=TA_RIGHT,
            ),
            "title": ParagraphStyle(
                "title",
                fontName=self.font_bold,
                fontSize=20,
                leading=24,
                textColor=NAVY,
                spaceAfter=2,
            ),
            "subtitle": ParagraphStyle(
                "subtitle",
                fontName=self.font,
                fontSize=11,
                leading=15,
                textColor=ACCENT,
                spaceAfter=8,
            ),
            "h2": ParagraphStyle(
                "h2",
                fontName=self.font_bold,
                fontSize=12.5,
                leading=16,
                textColor=NAVY,
                spaceBefore=8,
                spaceAfter=4,
            ),
            "body": ParagraphStyle(
                "body",
                fontName=self.font,
                fontSize=9.6,
                leading=13.6,
                textColor=DARK,
                alignment=TA_JUSTIFY,
            ),
            "body_tight": ParagraphStyle(
                "body_tight",
                fontName=self.font,
                fontSize=9.2,
                leading=13,
                textColor=DARK,
            ),
            "bullet": ParagraphStyle(
                "bullet",
                fontName=self.font,
                fontSize=9.6,
                leading=14,
                textColor=DARK,
                leftIndent=11,
                bulletIndent=2,
                spaceAfter=2,
            ),
            "label": ParagraphStyle(
                "label",
                fontName=self.font_bold,
                fontSize=8.6,
                leading=12,
                textColor=NAVY,
            ),
            "value": ParagraphStyle(
                "value",
                fontName=self.font,
                fontSize=9.2,
                leading=12.5,
                textColor=DARK,
            ),
            "th": ParagraphStyle(
                "th",
                fontName=self.font_bold,
                fontSize=8.6,
                leading=11,
                textColor=WHITE,
            ),
            "td": ParagraphStyle(
                "td",
                fontName=self.font,
                fontSize=8.8,
                leading=12,
                textColor=DARK,
            ),
            "td_bold": ParagraphStyle(
                "td_bold",
                fontName=self.font_bold,
                fontSize=9.2,
                leading=12,
                textColor=NAVY,
            ),
            "cta": ParagraphStyle(
                "cta",
                fontName=self.font,
                fontSize=9.3,
                leading=13.0,
                textColor=DARK,
            ),
            "small": ParagraphStyle(
                "small",
                fontName=self.font,
                fontSize=7.8,
                leading=10.2,
                textColor=GREY,
            ),
            "signature": ParagraphStyle(
                "signature",
                fontName=self.font,
                fontSize=9.2,
                leading=13,
                textColor=DARK,
            ),
        }

    @staticmethod
    def _money(value: float) -> str:
        return f"{value:,.0f}".replace(",", " ") + " ₽"

    @staticmethod
    def _p(text: object) -> str:
        """Экранировать текст и сохранить переносы строк."""
        return escape(str(text or "")).replace("\n", "<br/>")

    def _paragraph(self, text: object, style: str) -> Paragraph:
        return Paragraph(self._p(text), self.styles[style])

    # --------------------------------------------------------------- вёрстка
    def build(
        self,
        client: Client,
        content: ProposalContent,
        *,
        proposal_no: str | None = None,
        created_at: datetime | None = None,
    ) -> bytes:
        """Собрать PDF и вернуть его содержимое в виде байтов."""
        now = created_at or datetime.now()
        number = proposal_no or f"КП-{now:%Y%m%d-%H%M%S}"
        seller = self.settings.seller

        buffer = io.BytesIO()
        doc = SimpleDocTemplate(
            buffer,
            pagesize=A4,
            leftMargin=20 * mm,
            rightMargin=20 * mm,
            topMargin=16 * mm,
            bottomMargin=19 * mm,
            title=f"Коммерческое предложение — {client.company_name}",
            author=seller.name,
            subject="Коммерческое предложение",
        )

        story: list = []

        # Шапка
        header = Table(
            [
                [
                    Paragraph(
                        f'{self._p(seller.name)}<br/>'
                        f'<font name="{self.font}" size="7.5" color="#6B7A8C">'
                        "Коммерческие предложения для бизнеса</font>",
                        self.styles["brand"],
                    ),
                    Paragraph(
                        f"Коммерческое предложение<br/>№ {self._p(number)} "
                        f"от {now:%d.%m.%Y}",
                        self.styles["doc_meta"],
                    ),
                ]
            ],
            colWidths=[100 * mm, 66 * mm],
        )
        header.setStyle(
            TableStyle(
                [
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 0),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ]
            )
        )
        story.append(header)
        story.append(
            HRFlowable(
                width="100%", thickness=1.2, color=ACCENT, spaceBefore=6, spaceAfter=12
            )
        )

        story.append(Paragraph("КОММЕРЧЕСКОЕ ПРЕДЛОЖЕНИЕ", self.styles["title"]))
        story.append(
            Paragraph(f"для компании «{self._p(client.company_name)}»", self.styles["subtitle"])
        )

        # Блок клиента
        contact_line = client.contact_person
        if client.contact_position:
            contact_line += f", {client.contact_position}"
        client_rows = [
            ("Кому", client.company_name),
            ("Контактное лицо", contact_line),
            ("Email", client.email or "—"),
            ("Телефон", client.phone or "—"),
            ("Бюджет", self._money(client.budget)),
        ]
        client_table = Table(
            [
                [
                    Paragraph(self._p(label), self.styles["label"]),
                    Paragraph(self._p(value), self.styles["value"]),
                ]
                for label, value in client_rows
            ],
            colWidths=[38 * mm, 128 * mm],
        )
        client_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (0, -1), LIGHT),
                    ("BOX", (0, 0), (-1, -1), 0.6, BORDER),
                    ("INNERGRID", (0, 0), (-1, -1), 0.6, BORDER),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 6),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.append(Spacer(1, 4))
        story.append(client_table)

        # Текстовые разделы
        story.append(Paragraph("1. Ваша задача", self.styles["h2"]))
        story.append(self._paragraph(content.greeting, "body"))
        story.append(Spacer(1, 4))
        story.append(self._paragraph(content.needs_summary, "body"))

        story.append(Paragraph("2. Предлагаемое решение", self.styles["h2"]))
        story.append(self._paragraph(content.proposed_solution, "body"))

        story.append(Paragraph("3. Состав и стоимость работ", self.styles["h2"]))
        story.append(self._items_table(content))
        story.append(Spacer(1, 3))
        story.append(
            Paragraph(
                f'<font color="#6B7A8C">Итоговая стоимость: </font>'
                f'<b>{self._money(content.total_price)}</b>',
                self.styles["body_tight"],
            )
        )

        story.append(Paragraph("4. Почему это выгодно", self.styles["h2"]))
        story.append(self._benefits_block(content.benefits))

        story.append(Spacer(1, 6))
        story.append(self._closing_block(content.call_to_action))

        doc.build(story, canvasmaker=self._canvas_factory())
        return buffer.getvalue()

    def _closing_block(self, text: str) -> Table:
        """Призыв к действию и подпись в одной строке, чтобы не рвать страницу."""
        seller = self.settings.seller
        signature = [
            Paragraph("С уважением,", self.styles["small"]),
            Paragraph(
                f'<b>{self._p(seller.manager)}</b>', self.styles["signature"]
            ),
            Paragraph(
                f"{self._p(seller.position)}, {self._p(seller.name)}",
                self.styles["small"],
            ),
            Paragraph(
                f"{self._p(seller.phone)}<br/>{self._p(seller.email)} · "
                f"{self._p(seller.website)}",
                self.styles["small"],
            ),
        ]
        block = Table(
            [[self._cta_box(text, width=108 * mm), signature]],
            colWidths=[108 * mm, 58 * mm],
        )
        block.setStyle(
            TableStyle(
                [
                    ("VALIGN", (0, 0), (-1, -1), "BOTTOM"),
                    ("LEFTPADDING", (0, 0), (0, 0), 0),
                    ("RIGHTPADDING", (0, 0), (0, 0), 0),
                    ("LEFTPADDING", (1, 0), (1, 0), 8),
                    ("RIGHTPADDING", (1, 0), (1, 0), 0),
                    ("TOPPADDING", (0, 0), (-1, -1), 0),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
                ]
            )
        )
        return block

    def _canvas_factory(self):
        font_name = self.font

        class Canvas(_NumberedCanvas):
            def __init__(self, *args, **kwargs):
                kwargs["font_name"] = font_name
                super().__init__(*args, **kwargs)
                self._font_name = font_name

        return Canvas

    def _items_table(self, content: ProposalContent) -> Table:
        rows: list[list] = [
            [
                Paragraph("№", self.styles["th"]),
                Paragraph("Услуга", self.styles["th"]),
                Paragraph("Что входит", self.styles["th"]),
                Paragraph("Стоимость", self.styles["th"]),
            ]
        ]
        for index, item in enumerate(content.items, start=1):
            rows.append(
                [
                    Paragraph(str(index), self.styles["td"]),
                    Paragraph(self._p(item.service), self.styles["td_bold"]),
                    Paragraph(self._p(item.description), self.styles["td"]),
                    Paragraph(self._money(item.price), self.styles["td"]),
                ]
            )
        rows.append(
            [
                Paragraph("Итого", self.styles["td_bold"]),
                "",
                "",
                Paragraph(self._money(content.total_price), self.styles["td_bold"]),
            ]
        )

        table = Table(
            rows,
            colWidths=[8 * mm, 48 * mm, 82 * mm, 28 * mm],
            repeatRows=1,
        )
        style = [
            ("BACKGROUND", (0, 0), (-1, 0), NAVY),
            ("TEXTCOLOR", (0, 0), (-1, 0), WHITE),
            ("BOX", (0, 0), (-1, -1), 0.6, BORDER),
            ("INNERGRID", (0, 0), (-1, -1), 0.5, BORDER),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("SPAN", (0, -1), (2, -1)),
            ("BACKGROUND", (0, -1), (-1, -1), LIGHT),
        ]
        for row_index in range(1, len(rows) - 1):
            if row_index % 2 == 0:
                style.append(("BACKGROUND", (0, row_index), (-1, row_index), colors.HexColor("#FAFBFD")))
        table.setStyle(TableStyle(style))
        return table

    def _benefits_block(self, benefits: list[str]) -> Table | Paragraph:
        """Выгоды в одну или две колонки в зависимости от количества."""
        if len(benefits) < 3:
            return Paragraph(
                self._p("; ".join(benefits)), self.styles["body_tight"]
            )
        half = (len(benefits) + 1) // 2
        columns = [benefits[:half], benefits[half:]]
        cells = []
        for column in columns:
            paragraphs = [
                Paragraph(self._p(item), self.styles["bullet"], bulletText="•")
                for item in column
            ]
            cells.append(paragraphs or [Paragraph("", self.styles["bullet"])])
        table = Table(
            [cells],
            colWidths=[83 * mm, 83 * mm],
        )
        table.setStyle(
            TableStyle(
                [
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 0),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                    ("TOPPADDING", (0, 0), (-1, -1), 0),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
                ]
            )
        )
        return table

    def _cta_box(self, text: str, width: float = 166 * mm) -> Table:
        box = Table(
            [[Paragraph(self._p(text), self.styles["cta"])]],
            colWidths=[width],
        )
        box.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), SOFT_BLUE),
                    ("BOX", (0, 0), (-1, -1), 0.6, ACCENT),
                    ("LINEBEFORE", (0, 0), (0, -1), 3, ACCENT),
                    ("LEFTPADDING", (0, 0), (-1, -1), 10),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                    ("TOPPADDING", (0, 0), (-1, -1), 6),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
        return box
