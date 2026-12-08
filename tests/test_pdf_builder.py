"""Тесты вёрстки PDF и сохранения файлов."""

from __future__ import annotations

from pathlib import Path

from src.ai_generator import ProposalGenerator
from src.config import Settings
from src.data_loader import Client
from src.pdf_builder import PdfBuilder
from src.storage import ProposalStorage, sanitize_filename


def make_client() -> Client:
    return Client(
        company_name='ООО «Ромашка»',
        contact_person="Анна Смирнова",
        contact_position="Маркетолог",
        needs="Нужен сайт с каталогом и онлайн-оплатой",
        budget=180000.0,
        email="anna@example.com",
        phone="+7 900 111-22-33",
        notes="Запуск к 8 марта",
    )


def test_pdf_is_created(settings: Settings):
    generator = ProposalGenerator(settings, dry_run=True)
    content, _ = generator.generate(make_client())
    builder = PdfBuilder(settings)

    pdf = builder.build(make_client(), content, proposal_no="КП-ТЕСТ-001")

    assert pdf.startswith(b"%PDF")
    assert len(pdf) > 5000


def test_storage_deduplicates_and_logs(settings: Settings):
    storage = ProposalStorage(settings)
    client = make_client()

    first = storage.save_pdf(client.company_name, b"%PDF-1.4 test")
    second = storage.save_pdf(client.company_name, b"%PDF-1.4 test")

    assert first.exists() and second.exists()
    assert first != second
    assert first.parent.name == sanitize_filename(client.company_name)
    assert "Ромашка" in str(first)


def test_sanitize_filename_removes_forbidden_chars():
    assert sanitize_filename('ООО "Тест"/Юг:*?') == "ООО _Тест__Юг___"
    assert sanitize_filename("   ") == "company"
    assert sanitize_filename("CON") == "_CON"
