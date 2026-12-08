"""Тесты генератора: фолбэк, мок OpenAI, валидация цен и бюджета."""

from __future__ import annotations

import json
from dataclasses import replace
from types import SimpleNamespace

from src.ai_generator import ProposalGenerator
from src.config import Settings
from src.data_loader import Client


def make_client(**kwargs) -> Client:
    defaults = dict(
        company_name="ООО «Ромашка»",
        contact_person="Анна Смирнова",
        needs="Нужен сайт с каталогом и онлайн-оплатой",
        budget=180000.0,
        email="anna@example.com",
    )
    defaults.update(kwargs)
    return Client(**defaults)


def test_fallback_is_within_budget(settings: Settings):
    generator = ProposalGenerator(settings)
    content = generator.build_fallback(make_client())

    assert content.used_fallback is True
    assert content.greeting == "Здравствуйте, Анна!"
    assert content.items
    assert content.total_price <= 180000.0
    assert content.total_price == sum(item.price for item in content.items)


class FakeCompletions:
    def __init__(self, payload: dict):
        self.payload = payload

    def create(self, **kwargs):
        message = SimpleNamespace(content=json.dumps(self.payload, ensure_ascii=False))
        usage = SimpleNamespace(prompt_tokens=1000, completion_tokens=2000)
        return SimpleNamespace(
            choices=[SimpleNamespace(message=message)], usage=usage
        )


class FakeOpenAI:
    def __init__(self, payload: dict):
        self.chat = SimpleNamespace(completions=FakeCompletions(payload))


def test_api_prices_are_overridden_by_catalog(settings: Settings):
    payload = {
        "greeting": "Здравствуйте, Анна!",
        "needs_summary": "Вам нужен сайт с каталогом.",
        "proposed_solution": "Предлагаем корпоративный сайт и поддержку.",
        "items": [
            {
                "service": "Корпоративный сайт",
                "description": "Каталог и онлайн-оплата.",
                "price": 1,
            },
            {
                "service": "Техническая поддержка сайта (1 месяц)",
                "description": "Сопровождение после запуска.",
                "price": 1,
            },
        ],
        "benefits": ["Прозрачная смета", "Сроки"],
        "call_to_action": "Давайте созвонимся.",
    }
    generator = ProposalGenerator(
        settings, client=FakeOpenAI(payload)
    )
    content, meta = generator.generate(make_client())

    assert content.used_fallback is False
    assert [item.price for item in content.items] == [180000.0]
    # 205 000 > 180 000, поэтому последняя позиция отброшена.
    assert len(content.items) == 1
    assert content.total_price == 180000.0
    assert meta.prompt_tokens == 1000
    assert meta.cost_usd > 0


def test_unknown_services_are_dropped(settings: Settings):
    payload = {
        "greeting": "Здравствуйте!",
        "needs_summary": "Запрос.",
        "proposed_solution": "Решение.",
        "items": [
            {"service": "Разработка нейросети", "description": "Выдумка.", "price": 10},
            {"service": "landing page", "description": "Лендинг.", "price": 1},
        ],
        "benefits": [],
        "call_to_action": "Созвонимся.",
    }
    generator = ProposalGenerator(settings, client=FakeOpenAI(payload))
    content, _ = generator.generate(make_client(budget=100000.0))

    assert len(content.items) == 1
    assert content.items[0].service == "Разработка landing page"
    assert content.items[0].price == 90000.0


def test_invalid_json_falls_back(settings: Settings):
    class BrokenCompletions:
        def create(self, **kwargs):
            message = SimpleNamespace(content="это не json")
            return SimpleNamespace(
                choices=[SimpleNamespace(message=message)],
                usage=SimpleNamespace(prompt_tokens=10, completion_tokens=10),
            )

    class BrokenOpenAI:
        def __init__(self):
            self.chat = SimpleNamespace(completions=BrokenCompletions())

    generator = ProposalGenerator(settings, client=BrokenOpenAI())
    content, meta = generator.generate(make_client())

    assert content.used_fallback is True
    assert meta.used_fallback is True
    assert content.items


def test_dry_run_does_not_require_api_key(settings: Settings):
    generator = ProposalGenerator(settings, dry_run=True)
    content, meta = generator.generate(make_client())

    assert content.used_fallback is True
    assert meta.model == "fallback"


def test_client_uses_proxyapi_base_url(settings: Settings, monkeypatch):
    import openai

    captured: dict[str, object] = {}

    class FakeOpenAI:
        def __init__(self, **kwargs):
            captured.update(kwargs)

    monkeypatch.setattr(openai, "OpenAI", FakeOpenAI)
    proxy_settings = replace(
        settings,
        openai_api_key="sk-proxy",
        openai_base_url="https://api.proxyapi.ru/openai/v1",
    )
    generator = ProposalGenerator(proxy_settings, dry_run=True)

    generator._get_client()

    assert captured["base_url"] == "https://api.proxyapi.ru/openai/v1"
    assert captured["api_key"] == "sk-proxy"


def test_client_uses_default_base_url_when_not_set(settings: Settings, monkeypatch):
    import openai

    captured: dict[str, object] = {}

    class FakeOpenAI:
        def __init__(self, **kwargs):
            captured.update(kwargs)

    monkeypatch.setattr(openai, "OpenAI", FakeOpenAI)
    generator = ProposalGenerator(settings, dry_run=True)

    generator._get_client()

    assert "base_url" not in captured
