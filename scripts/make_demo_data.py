"""Генерация демонстрационного Excel-файла из data/clients.csv."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
CSV_PATH = BASE_DIR / "data" / "clients.csv"
XLSX_PATH = BASE_DIR / "data" / "clients.xlsx"


def main() -> None:
    frame = pd.read_csv(CSV_PATH, sep=";", encoding="utf-8-sig", dtype=str)
    frame.to_excel(XLSX_PATH, index=False)
    print(f"Создан {XLSX_PATH} ({len(frame)} строк).")


if __name__ == "__main__":
    main()
