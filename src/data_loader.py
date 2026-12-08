"""Чтение и валидация данных клиентов из CSV и Excel."""

from __future__ import annotations

import io
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

logger = logging.getLogger(__name__)

REQUIRED_COLUMNS = ("company_name", "contact_person", "needs", "budget")

# Русские и альтернативные названия колонок приводятся к каноническим.
COLUMN_ALIASES = {
    "company": "company_name",
    "companyname": "company_name",
    "компания": "company_name",
    "название_компании": "company_name",
    "организация": "company_name",
    "contact": "contact_person",
    "contactperson": "contact_person",
    "контактное_лицо": "contact_person",
    "контакт": "contact_person",
    "фио": "contact_person",
    "position": "contact_position",
    "должность": "contact_position",
    "email": "email",
    "почта": "email",
    "e_mail": "email",
    "phone": "phone",
    "телефон": "phone",
    "needs": "needs",
    "потребности": "needs",
    "потребность": "needs",
    "запрос": "needs",
    "budget": "budget",
    "бюджет": "budget",
    "notes": "notes",
    "примечания": "notes",
    "комментарий": "notes",
}


class DataError(Exception):
    """Ошибка чтения или структуры входных данных."""


@dataclass
class Client:
    """Данные одного клиента."""

    company_name: str
    contact_person: str
    needs: str
    budget: float
    contact_position: str = ""
    email: str = ""
    phone: str = ""
    notes: str = ""
    row_number: int = 0

    @property
    def first_name(self) -> str:
        """Имя контактного лица без фамилии и отчества."""
        parts = self.contact_person.split()
        return parts[0] if parts else self.contact_person


@dataclass
class LoadResult:
    """Результат загрузки файла."""

    clients: list[Client] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _normalize_header(value: object) -> str:
    """Привести заголовок колонки к каноническому виду."""
    text = str(value).strip().lower()
    text = re.sub(r"[\s\-]+", "_", text)
    text = text.strip("_")
    return COLUMN_ALIASES.get(text, text)


def _detect_separator(sample: str) -> str:
    """Определить разделитель CSV по первой непустой строке."""
    lines = [line for line in sample.splitlines() if line.strip()]
    if not lines:
        return ","
    header = lines[0]
    candidates = {sep: header.count(sep) for sep in (";", ",", "\t", "|")}
    sep, count = max(candidates.items(), key=lambda item: item[1])
    return sep if count > 0 else ","


def _decode_csv(path: Path) -> str:
    """Прочитать CSV в UTF-8 или cp1251."""
    raw = path.read_bytes()
    for encoding in ("utf-8-sig", "utf-8", "cp1251"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise DataError(
        f"Не удалось определить кодировку файла {path.name}. "
        "Поддерживаются UTF-8 и cp1251."
    )


def _read_dataframe(path: Path) -> pd.DataFrame:
    """Прочитать CSV/XLSX в DataFrame со строковыми значениями."""
    suffix = path.suffix.lower()
    try:
        if suffix in (".xlsx", ".xls"):
            return pd.read_excel(path, dtype=str, keep_default_na=False)
        if suffix == ".csv":
            text = _decode_csv(path)
            separator = _detect_separator(text)
            return pd.read_csv(
                io.StringIO(text),
                sep=separator,
                dtype=str,
                keep_default_na=False,
                engine="python",
            )
    except DataError:
        raise
    except Exception as exc:  # pragma: no cover - зависит от внешних файлов
        raise DataError(f"Не удалось прочитать файл {path.name}: {exc}") from exc
    raise DataError(
        f"Неподдерживаемый формат файла {path.suffix!r}. Используйте CSV или XLSX."
    )


def parse_budget(raw: str | float | int) -> float | None:
    """Разобрать бюджет вида «150 000», «150000,00», «150 тыс.» и вернуть число.

    Возвращает None, если значение нельзя интерпретировать как положительное число.
    """
    if isinstance(raw, (int, float)):
        return float(raw) if raw > 0 else None

    text = str(raw).strip().lower()
    if not text or text.startswith("-"):
        return None
    text = text.replace("\u00a0", " ").replace(" ", "")
    text = text.replace("₽", "").replace("руб.", "").replace("руб", "").replace("р.", "")
    text = re.sub(r"[^\d.,]", "", text)
    if not text:
        return None

    if "," in text and "." in text:
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "," in text:
        parts = text.split(",")
        if len(parts) == 2 and len(parts[1]) == 3:
            text = text.replace(",", "")
        else:
            text = text.replace(",", ".")
    try:
        value = float(text)
    except ValueError:
        return None
    return value if value > 0 else None


def _clean(value: object) -> str:
    return str(value).strip()


def load_clients(path: str | Path) -> LoadResult:
    """Загрузить клиентов из файла и вернуть валидные строки и список ошибок."""
    file_path = Path(path)
    if not file_path.exists():
        raise DataError(f"Файл с данными не найден: {file_path}")

    frame = _read_dataframe(file_path)
    if frame.empty:
        raise DataError(f"Файл {file_path.name} не содержит данных.")

    frame.columns = [_normalize_header(column) for column in frame.columns]
    missing = [column for column in REQUIRED_COLUMNS if column not in frame.columns]
    if missing:
        raise DataError(
            "В файле отсутствуют обязательные колонки: "
            + ", ".join(missing)
            + ". Ожидаются: "
            + ", ".join(REQUIRED_COLUMNS)
        )

    result = LoadResult()
    for index, row in frame.iterrows():
        row_number = int(index) + 2  # +1 заголовок, +1 нумерация с единицы
        company = _clean(row.get("company_name", ""))
        contact = _clean(row.get("contact_person", ""))
        needs = _clean(row.get("needs", ""))
        budget_raw = _clean(row.get("budget", ""))

        if not company and not contact and not needs and not budget_raw:
            continue

        row_errors: list[str] = []
        if not company:
            row_errors.append("не заполнено название компании")
        if not contact:
            row_errors.append("не заполнено контактное лицо")
        if not needs:
            row_errors.append("не заполнены потребности клиента")

        budget = parse_budget(budget_raw)
        if budget is None:
            row_errors.append(f"некорректный бюджет {budget_raw!r}")

        if row_errors:
            message = f"Строка {row_number}: " + "; ".join(row_errors)
            result.errors.append(message)
            logger.warning(message)
            continue

        result.clients.append(
            Client(
                company_name=company,
                contact_person=contact,
                needs=needs,
                budget=float(budget),
                contact_position=_clean(row.get("contact_position", "")),
                email=_clean(row.get("email", "")),
                phone=_clean(row.get("phone", "")),
                notes=_clean(row.get("notes", "")),
                row_number=row_number,
            )
        )

    if not result.clients:
        result.errors.append("Не найдено ни одной корректной записи клиента.")
    return result
