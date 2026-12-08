"""Генерация текста коммерческого предложения через OpenAI API."""

from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import dataclass, field
from difflib import get_close_matches
from pathlib import Path
from typing import Any

from .config import Settings
from .data_loader import Client

logger = logging.getLogger(__name__)

# Цены за 1 млн токенов (USD): (вход, выход). Используются для оценки стоимости.
MODEL_PRICING: dict[str, tuple[float, float]] = {
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4o": (2.50, 10.00),
    "gpt-4.1-mini": (0.40, 1.60),
    "gpt-4.1": (2.00, 8.00),
}
DEFAULT_PRICING = (0.15, 0.60)

SYSTEM_PROMPT = """Ты — опытный менеджер по продажам digital-агентства. Твоя задача — написать персонализированное коммерческое предложение (КП) на русском языке.

Правила:
1. Обращайся к клиенту по имени, указанному в данных.
2. Пиши деловым, живым и конкретным языком. Без канцелярита, воды и общих фраз.
3. Объём текста — 350–600 слов.
4. Используй ТОЛЬКО услуги из переданного прайс-листа. Не придумывай новые услуги и цены.
5. Подбери 1–4 услуги так, чтобы сумма не превышала бюджет клиента.
6. Покажи, что ты понял потребность клиента, и свяжи её с решением.
7. Не обещай гарантированный результат в процентах и не выдумывай факты о клиенте.
8. Верни ответ строго в формате JSON без комментариев и markdown-разметки.

Схема ответа:
{
  "greeting": "строка — обращение к клиенту",
  "needs_summary": "строка — как ты понял потребность (2–4 предложения)",
  "proposed_solution": "строка — описание решения (3–5 предложений)",
  "items": [
    {"service": "точное название услуги из прайса", "description": "что входит и зачем клиенту", "price": 0}
  ],
  "benefits": ["строка", "строка", "строка"],
  "call_to_action": "строка — следующий шаг"
}"""


@dataclass
class ProposalItem:
    """Позиция коммерческого предложения."""

    service: str
    description: str
    price: float = 0.0


@dataclass
class ProposalContent:
    """Содержимое предложения, готовое к вёрстке в PDF."""

    greeting: str
    needs_summary: str
    proposed_solution: str
    items: list[ProposalItem] = field(default_factory=list)
    benefits: list[str] = field(default_factory=list)
    call_to_action: str = ""
    total_price: float = 0.0
    used_fallback: bool = False


@dataclass
class GenerationMeta:
    """Служебная информация о запросе к модели."""

    model: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cost_usd: float = 0.0
    attempts: int = 0
    used_fallback: bool = False


def load_services(path: str | Path) -> list[dict[str, Any]]:
    """Загрузить прайс-лист услуг из JSON."""
    file_path = Path(path)
    if not file_path.exists():
        raise FileNotFoundError(f"Прайс-лист не найден: {file_path}")
    with file_path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, list) or not data:
        raise ValueError("Прайс-лист services.json должен быть непустым массивом.")
    for service in data:
        for key in ("id", "name", "description", "price"):
            if key not in service:
                raise ValueError(f"В услуге из services.json отсутствует поле {key!r}.")
    return data


def _money(value: float) -> str:
    return f"{value:,.0f}".replace(",", " ") + " ₽"


