"""CLI-точка входа генератора коммерческих предложений."""

from __future__ import annotations

import argparse
import logging
import time
from dataclasses import replace
from datetime import datetime
from pathlib import Path

from . import __version__
from .ai_generator import ProposalGenerator
from .config import Settings, load_settings
from .data_loader import DataError, load_clients
from .pdf_builder import PdfBuilder
from .storage import ProposalStorage, build_log_entry, setup_logging

logger = logging.getLogger(__name__)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Разобрать аргументы командной строки."""
    parser = argparse.ArgumentParser(
        description="AI-генератор коммерческих предложений: CSV/XLSX → OpenAI → PDF."
    )
    parser.add_argument(
        "--input",
        default="data/clients.csv",
        help="Путь к CSV или XLSX с данными клиентов (по умолчанию data/clients.csv).",
    )
    parser.add_argument(
        "--outdir",
        default=None,
        help="Папка для результатов (по умолчанию output).",
    )
    parser.add_argument(
        "--logs-dir",
        default=None,
        help="Папка для логов (по умолчанию logs).",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Обработать только первые N клиентов.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Не вызывать OpenAI: собрать КП по шаблону (для демонстрации и тестов).",
    )
    parser.add_argument(
        "--services",
        default=None,
        help="Путь к альтернативному прайс-листу services.json.",
    )
    parser.add_argument(
        "--version", action="version", version=f"ai-cp-generator {__version__}"
    )
    return parser.parse_args(argv)


def _prepare_settings(args: argparse.Namespace) -> Settings:
    settings = load_settings()
    overrides = {}
    if args.outdir:
        overrides["output_dir"] = Path(args.outdir).expanduser().resolve()
    if args.logs_dir:
        overrides["logs_dir"] = Path(args.logs_dir).expanduser().resolve()
    if args.services:
        overrides["services_path"] = Path(args.services).expanduser().resolve()
    return replace(settings, **overrides) if overrides else settings


def run(args: argparse.Namespace) -> int:
    """Выполнить полный цикл обработки и вернуть код выхода."""
    started = time.perf_counter()
    settings = _prepare_settings(args)
    setup_logging(settings)

    logger.info("Запуск генератора КП (dry-run=%s)", args.dry_run)
    logger.info("Входной файл: %s", Path(args.input).resolve())

    try:
        result = load_clients(args.input)
    except DataError as exc:
        logger.error("Не удалось прочитать данные: %s", exc)
        print(f"\nОШИБКА: {exc}")
        return 2

    for warning in result.warnings:
        logger.warning(warning)
    for error in result.errors:
        logger.error("Пропущена запись: %s", error)

    clients = result.clients
    if args.limit is not None:
        clients = clients[: max(args.limit, 0)]

    if not clients:
        print("\nНет корректных записей для обработки. Проверьте входной файл.")
        return 2

    print(f"\nК обработке принято клиентов: {len(clients)}")
    if result.errors:
        print(f"Пропущено строк с ошибками: {len(result.errors)}")

    generator = ProposalGenerator(settings, dry_run=args.dry_run)
    builder = PdfBuilder(settings)
    storage = ProposalStorage(settings, output_dir=settings.output_dir)

    success = 0
    fallback = 0
    failed = 0
    total_cost = 0.0
    now = datetime.now()

    for index, client in enumerate(clients, start=1):
        print(
            f"\n[{index}/{len(clients)}] {client.company_name} — "
            f"{client.contact_person}"
        )
        try:
            content, meta = generator.generate(client)
            pdf_bytes = builder.build(
                client,
                content,
                proposal_no=f"КП-{now:%Y%m%d}-{index:03d}",
                created_at=now,
            )
            pdf_path = storage.save_pdf(client.company_name, pdf_bytes, now=now)
            status = "fallback" if meta.used_fallback else "success"
            storage.log_csv(
                build_log_entry(
                    company=client.company_name,
                    contact=client.contact_person,
                    email=client.email,
                    budget=client.budget,
                    total_price=content.total_price,
                    pdf_path=pdf_path,
                    status=status,
                    model=meta.model,
                    prompt_tokens=meta.prompt_tokens,
                    completion_tokens=meta.completion_tokens,
                    cost_usd=meta.cost_usd,
                    now=now,
                )
            )
            total_cost += meta.cost_usd
            if meta.used_fallback:
                fallback += 1
                print(
                    "    готово (шаблонный текст): "
                    f"{pdf_path.name}, итог {content.total_price:,.0f} ₽".replace(
                        ",", " "
                    )
                )
            else:
                success += 1
                print(
                    f"    готово: {pdf_path.name}, итог "
                    f"{content.total_price:,.0f} ₽".replace(",", " ")
                )
        except Exception as exc:  # одна ошибка не должна останавливать поток
            failed += 1
            logger.exception("Ошибка при обработке %s", client.company_name)
            print(f"    ОШИБКА: {exc}")
            storage.log_csv(
                build_log_entry(
                    company=client.company_name,
                    contact=client.contact_person,
                    email=client.email,
                    budget=client.budget,
                    total_price=0,
                    pdf_path="",
                    status="error",
                    model=(
                        "fallback" if args.dry_run else settings.openai_model
                    ),
                    prompt_tokens=0,
                    completion_tokens=0,
                    cost_usd=0,
                    error=str(exc)[:500],
                    now=now,
                )
            )

    elapsed = time.perf_counter() - started
    processed = success + fallback
    print("\n" + "=" * 56)
    print("ИТОГИ ЗАПУСКА")
    print(f"  Обработано клиентов : {len(clients)}")
    print(f"  Успешно (OpenAI)    : {success}")
    print(f"  Шаблонный фолбэк    : {fallback}")
    print(f"  Ошибок              : {failed}")
    print(f"  Создано PDF         : {processed}")
    print(f"  Оценка стоимости API: ${total_cost:.4f}")
    print(f"  Время выполнения    : {elapsed:.1f} с")
    print(f"  Результаты          : {settings.output_dir}")
    print(f"  Сводный лог         : {storage.csv_path}")
    print("=" * 56)

    return 0 if processed else 1


def main(argv: list[str] | None = None) -> int:
    """Точка входа для python -m src.main."""
    args = parse_args(argv)
    try:
        return run(args)
    except KeyboardInterrupt:
        print("\nПрервано пользователем.")
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
