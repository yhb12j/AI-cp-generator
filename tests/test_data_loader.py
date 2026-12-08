"""Тесты чтения и валидации данных клиентов."""

from __future__ import annotations

from pathlib import Path

import pytest

from src.data_loader import DataError, load_clients, parse_budget


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("150000", 150000.0),
        ("150 000", 150000.0),
        ("150 000 ₽", 150000.0),
        ("150000,00", 150000.0),
        ("150,000", 150000.0),
        ("1 250 000.50", 1250000.5),
        ("много", None),
        ("", None),
        ("-5000", None),
    ],
)
def test_parse_budget(raw, expected):
    assert parse_budget(raw) == expected


def test_load_csv_cp1251_with_invalid_row(tmp_path: Path):
    path = tmp_path / "clients.csv"
    content = (
        "company_name;contact_person;needs;budget;email\n"
        "ООО «Тест»;Иван Петров;Нужен сайт;150 000;ivan@example.com\n"
        "ООО «Брак»;Пётр Сидоров;Нужен логотип;много;petr@example.com\n"
    )
    path.write_bytes(content.encode("cp1251"))

    result = load_clients(path)

    assert len(result.clients) == 1
    assert len(result.errors) == 1
    client = result.clients[0]
    assert client.company_name == "ООО «Тест»"
    assert client.first_name == "Иван"
    assert client.budget == 150000.0
    assert client.email == "ivan@example.com"


def test_load_csv_comma_separated_and_empty_rows(tmp_path: Path):
    path = tmp_path / "clients.csv"
    path.write_text(
        "company_name,contact_person,needs,budget\n"
        "ООО «Альфа»,Мария Иванова,Нужен лендинг,\"90 000\"\n"
        ",,,\n",
        encoding="utf-8",
    )

    result = load_clients(path)

    assert len(result.clients) == 1
    assert result.clients[0].budget == 90000.0


def test_missing_required_columns(tmp_path: Path):
    path = tmp_path / "clients.csv"
    path.write_text("company_name,contact_person\nООО «Альфа»,Иван\n", encoding="utf-8")

    with pytest.raises(DataError, match="обязательные колонки"):
        load_clients(path)


def test_missing_file():
    with pytest.raises(DataError, match="не найден"):
        load_clients(Path("no-such-file.csv"))
