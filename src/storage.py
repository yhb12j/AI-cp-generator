"""Сохранение PDF, имена файлов и логирование результатов."""

from __future__ import annotations

import csv
import logging
import re
from dataclasses import asdict, dataclass
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path

from .config import Settings

logger = logging.getLogger(__name__)

INVALID_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
WINDOWS_RESERVED = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}

CSV_FIELDS = [
    "timestamp",
    "company",
    "contact",
    "email",
    "budget",
    "total_price",
    "pdf_path",
    "status",
    "model",
    "prompt_tokens",
    "completion_tokens",
    "cost_usd",
    "error",
]


def sanitize_filename(name: str, max_length: int = 80) -> str:
    """Сделать безопасное имя папки/файла для Windows и macOS."""
    cleaned = INVALID_FILENAME_CHARS.sub("_", str(name)).strip(" .")
    cleaned = re.sub(r"\s+", " ", cleaned)
    if not cleaned:
        cleaned = "company"
    if cleaned.upper().split(".")[0] in WINDOWS_RESERVED:
        cleaned = f"_{cleaned}"
    return cleaned[:max_length].strip(" .") or "company"


def setup_logging(settings: Settings) -> None:
    """Настроить консоль и файл logs/proposals.log."""
    settings.logs_dir.mkdir(parents=True, exist_ok=True)
    level = getattr(logging, settings.log_level, logging.INFO)

    root = logging.getLogger()
    root.setLevel(level)
    if getattr(root, "_proposal_configured", False):
        return

    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    file_handler = RotatingFileHandler(
        settings.logs_dir / "proposals.log",
        maxBytes=1_000_000,
        backupCount=3,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)
    root.addHandler(file_handler)

    console = logging.StreamHandler()
    console.setFormatter(formatter)
    root.addHandler(console)

    root._proposal_configured = True  # type: ignore[attr-defined]


@dataclass
class LogEntry:
    """Строка сводного CSV-лога по одному предложению."""

    timestamp: str
    company: str
    contact: str
    email: str
    budget: float
    total_price: float
    pdf_path: str
    status: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    cost_usd: float
    error: str = ""


class ProposalStorage:
    """Отвечает за папки компаний, PDF-файлы и сводный лог."""

    def __init__(self, settings: Settings, output_dir: Path | None = None) -> None:
        self.settings = settings
        self.output_dir = Path(output_dir or settings.output_dir)
        self.logs_dir = settings.logs_dir
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.logs_dir.mkdir(parents=True, exist_ok=True)
        self.csv_path = self.logs_dir / "proposals.csv"

    def company_dir(self, company_name: str) -> Path:
        """Вернуть (и создать) папку компании."""
        directory = self.output_dir / sanitize_filename(company_name)
        directory.mkdir(parents=True, exist_ok=True)
        return directory

    def pdf_path(
        self, company_name: str, now: datetime | None = None
    ) -> Path:
        """Построить уникальный путь для PDF."""
        moment = now or datetime.now()
        directory = self.company_dir(company_name)
        base = sanitize_filename(company_name)
        candidate = directory / f"КП_{base}_{moment:%Y-%m-%d_%H%M}.pdf"
        counter = 2
        while candidate.exists():
            candidate = directory / f"КП_{base}_{moment:%Y-%m-%d_%H%M}_{counter}.pdf"
            counter += 1
        return candidate

    def save_pdf(
        self, company_name: str, data: bytes, now: datetime | None = None
    ) -> Path:
        """Сохранить PDF и вернуть путь к файлу."""
        path = self.pdf_path(company_name, now=now)
        path.write_bytes(data)
        logger.info("PDF сохранён: %s", path)
        return path

    def log_csv(self, entry: LogEntry) -> None:
        """Дописать запись в logs/proposals.csv (с заголовком при первом запуске)."""
        is_new = not self.csv_path.exists() or self.csv_path.stat().st_size == 0
        with self.csv_path.open("a", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS)
            if is_new:
                writer.writeheader()
            writer.writerow(asdict(entry))


def build_log_entry(
    *,
    company: str,
    contact: str,
    email: str,
    budget: float,
    total_price: float,
    pdf_path: Path | str,
    status: str,
    model: str,
    prompt_tokens: int,
    completion_tokens: int,
    cost_usd: float,
    error: str = "",
    now: datetime | None = None,
) -> LogEntry:
    """Собрать запись лога с текущей отметкой времени."""
    moment = now or datetime.now()
    return LogEntry(
        timestamp=moment.strftime("%Y-%m-%d %H:%M:%S"),
        company=company,
        contact=contact,
        email=email,
        budget=round(float(budget), 2),
        total_price=round(float(total_price), 2),
        pdf_path=str(pdf_path),
        status=status,
        model=model,
        prompt_tokens=int(prompt_tokens),
        completion_tokens=int(completion_tokens),
        cost_usd=round(float(cost_usd), 6),
        error=error,
    )
