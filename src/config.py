"""Конфигурация проекта: пути, настройки OpenAI и реквизиты продавца.

Все секреты читаются из файла .env (см. .env.example). Если ключ не задан,
проект всё равно запускается в режиме --dry-run.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
ENV_FILE = BASE_DIR / ".env"

load_dotenv(ENV_FILE)


def _env_path(name: str, default: Path) -> Path:
    """Вернуть путь из переменной окружения или значение по умолчанию."""
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    path = Path(raw)
    return path if path.is_absolute() else BASE_DIR / path


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, str(default)))
    except ValueError:
        return default


@dataclass(frozen=True)
class SellerInfo:
    """Реквизиты компании, от имени которой формируется предложение."""

    name: str
    manager: str
    position: str
    phone: str
    email: str
    website: str


@dataclass(frozen=True)
class Settings:
    """Полный набор настроек приложения."""

    openai_api_key: str
    openai_base_url: str
    openai_model: str
    openai_max_tokens: int
    openai_temperature: float
    openai_timeout: float
    log_level: str
    output_dir: Path
    logs_dir: Path
    services_path: Path
    fonts_dir: Path
    seller: SellerInfo


def load_settings() -> Settings:
    """Собрать настройки из переменных окружения."""
    seller = SellerInfo(
        name=os.getenv("SELLER_NAME", "ООО «Профит Групп»"),
        manager=os.getenv("SELLER_MANAGER", "Алексей Волков"),
        position=os.getenv("SELLER_POSITION", "Менеджер по работе с клиентами"),
        phone=os.getenv("SELLER_PHONE", "+7 (495) 000-00-00"),
        email=os.getenv("SELLER_EMAIL", "sales@profit-group.example"),
        website=os.getenv("SELLER_WEBSITE", "profit-group.example"),
    )
    return Settings(
        openai_api_key=os.getenv("OPENAI_API_KEY", "").strip(),
        openai_base_url=os.getenv("OPENAI_BASE_URL", "").strip(),
        openai_model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
        openai_max_tokens=_env_int("OPENAI_MAX_TOKENS", 1200),
        openai_temperature=_env_float("OPENAI_TEMPERATURE", 0.6),
        openai_timeout=_env_float("OPENAI_TIMEOUT", 60.0),
        log_level=os.getenv("LOG_LEVEL", "INFO").upper(),
        output_dir=_env_path("OUTPUT_DIR", BASE_DIR / "output"),
        logs_dir=_env_path("LOGS_DIR", BASE_DIR / "logs"),
        services_path=_env_path("SERVICES_PATH", BASE_DIR / "data" / "services.json"),
        fonts_dir=_env_path("FONTS_DIR", BASE_DIR / "assets" / "fonts"),
        seller=seller,
    )