class ProposalGenerator:
    """Генератор КП: OpenAI с ретраями и детерминированный фолбэк."""

    def __init__(
        self,
        settings: Settings,
        *,
        dry_run: bool = False,
        client: Any | None = None,
    ) -> None:
        self.settings = settings
        self.dry_run = dry_run
        self.services = load_services(settings.services_path)
        self._client = client
        self._services_by_name = {
            service["name"].strip().casefold(): service for service in self.services
        }

    # ------------------------------------------------------------------ API
    def _get_client(self) -> Any:
        if self._client is not None:
            return self._client
        if not self.settings.openai_api_key:
            raise RuntimeError(
                "OPENAI_API_KEY не задан. Добавьте ключ в .env или запустите --dry-run."
            )
        from openai import OpenAI

        client_kwargs: dict[str, object] = {
            "api_key": self.settings.openai_api_key,
            "timeout": self.settings.openai_timeout,
        }
        if self.settings.openai_base_url:
            client_kwargs["base_url"] = self.settings.openai_base_url

        self._client = OpenAI(**client_kwargs)
        return self._client

    def _build_user_prompt(self, client: Client) -> str:
        price_list = "\n".join(
            f"- {service['name']} — {_money(float(service['price']))}: {service['description']}"
            for service in self.services
        )
        notes = f"\nДополнительные пожелания: {client.notes}" if client.notes else ""
        position = f", {client.contact_position}" if client.contact_position else ""
        return (
            "Данные клиента:\n"
            f"Компания: {client.company_name}\n"
            f"Контактное лицо: {client.contact_person}{position}\n"
            f"Потребности: {client.needs}\n"
            f"Бюджет: {_money(client.budget)}{notes}\n\n"
            "Прайс-лист (использовать только эти услуги и цены):\n"
            f"{price_list}\n\n"
            "Сформируй коммерческое предложение строго по схеме из системной инструкции. "
            "Сумма позиций не должна превышать бюджет клиента."
        )

    def _call_api(self, client: Client) -> tuple[dict[str, Any], GenerationMeta]:
        api_client = self._get_client()
        response = api_client.chat.completions.create(
            model=self.settings.openai_model,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": self._build_user_prompt(client)},
            ],
            response_format={"type": "json_object"},
            max_tokens=self.settings.openai_max_tokens,
            temperature=self.settings.openai_temperature,
        )
        raw = response.choices[0].message.content or ""
        payload = self._parse_json(raw)
        usage = getattr(response, "usage", None)
        prompt_tokens = int(getattr(usage, "prompt_tokens", 0) or 0)
        completion_tokens = int(getattr(usage, "completion_tokens", 0) or 0)
        meta = GenerationMeta(
            model=self.settings.openai_model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            cost_usd=self._estimate_cost(prompt_tokens, completion_tokens),
        )
        return payload, meta

    @staticmethod
    def _parse_json(raw: str) -> dict[str, Any]:
        text = raw.strip()
        if text.startswith("```"):
            text = re.sub(r"^```(?:json)?\s*", "", text)
            text = re.sub(r"\s*```$", "", text)
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Модель вернула невалидный JSON: {exc}") from exc
        if not isinstance(data, dict):
            raise ValueError("Модель вернула JSON не в виде объекта.")
        return data

    def _estimate_cost(self, prompt_tokens: int, completion_tokens: int) -> float:
        input_price, output_price = MODEL_PRICING.get(
            self.settings.openai_model, DEFAULT_PRICING
        )
        return round(
            prompt_tokens / 1_000_000 * input_price
            + completion_tokens / 1_000_000 * output_price,
            6,
        )

    # -------------------------------------------------------------- публичный
    def generate(self, client: Client) -> tuple[ProposalContent, GenerationMeta]:
        """Сгенерировать КП. При любой ошибке API вернуть шаблонный вариант."""
        if self.dry_run:
            content = self.build_fallback(client)
            return content, GenerationMeta(
                model="fallback", used_fallback=True
            )

        attempts = 0
        meta = GenerationMeta(model=self.settings.openai_model)
        try:
            import openai
        except ImportError:  # pragma: no cover
            openai = None  # type: ignore[assignment]

        retryable = (
            openai.RateLimitError,
            openai.APITimeoutError,
            openai.APIConnectionError,
            openai.InternalServerError,
        ) if openai is not None else ()

        while attempts < 3:
            attempts += 1
            try:
                payload, meta = self._call_api(client)
                meta.attempts = attempts
                content = self._content_from_payload(payload, client)
                return content, meta
            except ValueError as exc:
                # Невалидный JSON: одна повторная попытка, затем фолбэк.
                logger.warning(
                    "Попытка %s: некорректный ответ модели (%s)", attempts, exc
                )
                if attempts >= 2:
                    break
            except retryable as exc:
                logger.warning(
                    "Попытка %s: ошибка OpenAI API (%s). Повтор через %s с.",
                    attempts,
                    exc,
                    attempts,
                )
                if attempts < 3:
                    time.sleep(attempts)
            except Exception as exc:  # сеть, авторизация, лимиты и т.п.
                logger.warning("Ошибка OpenAI API: %s", exc)
                break

        logger.warning(
            "Для компании %s использован шаблонный текст КП.", client.company_name
        )
        content = self.build_fallback(client)
        meta.used_fallback = True
        return content, meta

    # ------------------------------------------------------------- валидация
    def _content_from_payload(
        self, payload: dict[str, Any], client: Client
    ) -> ProposalContent:
        required_strings = (
            "greeting",
            "needs_summary",
            "proposed_solution",
            "call_to_action",
        )
        for key in required_strings:
            if not isinstance(payload.get(key), str) or not payload[key].strip():
                raise ValueError(f"В ответе модели отсутствует поле {key!r}.")

        raw_items = payload.get("items")
        if not isinstance(raw_items, list) or not raw_items:
            raise ValueError("В ответе модели отсутствует непустой список items.")

        items: list[ProposalItem] = []
        for raw_item in raw_items:
            if not isinstance(raw_item, dict):
                continue
            service_name = str(raw_item.get("service", "")).strip()
            description = str(raw_item.get("description", "")).strip()
            if not service_name:
                continue
            items.append(
                ProposalItem(
                    service=service_name,
                    description=description or "Услуга из прайс-листа.",
                )
            )
        if not items:
            raise ValueError("Не удалось разобрать ни одной позиции предложения.")

        self._apply_catalog_prices(items)
        items = self._fit_budget(items, client.budget)

        benefits_raw = payload.get("benefits", [])
        benefits = (
            [str(item).strip() for item in benefits_raw if str(item).strip()]
            if isinstance(benefits_raw, list)
            else []
        )
        if not benefits:
            benefits = self._default_benefits()

        return ProposalContent(
            greeting=payload["greeting"].strip(),
            needs_summary=payload["needs_summary"].strip(),
            proposed_solution=payload["proposed_solution"].strip(),
            items=items,
            benefits=benefits[:6],
            call_to_action=payload["call_to_action"].strip(),
            total_price=sum(item.price for item in items),
        )

    def _match_service(self, name: str) -> dict[str, Any] | None:
        key = name.strip().casefold()
        if key in self._services_by_name:
            return self._services_by_name[key]

        # Частичное совпадение: «landing page» → «Разработка landing page».
        contained = [
            service_name
            for service_name in self._services_by_name
            if key and (key in service_name or service_name in key)
        ]
        if contained:
            best = min(contained, key=len)
            return self._services_by_name[best]

        candidates = get_close_matches(
            key, list(self._services_by_name), n=1, cutoff=0.85
        )
        if candidates:
            return self._services_by_name[candidates[0]]
        return None

    def _apply_catalog_prices(self, items: list[ProposalItem]) -> None:
        """Заменить цены модели на цены из прайса и отбросить выдуманные услуги."""
        cleaned: list[ProposalItem] = []
        for item in items:
            service = self._match_service(item.service)
            if service is None:
                logger.warning(
                    "Модель предложила услугу вне прайса: %r — позиция пропущена.",
                    item.service,
                )
                continue
            item.service = service["name"]
            item.price = float(service["price"])
            cleaned.append(item)
        if not cleaned:
            raise ValueError("Все предложенные услуги отсутствуют в прайс-листе.")
        items[:] = cleaned

    def _fit_budget(self, items: list[ProposalItem], budget: float) -> list[ProposalItem]:
        """Убрать лишние позиции, чтобы сумма уложилась в бюджет."""
        result = list(items)
        while len(result) > 1 and sum(item.price for item in result) > budget:
            result.pop()
        if sum(item.price for item in result) > budget:
            # Даже одна позиция дороже бюджета — оставляем, но помечаем.
            result[0].description += (
                " Стоимость превышает заявленный бюджет и требует согласования."
            )
        return result

    # ---------------------------------------------------------------- фолбэк
    @staticmethod
    def _default_benefits() -> list[str]:
        return [
            "Прозрачная смета и фиксированные цены на каждом этапе.",
            "Опытная команда и понятные сроки запуска.",
            "Отчётность и связь с менеджером без задержек.",
            "Возможность поэтапной оплаты и развития проекта.",
        ]

    def build_fallback(self, client: Client) -> ProposalContent:
        """Детерминированное КП на основе прайс-листа (без обращения к API)."""
        needs_lower = client.needs.casefold()

        def score(service: dict[str, Any]) -> int:
            tags = [str(tag).casefold() for tag in service.get("tags", [])]
            return sum(1 for tag in tags if tag and tag in needs_lower)

        ranked = sorted(
            self.services,
            key=lambda service: (score(service), float(service["price"])),
            reverse=True,
        )

        selected: list[dict[str, Any]] = []
        total = 0.0
        for service in ranked:
            price = float(service["price"])
            if total + price <= client.budget:
                selected.append(service)
                total += price
            if len(selected) == 3:
                break
        if not selected:
            selected = [min(self.services, key=lambda s: float(s["price"]))]
            total = float(selected[0]["price"])

        items = [
            ProposalItem(
                service=service["name"],
                description=service["description"],
                price=float(service["price"]),
            )
            for service in selected
        ]

        service_list = ", ".join(service["name"].lower() for service in selected)
        return ProposalContent(
            greeting=f"Здравствуйте, {client.first_name}!",
            needs_summary=(
                f"Ваш запрос: {client.needs.rstrip('.')}. "
                f"Мы изучили задачу компании «{client.company_name}» и подобрали "
                f"решение под бюджет {_money(client.budget)}."
            ),
            proposed_solution=(
                f"Предлагаем начать с услуг: {service_list}. Такой набор закрывает "
                "основную задачу без лишних затрат, а при необходимости его можно "
                "расширить на следующем этапе."
            ),
            items=items,
            benefits=self._default_benefits(),
            call_to_action=(
                "Предлагаю созвониться на 20 минут, чтобы согласовать детали, "
                "сроки и состав работ. Напишите удобное время — подготовим договор "
                "и план запуска."
            ),
            total_price=total,
            used_fallback=True,
        )
