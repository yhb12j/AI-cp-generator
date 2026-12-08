"""Общие фикстуры тестов."""

from __future__ import annotations

from pathlib import Path

import pytest

from src.config import SellerInfo, Settings

BASE_DIR = Path(__file__).resolve().parent.parent


@pytest.fixture()
def settings(tmp_path: Path) -> Settings:
    return Settings(
        openai_api_key="sk-test",
        openai_base_url="",
        openai_model="gpt-4o-mini",
        openai_max_tokens=800,
        openai_temperature=0.5,
        openai_timeout=10.0,
        log_level="DEBUG",
        output_dir=tmp_path / "output",
        logs_dir=tmp_path / "logs",
        services_path=BASE_DIR / "data" / "services.json",
        fonts_dir=BASE_DIR / "assets" / "fonts",
        seller=SellerInfo(
            name="ООО «Тест»",
            manager="Иван Тестов",
            position="Менеджер",
            phone="+7 000 000-00-00",
            email="test@example.com",
            website="example.com",
        ),
    )
